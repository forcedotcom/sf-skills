#!/usr/bin/env node
// Scaffolds an AMA companion app: one screen with one web view that loads a
// web app URL. Writes ordinary Salesforce DX metadata under
// force-app/main/default/ and nothing else. Node 18+, no dependencies.
//
// Usage:
//   node scripts/add-companion.mjs --name <NAME> --label "<APP_LABEL>" (--url <WEB_URL> | --ui-bundle <BUNDLE>)
//     --instance-url <https://my-domain.my.salesforce.com> [--namespace <ns>] [--route </sub/path>]
//     [--description "<text>"] [--plugins camera,share] [--project-root <dir>]
//
// --url is a root-relative path ("/lwr/application/ai/c-mybundle", resolved
// against the org the app runs in) or an absolute https URL for an external app.
// --ui-bundle derives the root-relative path for a UI bundle deployed to the org.
// --instance-url is the org's base URL (the target org's instanceUrl). It becomes the
// app-level url in the app metadata, which is a Salesforce base URL and is not
// the web view page; only the screen component holds the web view URL.
//
// Exit 0 and print each written path on success. Exit 1 with a one-line
// "add-companion: ..." message on any validation error, writing nothing.

import fs from 'node:fs';
import path from 'node:path';
import { fileURLToPath } from 'node:url';

// Single source of truth for the plugin keys. Mirror any change in
// references/ama-companion.md (the "Supported plugins" table).
export const PLUGIN_KEYS = [
  'camera',
  'deviceInfo',
  'statusBar',
  'geolocation',
  'barcodeScanner',
  'app',
  'network',
  'browser',
  'share',
  'actionSheet',
  'toast',
  'dialog',
  'biometrics',
  'documentScanner',
  'nfc',
  'calendar',
  'contacts',
  'payments',
];

const NAME_MAX = 60;
const LABEL_MAX = 40;
const DESCRIPTION_MAX = 150;
const NAME_PATTERN = /^[A-Za-z][A-Za-z0-9]*(?:_[A-Za-z0-9]+)*$/;
const IDENTIFIER_PATTERN = /^[A-Za-z][A-Za-z0-9_]*$/;
const OPTIONS = new Set([
  'name',
  'label',
  'url',
  'ui-bundle',
  'instance-url',
  'namespace',
  'route',
  'description',
  'plugins',
  'project-root',
]);

export class ScaffoldError extends Error {}

function fail(message) {
  throw new ScaffoldError(message);
}

export function parseArgs(argv) {
  const values = {};
  for (let i = 0; i < argv.length; i += 1) {
    const arg = argv[i];
    if (!arg.startsWith('--')) fail(`unexpected argument "${arg}"`);
    const eq = arg.indexOf('=');
    const key = eq === -1 ? arg.slice(2) : arg.slice(2, eq);
    if (!OPTIONS.has(key)) fail(`unknown option --${key}`);
    let value;
    if (eq !== -1) {
      value = arg.slice(eq + 1);
    } else {
      value = argv[i + 1];
      if (value === undefined || (value.startsWith('--') && key !== 'description' && key !== 'label')) {
        fail(`option --${key} needs a value`);
      }
      i += 1;
    }
    values[key] = value;
  }
  return values;
}

// A root-relative path is a single leading "/" that is not followed by another
// "/" or a backslash (those resolve to a different host).
function isRootRelativePath(value) {
  return value.startsWith('/') && !/^\/[/\\]/.test(value);
}

// UI bundles are served at /lwr/application/ai/<namespace>-<bundleName>. The
// framework lowercases the bundle name at lookup, so a camelCase name 404s.
export function uiBundleUrl({ bundle, namespace = 'c', route = '' }) {
  if (!IDENTIFIER_PATTERN.test(bundle)) fail(`invalid --ui-bundle "${bundle}": use letters, digits and underscores, start with a letter`);
  if (!IDENTIFIER_PATTERN.test(namespace)) fail(`invalid --namespace "${namespace}": use letters, digits and underscores, start with a letter`);
  if (route !== '' && (!isRootRelativePath(route) || /\s|\.\./.test(route))) {
    fail(`invalid --route "${route}": start with a single "/", no whitespace and no ".."`);
  }
  return `/lwr/application/ai/${namespace.toLowerCase()}-${bundle.toLowerCase()}${route}`;
}

// The app-level url is a base URL: scheme and host only. A trailing slash is
// dropped so the same org always yields the same value.
export function normalizeInstanceUrl(value) {
  if (!value) {
    fail('--instance-url is required: use the target org\'s instance URL (for example from `sf org display --json`, field instanceUrl), or ask the user; do not guess one');
  }
  const match = /^https:\/\/[A-Za-z0-9]([A-Za-z0-9.-]*[A-Za-z0-9])?(:\d+)?\/?$/.exec(value);
  if (!match) fail(`--instance-url must be an https base URL with no path, such as https://mydomain.my.salesforce.com (got "${value}")`);
  return value.replace(/\/$/, '');
}

export function validate(values) {
  const { name, label } = values;
  let { url } = values;
  const description = values.description ?? '';

  if (!name) fail('--name is required');
  if (name.length > NAME_MAX || !NAME_PATTERN.test(name)) {
    fail(
      `invalid --name "${name}": use letters, digits and single underscores, start with a letter, ` +
        `do not end with an underscore, at most ${NAME_MAX} characters`,
    );
  }
  if (!label || label.trim() === '') fail('--label is required');
  if (label.length > LABEL_MAX) fail(`--label must be 1 to ${LABEL_MAX} characters (got ${label.length})`);
  if (description.length > DESCRIPTION_MAX) {
    fail(`--description must be at most ${DESCRIPTION_MAX} characters (got ${description.length})`);
  }
  if (url !== undefined && values['ui-bundle'] !== undefined) fail('use either --url or --ui-bundle, not both');
  if (values['ui-bundle'] !== undefined) {
    url = uiBundleUrl({ bundle: values['ui-bundle'], namespace: values.namespace, route: values.route });
  } else if (values.namespace !== undefined || values.route !== undefined) {
    fail('--namespace and --route only apply with --ui-bundle');
  }
  if (!url) {
    fail('--url or --ui-bundle is required: derive the URL from the UI bundle built in this project, or ask the user for an external app URL; do not guess one');
  }
  if (/\s/.test(url)) fail('--url must not contain whitespace');
  if (!isRootRelativePath(url) && !/^https:\/\/[^/]/i.test(url)) {
    fail(`--url must be a root-relative path such as /lwr/application/ai/c-mybundle, or an absolute https URL (got "${url}")`);
  }

  const instanceUrl = normalizeInstanceUrl(values['instance-url']);

  const requested = (values.plugins ?? '')
    .split(',')
    .map((key) => key.trim())
    .filter(Boolean);
  const unknown = requested.filter((key) => !PLUGIN_KEYS.includes(key));
  if (unknown.length > 0) {
    fail(`unknown plugin key(s): ${unknown.join(', ')}. Valid keys: ${PLUGIN_KEYS.join(', ')}`);
  }

  return { name, label, description, url, instanceUrl, plugins: new Set(requested) };
}

function escapeXml(value) {
  return value
    .replace(/&/g, '&amp;')
    .replace(/</g, '&lt;')
    .replace(/>/g, '&gt;')
    .replace(/"/g, '&quot;')
    .replace(/'/g, '&apos;');
}

const json = (value) => `${JSON.stringify(value, null, 2)}\n`;

export function buildFiles({ name, label, description, url, instanceUrl, plugins }) {
  const xmlLabel = escapeXml(label);
  const bundle = `digitalExperiences/experiencecontainer/${name}`;

  const pluginMap = Object.fromEntries(PLUGIN_KEYS.map((key) => [key, plugins.has(key)]));

  const container =
    `<?xml version="1.0" encoding="UTF-8"?>\n` +
    `<ExperienceContainer xmlns="http://soap.sforce.com/2006/04/metadata">\n` +
    `    <masterLabel>${xmlLabel}</masterLabel>\n` +
    `    <space>${name}--experiencecontainer</space>\n` +
    `    <type>CAMA</type>\n` +
    `</ExperienceContainer>\n`;

  const bundleMeta =
    `<?xml version="1.0" encoding="UTF-8"?>\n` +
    `<DigitalExperienceBundle xmlns="http://soap.sforce.com/2006/04/metadata">\n` +
    `    <label>${xmlLabel}</label>\n` +
    `</DigitalExperienceBundle>\n`;

  return [
    [`experienceContainers/${name}.experienceContainer-meta.xml`, container],
    [`${bundle}/${name}.digitalExperience-meta.xml`, bundleMeta],
    [
      `${bundle}/experience__camaAppMetadata/appMetadata/_meta.json`,
      json({ apiName: 'appMetadata', type: 'experience__camaAppMetadata', path: 'appMetadata' }),
    ],
    [
      `${bundle}/experience__camaAppMetadata/appMetadata/content.json`,
      json({
        type: 'experience__camaAppMetadata',
        title: label,
        contentBody: {
          name: label,
          description,
          version: '1.0.0',
          url: instanceUrl,
          templateID: '1',
          tabs: [{ id: 'home', label: 'Home', icon: 'utility:home', screenID: 'uem_home' }],
          plugins: pluginMap,
        },
      }),
    ],
    [
      `${bundle}/experience__camaECDefinition/cama/_meta.json`,
      json({ apiName: 'cama', type: 'experience__camaECDefinition', path: 'cama' }),
    ],
    [
      `${bundle}/experience__camaECDefinition/cama/content.json`,
      json({ type: 'experience__camaECDefinition', title: 'CAMA EC Definition', contentBody: {} }),
    ],
    [
      `${bundle}/experience__camaScreen/uem_home/_meta.json`,
      json({ apiName: 'uem_home', type: 'experience__camaScreen', path: '' }),
    ],
    [
      `${bundle}/experience__camaScreen/uem_home/content.json`,
      json({
        type: 'experience__camaScreen',
        title: 'Home',
        contentBody: {
          viewBody: {
            id: 'uem_home',
            schemaVersion: 2,
            view: {
              definition: 'ui/container',
              id: 'root',
              properties: {
                backgroundColor: '$colors.surface1',
                padding: '$spacing.spacing4',
                title: 'Home',
              },
              components: [
                { definition: 'cama/webApp', id: 'cama/webapp-1', properties: { url } },
              ],
            },
          },
        },
      }),
    ],
  ];
}

export function scaffold(values) {
  const input = validate(values);
  const projectRoot = path.resolve(values['project-root'] ?? process.cwd());
  const base = path.join(projectRoot, 'force-app', 'main', 'default');

  const containerFile = path.join(base, 'experienceContainers', `${input.name}.experienceContainer-meta.xml`);
  const bundleDir = path.join(base, 'digitalExperiences', 'experiencecontainer', input.name);
  if (fs.existsSync(containerFile) || fs.existsSync(bundleDir)) {
    fail(`companion "${input.name}" already exists; nothing was changed. Edit the specific value by hand only if the user asks`);
  }

  const files = buildFiles(input);
  const written = [];
  const createdDirs = [];
  try {
    for (const [relative, contents] of files) {
      const target = path.join(base, relative);
      // mkdirSync(recursive) returns the first directory it created.
      const firstCreated = fs.mkdirSync(path.dirname(target), { recursive: true });
      if (firstCreated) createdDirs.push(firstCreated);
      fs.writeFileSync(target, contents, { flag: 'wx' });
      written.push(target);
    }
  } catch (error) {
    for (const file of written) fs.rmSync(file, { force: true });
    for (const dir of createdDirs) fs.rmSync(dir, { recursive: true, force: true });
    fail(`could not write files, rolled back: ${error.message}`);
  }
  return written;
}

function main() {
  try {
    const written = scaffold(parseArgs(process.argv.slice(2)));
    for (const file of written) console.log(file);
  } catch (error) {
    if (!(error instanceof ScaffoldError)) throw error;
    console.error(`add-companion: ${error.message}`);
    process.exit(1);
  }
}

// import.meta.url is the real path; argv[1] is not, so a path through a symlink
// (macOS /tmp, $TMPDIR) must be resolved before comparing or main() never runs.
function isEntryPoint() {
  if (!process.argv[1]) return false;
  try {
    return fs.realpathSync(process.argv[1]) === fs.realpathSync(fileURLToPath(import.meta.url));
  } catch {
    return false;
  }
}

if (isEntryPoint()) {
  main();
}
