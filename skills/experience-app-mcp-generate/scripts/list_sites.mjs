#!/usr/bin/env node
// List local Experience Sites with readiness and support status.
import fs from "node:fs";
import path from "node:path";

const args = process.argv.slice(2);
if (args.length > 1) {
  console.error("Usage: list_sites.mjs [project-root]");
  process.exit(1);
}

function entries(dir) {
  return fs.existsSync(dir) ? fs.readdirSync(dir, { withFileTypes: true }) : [];
}

function* files(dir, skip = []) {
  for (const entry of entries(dir)) {
    const full = path.join(dir, entry.name);
    if (entry.isDirectory() && !["node_modules", "dist", "build", ...skip].includes(entry.name) && !entry.name.startsWith(".")) {
      yield* files(full, skip);
    } else if (entry.isFile()) {
      yield full;
    }
  }
}

function* walkAll(dir) {
  for (const entry of entries(dir)) {
    const full = path.join(dir, entry.name);
    if (entry.isDirectory()) yield* walkAll(full); else if (entry.isFile()) yield full;
  }
}

function findDirs(base, suffix, depth) {
  const found = [];
  const visit = (dir, left) => {
    for (const entry of entries(dir)) {
      if (!entry.isDirectory() || entry.isSymbolicLink() || entry.name === "node_modules" || entry.name.startsWith(".")) continue;
      const full = path.join(dir, entry.name);
      if (full.endsWith(suffix)) found.push(full); else if (left > 0) visit(full, left - 1);
    }
  };
  visit(base, depth);
  return found;
}

function readJson(file) {
  return JSON.parse(fs.readFileSync(file, "utf8"));
}

// A missing optional file is normal; any other read or parse failure is reported, not hidden.
function readOptionalJson(file, notes) {
  try {
    return readJson(file);
  } catch (error) {
    if (error.code !== "ENOENT") notes.push(`Cannot read ${path.basename(file)}: ${error.message}`);
    return {};
  }
}

function* componentNames(value) {
  if (Array.isArray(value)) {
    for (const child of value) yield* componentNames(child);
  } else if (value && typeof value === "object") {
    if (typeof value.componentName === "string") yield value.componentName;
    for (const child of Object.values(value)) yield* componentNames(child);
  }
}

function hasAuraComponents(names, roots) {
  if (names.some((name) => /^(community_builder|community_layout|community_login):/.test(name))) return false;
  return names.some((name) => /^(forceCommunity|siteforce):/.test(name) ||
    (/^c:[a-zA-Z][a-zA-Z0-9_]*$/.test(name) && roots.some((root) => fs.existsSync(path.join(root, "aura", name.slice(2), `${name.slice(2)}.cmp`)))));
}

function tag(xml, name) {
  return (xml.match(new RegExp(`<${name}>\\s*([^<]*?)\\s*</${name}>`))?.[1] ?? "")
    .replace(/&lt;/g, "<").replace(/&gt;/g, ">").replace(/&quot;/g, '"')
    .replace(/&apos;/g, "'").replace(/&amp;/g, "&");
}

function matchesUrlPathPrefix(surface, network) {
  // MFW Networks use the <site>vforcesite issuer prefix, not the path users open.
  return !!network.urlPathPrefix && surface.urlPathPrefixes.some((prefix) => prefix === network.urlPathPrefix ||
    prefix.replace(/\/s\/?$/, "") === network.urlPathPrefix || `${prefix}vforcesite` === network.urlPathPrefix);
}

function matchesSiteBundleName(surface, network) {
  // Use the same site-name-to-bundle derivation as Core and SF CLI.
  let decodedName;
  try {
    decodedName = decodeURIComponent(network.name);
  } catch (error) {
    if (error instanceof URIError) return false;
    throw error;
  }
  const name = decodedName
    .replace(/[^a-zA-Z0-9]+/g, "_")
    .replace(/_$/, "")
    .replace(/^([0-9])/, "X$1");
  return !!name && surface.bundle === `${name}1`;
}

function assignNetworkBundles(links) {
  for (const { network, surface } of links) {
    const matches = links.filter((link) => link.surface === surface);
    if (matches.length > 1) surface.reason = `Multiple Networks match bundle ${surface.bundle}: ${matches.map((link) => link.network.name).join(", ")}`;
    network.bundle = surface.bundle;
  }
}

function recordAmbiguity(network, surfaces) {
  network.reason = `Ambiguous bundles for Network ${network.name}: ${surfaces.map((surface) => surface.bundle).join(", ")}`;
  network.candidateSurfaces = surfaces;
  for (const surface of surfaces) surface.reason = network.reason;
}

function mergeSourceConflicts(surfaces) {
  const conflicts = new Set(surfaces.filter((site) => surfaces.some((other) => other.bundle === site.bundle && other.sourceFormat !== site.sourceFormat)).map((site) => site.bundle));
  return surfaces.filter((site, index) => {
    if (!conflicts.has(site.bundle)) return true;
    const sources = surfaces.filter((other) => other.bundle === site.bundle);
    if (index !== surfaces.indexOf(sources[0])) return false;
    site.sourceFormat = null;
    site.reason = `Conflicting source formats for bundle ${site.bundle}`;
    for (const key of ["uiRoots", "entryFiles", "urlPathPrefixes", "evidence"]) site[key] = sources.flatMap((source) => source[key]);
    return true;
  });
}

// A DigitalExperienceBundle whose site content sets appContainer and names an appSpace
// is a UI-bundle (MFW) site: its UI is the framework source (React, Vue, Angular, ...) under uiBundles/<name>/src.
const UI_SOURCE = /\.(?:[cm]?[jt]sx?|vue|svelte|html|graphql|gql)$/;
function uiBundleSurface(siteFiles, roots, projectRoot) {
  let appSpace;
  let appSpaceType;
  let appContainer = false;
  for (const file of siteFiles) {
    let body;
    try {
      body = readJson(file).contentBody ?? {};
    } catch (error) {
      return { reason: `Cannot read DigitalExperienceBundle JSON in ${file}: ${error.message}`, contentUnreadable: true };
    }
    if (body.appContainer === true) appContainer = true;
    if (body.appContainer === true && typeof body.appSpace === "string" && body.appSpace) appSpace = body.appSpace;
    if (body.appContainer === true && typeof body.appSpaceType === "string") appSpaceType = body.appSpaceType;
  }
  // appSpaceType also allows non-UI-bundle containers such as MarketingSiteDefinition.
  if (appContainer && appSpaceType && appSpaceType !== "UIBundle") return { uiNote: `App container of type ${appSpaceType}, not a UI bundle` };
  // An empty appSpace links no UI bundle yet, so the site stays unsupported until one is bound.
  if (!appSpace) return appContainer ? { uiNote: "App container with an empty appSpace: no UI bundle is linked yet" } : {};
  return resolveUiBundle(appSpace, roots, projectRoot, siteFiles);
}

function resolveUiBundle(appSpace, roots, projectRoot, siteFiles) {
  // appSpace is NamespacePrefix__DeveloperName; tolerate a path-style value such as appSpace/name.
  const name = appSpace.split("/").pop();
  const namespace = /^([A-Za-z0-9]+)__/.exec(name)?.[1];
  const uiBundle = name.replace(/^[A-Za-z0-9]+__/, "");
  let dirs = roots.map((root) => path.join(root, "uiBundles", uiBundle)).filter((dir) => fs.existsSync(dir));
  // A retrieve that doesn't target main/default can unpack uiBundles elsewhere in the package directory.
  if (!dirs.length) dirs = [...new Set(findDirs(projectRoot, `uiBundles${path.sep}${uiBundle}`, 5))];
  if (dirs.length > 1) return { uiBundle, reason: `Multiple uiBundles/${uiBundle} directories across package directories` };
  if (!dirs.length) {
    return { uiBundle, uiBundleMissing: true, uiNote: namespace && namespace !== "c"
      ? `No local uiBundles/${uiBundle}; namespace ${namespace} suggests a bundle from a managed package; its source isn't in this project`
      : `No local uiBundles/${uiBundle} directory` };
  }
  const dir = dirs[0];
  const location = dir.includes(`${path.sep}main${path.sep}default${path.sep}uiBundles${path.sep}`) ? undefined : path.relative(projectRoot, dir) || ".";
  const metaFile = path.join(dir, `${uiBundle}.uibundle-meta.xml`);
  const meta = fs.existsSync(metaFile) ? fs.readFileSync(metaFile, "utf8") : "";
  if (meta && tag(meta, "target") && tag(meta, "target") !== "Experience") {
    // Only Experience-target bundles can back a site; any other target is unsupported, not incomplete metadata.
    return { uiNote: `UI bundle ${uiBundle} targets ${tag(meta, "target")}, not Experience` };
  }
  const notes = [];
  // ui-bundle.json can move the build output away from dist/; never read built files as source.
  const { outputDir } = readOptionalJson(path.join(dir, "ui-bundle.json"), notes);
  // The framework source lives in src/. Without it, don't scan the bundle root, which can hold build output or tooling.
  const srcDir = path.join(dir, "src");
  // Compare whole paths, so outputDir "dist/app" skips only that folder and not every folder named app.
  // A no-build bundle sets outputDir to "src" (or the bundle root): src is then both source and output, so keep it.
  const resolvedOutput = typeof outputDir === "string" && outputDir ? path.resolve(dir, outputDir) : undefined;
  const outputPath = resolvedOutput !== undefined && resolvedOutput !== srcDir && !srcDir.startsWith(resolvedOutput + path.sep) ? resolvedOutput : undefined;
  const inOutput = (file) => outputPath !== undefined && (file === outputPath || file.startsWith(outputPath + path.sep));
  const hasSrc = fs.existsSync(srcDir);
  const isSource = (file) => UI_SOURCE.test(file) && !inOutput(file) && !/\.config\.[cm]?[jt]s$/.test(file) && !/\.(?:test|spec)\.[jt]sx?$/.test(file) && !file.endsWith(".d.ts");
  const uiRoots = hasSrc ? [srcDir] : [];
  const entryFiles = hasSrc ? [...files(srcDir)].filter(isSource) : [];
  if (location) notes.push(`UI bundle found outside main/default at ${location}`);
  if (!entryFiles.length && [path.join(dir, "dist"), path.join(dir, "build"), ...(outputPath ? [outputPath] : [])].some((out) => [...walkAll(out)].length)) {
    notes.push(`Only build output found in uiBundles/${uiBundle}; the framework source is not in this project`);
  } else if (!hasSrc) {
    notes.push(`No src folder in uiBundles/${uiBundle}`);
  }
  return { uiBundle, uiRoots, entryFiles, evidence: [...siteFiles, ...(meta ? [metaFile] : [])], ...(notes.length ? { uiNote: notes.join("; ") } : {}) };
}

function listSites(projectRoot) {
  const project = readJson(path.join(projectRoot, "sfdx-project.json"));
  if (!project.packageDirectories?.length || project.packageDirectories.some((pkg) => typeof pkg.path !== "string" || !pkg.path)) {
    throw new Error("sfdx-project.json must contain packageDirectories with paths");
  }
  const roots = project.packageDirectories.map((pkg) => path.resolve(projectRoot, pkg.path, "main/default"));
  const networks = [];
  const configs = [];
  let surfaces = [];
  for (const root of roots) {
    for (const file of files(path.join(root, "networks"))) {
      if (!file.endsWith(".network-meta.xml")) continue;
      const xml = fs.readFileSync(file, "utf8");
      networks.push({ file, bundle: tag(xml, "picassoSite"), name: path.basename(file, ".network-meta.xml"), urlPathPrefix: tag(xml, "urlPathPrefix") });
    }
    for (const file of files(path.join(root, "digitalExperienceConfigs"))) {
      if (!file.endsWith(".digitalExperienceConfig-meta.xml")) continue;
      const xml = fs.readFileSync(file, "utf8");
      configs.push({ file, sourceFormat: "digital-experience", bundle: tag(xml, "space").replace(/^site\//, ""), name: tag(xml, "label") || path.basename(file, ".digitalExperienceConfig-meta.xml"), urlPathPrefix: tag(xml, "urlPathPrefix") });
    }
    const experienceBundles = new Set(entries(path.join(root, "experiences")).flatMap((entry) => entry.isDirectory() ? [entry.name] : entry.name.endsWith(".site-meta.xml") ? [entry.name.slice(0, -14)] : []));
    for (const bundle of experienceBundles) {
      const dir = path.join(root, "experiences", bundle);
      const metadataFile = `${dir}.site-meta.xml`;
      const metadata = fs.existsSync(metadataFile) ? fs.readFileSync(metadataFile, "utf8") : "";
      const entryFiles = [...files(path.join(dir, "routes")), ...files(path.join(dir, "views"))].filter((file) => file.endsWith(".json"));
      const viewComponents = [];
      let reason;
      for (const file of entryFiles) {
        try {
          const definition = readJson(file);
          if (file.includes(`${path.sep}views${path.sep}`)) viewComponents.push(...componentNames(definition));
        } catch (error) {
          reason = `Cannot read ExperienceBundle JSON in ${file}: ${error.message}`;
          break;
        }
      }
      surfaces.push({ name: tag(metadata, "label") || bundle, bundle, sourceFormat: "experience-bundle", auraComponents: hasAuraComponents(viewComponents, roots), uiRoots: [dir], entryFiles, urlPathPrefixes: [tag(metadata, "urlPathPrefix")].filter(Boolean), evidence: metadata ? [metadataFile] : [], ...(reason ? { reason } : {}) });
    }
    for (const entry of entries(path.join(root, "digitalExperiences/site"))) {
      if (!entry.isDirectory()) continue;
      const dir = path.join(root, "digitalExperiences/site", entry.name);
      const siteFiles = [...files(path.join(dir, "sfdc_cms__site"))].filter((file) => path.basename(file) === "content.json");
      surfaces.push({ name: entry.name, bundle: entry.name, sourceFormat: "digital-experience", uiRoots: [], entryFiles: [], urlPathPrefixes: [], evidence: siteFiles, ...uiBundleSurface(siteFiles, roots, projectRoot) });
    }
  }
  surfaces = mergeSourceConflicts(surfaces);
  for (const config of configs) {
    const surface = surfaces.find((site) => config.bundle && site.bundle === config.bundle);
    if (surface) {
      if (surface.sourceFormat === "experience-bundle") {
        surface.sourceFormat = null;
        surface.reason = `Conflicting source formats for bundle ${surface.bundle}`;
      }
      if (surface.sourceFormat === "digital-experience") surface.name = config.name;
      if (config.urlPathPrefix) surface.urlPathPrefixes.push(config.urlPathPrefix);
    } else if (config.bundle) {
      surfaces.push({ name: config.name, bundle: config.bundle, sourceFormat: config.sourceFormat, uiRoots: [], entryFiles: [], urlPathPrefixes: [config.urlPathPrefix].filter(Boolean), evidence: [] });
    }
  }
  const directLinks = [];
  for (const network of networks) {
    if (network.bundle) continue;
    const matches = surfaces.filter((surface) => surface.bundle &&
      !networks.some((other) => other.bundle === surface.bundle) &&
      (!network.urlPathPrefix || !surface.urlPathPrefixes.length || matchesUrlPathPrefix(surface, network)) && (
        surface.bundle === network.name || surface.name === network.name ||
        matchesUrlPathPrefix(surface, network)
      ));
    if (matches.length > 1) recordAmbiguity(network, matches);
    if (matches.length === 1) directLinks.push({ network, surface: matches[0] });
  }
  assignNetworkBundles(directLinks);
  const inferredLinks = [];
  for (const network of networks) {
    if (network.bundle || network.reason) continue;
    const matches = surfaces.filter((surface) => surface.bundle &&
      !networks.some((other) => other.bundle === surface.bundle) &&
      (!network.urlPathPrefix || !surface.urlPathPrefixes.length || matchesUrlPathPrefix(surface, network)) &&
      matchesSiteBundleName(surface, network));
    if (matches.length > 1) recordAmbiguity(network, matches);
    if (matches.length === 1) inferredLinks.push({ network, surface: matches[0] });
  }
  assignNetworkBundles(inferredLinks);
  const records = [...networks, ...configs];
  for (const surface of surfaces) {
    const links = records.filter((record) => (record.bundle && record.bundle === surface.bundle) || record.candidateSurfaces?.includes(surface));
    surface.networkNames = networks.filter((record) => links.includes(record)).map((record) => record.name);
    surface.urlPathPrefixes = [...new Set([...surface.urlPathPrefixes, ...links.map((record) => record.urlPathPrefix)].filter(Boolean))];
    surface.evidence.push(...links.map((record) => record.file));
  }
  for (const record of records) {
    if (record.candidateSurfaces?.length) continue;
    if (surfaces.some((surface) => record.bundle && surface.bundle === record.bundle)) continue;
    const links = record.bundle ? records.filter((other) => other.bundle === record.bundle) : [record];
    surfaces.push({ name: record.name, bundle: record.bundle || null, sourceFormat: links.find((link) => link.sourceFormat)?.sourceFormat ?? null, networkNames: networks.filter((network) => links.includes(network)).map((network) => network.name), urlPathPrefixes: [...new Set(links.map((link) => link.urlPathPrefix).filter(Boolean))], uiRoots: [], entryFiles: [], evidence: links.map((link) => link.file), ...(record.reason ? { reason: record.reason } : {}) });
  }
  return { sites: surfaces.map((surface) => {
    const { entryFiles, sourceFormat, auraComponents, uiBundleMissing, contentUnreadable, ...site } = surface;
    const uiBundleSite = sourceFormat === "digital-experience" && !!site.uiBundle;
    if (uiBundleSite) {
      // The Network prefix is the OAuth issuer path (<site>vforcesite); the DigitalExperienceConfig
      // prefix is the path users open. Delivery needs the issuer path for auth server metadata.
      const networkPrefixes = networks.filter((network) => (site.networkNames ?? []).includes(network.name)).map((network) => network.urlPathPrefix).filter(Boolean);
      site.uiFramework = "ui-bundle";
      site.sitePathPrefixes = site.urlPathPrefixes.filter((prefix) => !networkPrefixes.includes(prefix));
      site.oauthIssuerPathPrefix = networkPrefixes.length === 1 ? networkPrefixes[0] : null;
    } else if (sourceFormat === "experience-bundle") {
      site.uiFramework = "aura";
    }
    const supported = uiBundleSite || (sourceFormat === "experience-bundle" && !!auraComponents);
    const found = uiBundleSite ? !uiBundleMissing && entryFiles.length > 0 : entryFiles.some((file) => file.includes(`${path.sep}views${path.sep}`));
    // Unreadable site content leaves the UI framework unknown, so report the read error instead of unsupported.
    const status = sourceFormat === null || contentUnreadable ? "metadata-incomplete"
      : sourceFormat !== "experience-bundle" && !uiBundleSite ? "unsupported"
      : site.reason ? "metadata-incomplete" : !found ? "ui-not-found" : supported ? "ready" : "unsupported";
    return { ...site, uiFileCount: entryFiles.length, status };
  }).sort((a, b) => a.name.localeCompare(b.name)) };
}

try {
  const result = listSites(path.resolve(args[0] ?? process.cwd()));
  console.log(JSON.stringify(result, null, 2));
} catch (error) {
  console.error(`ERROR: ${error.message}`);
  process.exitCode = 1;
}
