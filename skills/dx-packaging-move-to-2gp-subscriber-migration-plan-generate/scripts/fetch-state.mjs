#!/usr/bin/env node
// Fetches the live migration state for one converted package. Read-only: runs SOQL queries only.
//
// Usage:
//   node fetch-state.mjs --packaging-org <alias> --devhub <alias> --package <033...> --version <04t...>
//                        [--converted-version X.Y.Z] [--out-dir <dir>]
//
// Writes state.json to --out-dir (default: a new temp directory) and prints a JSON summary.
// It first checks that the 2GP version was converted from this 1GP package, and finds the 1GP version it
// was converted from. If the converted version isn't security reviewed, it stops before reading any
// subscribers and prints { supported: false, message } instead: this version of the skill covers push
// migration only. Every query must return all its records, or the script stops without writing state.
// The state file is scratch output for this run only; nothing is carried between runs.
import { mkdirSync, mkdtempSync, writeFileSync } from 'node:fs';
import { tmpdir } from 'node:os';
import { join, resolve } from 'node:path';
import { parseArgs } from 'node:util';
import { NOT_SECURITY_REVIEWED_MESSAGE } from './classify.mjs';
import { assertAuthenticated, assertId, assertOrgAlias, id15, IncompleteQueryError, query, SfError } from './lib/sf.mjs';
import { compareVersions, formatVersion, MAX_VERSION_PART, parseVersion } from './lib/versions.mjs';

function main() {
  const { values } = parseArgs({
    options: {
      'packaging-org': { type: 'string' },
      devhub: { type: 'string' },
      package: { type: 'string' },
      version: { type: 'string' },
      'converted-version': { type: 'string' },
      'out-dir': { type: 'string' },
    },
  });
  if (!values['packaging-org'] || !values.devhub) throw new SfError('Both --packaging-org and --devhub are required.');
  const packagingOrg = assertOrgAlias(values['packaging-org'], '--packaging-org');
  const devhub = assertOrgAlias(values.devhub, '--devhub');
  const packageId = assertId(values.package, '033', '--package (1GP package ID)');
  const versionId = assertId(values.version, '04t', '--version (converted 2GP package version ID)');
  let requestedVersion = null;
  if (values['converted-version'] !== undefined) {
    requestedVersion = parseVersion(values['converted-version']);
    if (!requestedVersion) throw new SfError(`--converted-version must look like 1.2 or 1.2.3 (got "${values['converted-version']}").`);
  }

  assertAuthenticated(packagingOrg);
  assertAuthenticated(devhub);

  const warnings = [];

  // MetadataPackage and MetadataPackageVersion aren't exposed through the standard API in every org, so use Tooling API.
  const pkg = query(
    `SELECT Id, Name, NamespacePrefix FROM MetadataPackage WHERE Id = '${packageId}'`,
    packagingOrg,
    { tooling: true, warnings },
  )[0];
  if (!pkg) throw new SfError(`Package ${packageId} wasn't found in "${packagingOrg}". Check that this is the 1GP packaging org.`);

  // VERIFY: IsSecurityReviewed on the converted 2GP version is the field that decides push eligibility.
  const spv = query(
    `SELECT Id, Name, IsSecurityReviewed FROM SubscriberPackageVersion WHERE Id = '${versionId}'`,
    devhub,
    { tooling: true, warnings },
  )[0];
  if (!spv) throw new SfError(`Package version ${versionId} wasn't found from Dev Hub "${devhub}".`);

  // The 2GP version must have been converted from this 1GP package. Its conversion record names the
  // 1GP package and the 1GP version it came from, and that version decides which orgs are ready.
  const package2Version = query(
    `SELECT Id, Package2Id, ConvertedFromVersionId FROM Package2Version WHERE SubscriberPackageVersionId = '${versionId}'`,
    devhub,
    { tooling: true, warnings },
  )[0];
  if (!package2Version) throw new SfError(`Package version ${versionId} isn't a 2GP package version owned by Dev Hub "${devhub}". Check the 04t ID and the Dev Hub alias.`);
  const package2 = package2Version.Package2Id ? query(
    `SELECT Id, ConvertedFromPackageId FROM Package2 WHERE Id = '${assertId(package2Version.Package2Id, '0Ho', 'The 2GP package ID')}'`,
    devhub,
    { tooling: true, warnings },
  )[0] : undefined;
  if (!package2?.ConvertedFromPackageId || !package2Version.ConvertedFromVersionId) {
    throw new SfError(`Package version ${versionId} wasn't converted from a 1GP package with sf package convert, so there are no 1GP subscribers to migrate to it. Check the 04t ID.`);
  }
  if (id15(package2.ConvertedFromPackageId) !== id15(packageId)) {
    throw new SfError(`Package version ${versionId} was converted from 1GP package ${package2.ConvertedFromPackageId}, not ${packageId}. Check the 033 and 04t IDs.`);
  }

  const packageVersions = query(
    `SELECT Id, Name, MajorVersion, MinorVersion, PatchVersion, ReleaseState FROM MetadataPackageVersion WHERE MetadataPackageId = '${packageId}'`,
    packagingOrg,
    { tooling: true, warnings },
  ).map((v) => ({
    id: v.Id,
    name: v.Name,
    major: v.MajorVersion,
    minor: v.MinorVersion,
    patch: v.PatchVersion ?? 0,
    releaseState: v.ReleaseState,
  }));
  // The version numbers decide which orgs are ready, behind, or ahead, so a malformed one stops the run.
  const validPart = (n) => Number.isSafeInteger(n) && n >= 0 && n <= MAX_VERSION_PART;
  const badVersion = packageVersions.find((v) => ![v.major, v.minor, v.patch].every(validPart));
  if (badVersion) {
    throw new SfError(`"${packagingOrg}" returned version ${badVersion.major}.${badVersion.minor}.${badVersion.patch} for 1GP version ${badVersion.id}, which isn't a valid version number. `
      + 'Nothing was written. Run the skill again; if this keeps happening, contact Salesforce Partner Support.');
  }
  const sourceVersion = packageVersions.find((v) => id15(v.id) === id15(package2Version.ConvertedFromVersionId));
  if (!sourceVersion) {
    throw new SfError(`The 1GP version that ${versionId} was converted from (${package2Version.ConvertedFromVersionId}) isn't among package ${packageId}'s versions in "${packagingOrg}". Check that this is the 1GP packaging org.`);
  }
  const convertedVersion = { major: sourceVersion.major, minor: sourceVersion.minor, patch: sourceVersion.patch };
  if (requestedVersion && compareVersions(requestedVersion, convertedVersion) !== 0) {
    throw new SfError(`--converted-version ${formatVersion(requestedVersion)} doesn't match ${formatVersion(convertedVersion)}, the 1GP version that ${versionId} was converted from. `
      + 'Leave out --converted-version, or check the 04t ID.');
  }
  const convertedVersionSource = 'conversion';

  if (spv.IsSecurityReviewed !== true) {
    console.log(JSON.stringify({
      supported: false,
      reason: 'not-security-reviewed',
      package: { id: pkg.Id, name: pkg.Name, namespace: pkg.NamespacePrefix },
      version2gp: { id: spv.Id, name: spv.Name },
      securityReviewed: false,
      message: NOT_SECURITY_REVIEWED_MESSAGE,
    }, null, 2));
    return;
  }

  let subscribers;
  try {
    subscribers = query(
      `SELECT OrgKey, OrgName, OrgType, OrgStatus, InstanceName, InstalledStatus, MetadataPackageVersionId FROM PackageSubscriber WHERE MetadataPackageId = '${packageId}'`,
      packagingOrg,
      { warnings },
    ).map(toSubscriber);
  } catch (err) {
    // A retry that fails is reported as such, even when its error is this one.
    if (err instanceof IncompleteQueryError || !/PackageSubscriber' is not supported|INSUFFICIENT_ACCESS/.test(err.message)) throw err;
    throw new SfError(`"${packagingOrg}" doesn't let the CLI read its package subscribers. Check that this is the 1GP packaging org, and that the logged-in user can view package subscribers. `
      + 'Reading subscribers through the API also needs push upgrades enabled for the packaging org. If they aren\'t, ask Salesforce Partner Support to enable them, then run the skill again.', { cause: err });
  }

  // VERIFY: subscribers that have migrated appear in the Dev Hub's PackageSubscriber with the 2GP version ID.
  // Every install status is read: classify.mjs decides from this record whether a migrated org still counts.
  let migratedSubscribers = null;
  try {
    migratedSubscribers = query(
      `SELECT OrgKey, OrgName, OrgType, OrgStatus, InstanceName, InstalledStatus, MetadataPackageVersionId FROM PackageSubscriber WHERE MetadataPackageVersionId = '${versionId}'`,
      devhub,
      { warnings },
    ).map(toSubscriber);
  } catch (err) {
    if (err instanceof IncompleteQueryError) throw err;
    warnings.push(`Couldn't check which orgs have already migrated (${err.message}). Already-migrated orgs may appear in the plan again.`);
  }

  // VERIFY: push migrations are tracked as PackagePushJob records under a PackagePushRequest for the 2GP version.
  let pushJobs = null;
  try {
    pushJobs = query(
      `SELECT SubscriberOrganizationKey, Status, SystemModstamp, PackagePushRequestId FROM PackagePushJob WHERE PackagePushRequest.PackageVersionId = '${versionId}'`,
      devhub,
      { warnings },
    ).map((j) => ({
      orgKey: j.SubscriberOrganizationKey,
      status: j.Status,
      lastModified: j.SystemModstamp,
      pushRequestId: j.PackagePushRequestId,
    }));
  } catch (err) {
    if (err instanceof IncompleteQueryError) throw err;
    warnings.push(`Couldn't check for scheduled push migrations (${err.message}). Orgs with a push already scheduled may appear in the plan again.`);
  }

  // A user who can't see subscribers can get no rows rather than an error.
  if (subscribers.length === 0) {
    warnings.push(`"${packagingOrg}" returned no subscribers for this package. If orgs have it installed, check that this is the 1GP packaging org, that the logged-in user can view package subscribers, and that push upgrades are enabled for it.`);
  }

  const state = {
    fetchedAt: new Date().toISOString(),
    packagingOrg,
    devhub,
    package: { id: pkg.Id, name: pkg.Name, namespace: pkg.NamespacePrefix },
    version2gp: { id: spv.Id, name: spv.Name },
    securityReviewed: true,
    convertedVersion,
    convertedVersionSource,
    packageVersions,
    subscribers,
    migratedSubscribers,
    pushJobs,
    warnings,
  };

  const outDir = values['out-dir'] ?? mkdtempSync(join(tmpdir(), '2gp-migration-'));
  mkdirSync(outDir, { recursive: true });
  const statePath = resolve(outDir, 'state.json');
  writeFileSync(statePath, JSON.stringify(state, null, 2));

  console.log(JSON.stringify({
    supported: true,
    statePath,
    package: state.package,
    version2gp: state.version2gp,
    securityReviewed: true,
    convertedVersion: formatVersion(convertedVersion),
    convertedVersionSource,
    subscriberRecords: subscribers.length,
    warnings,
  }, null, 2));
}

function toSubscriber(s) {
  return {
    orgKey: s.OrgKey,
    orgName: s.OrgName,
    orgType: s.OrgType,
    orgStatus: s.OrgStatus,
    instance: s.InstanceName,
    installedStatus: s.InstalledStatus,
    versionId: s.MetadataPackageVersionId,
  };
}

try {
  main();
} catch (err) {
  console.error(JSON.stringify({ error: err.message }, null, 2));
  process.exit(1);
}
