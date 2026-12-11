# AMA companion app

Build an Agentic Mobile Apps (AMA) **companion app** for a web app: one the user already has, or a UI bundle built in this project.

## What a companion app is

- An AMA app is **metadata**, not generated native code. You write metadata files into a Salesforce DX project and deploy them. The AMA client (a prebuilt native iOS and Android shell) reads the metadata and renders it. You never build or modify the shell.
- A companion app is the simplest AMA app: **one screen containing one web view that loads a web app URL**. The web app (usually React) does all the UI.
- The shell can expose device features (camera, barcode scanner, geolocation, share, and so on) to the web app through Capacitor plugins. The web app reaches them through the global `window.Capacitor` that the shell injects. The web app does **not** install `@capacitor/*` packages. In a normal desktop browser `window.Capacitor` is absent.
- Which plugins the shell allows is a `plugins` map of booleans in the app metadata. A plugin the web app uses must be `true` there, or the shell will not expose it.

AMA and CAMA are the same product. `CAMA` is the metadata prefix (`type CAMA`, `experience__cama*`). Treat those strings as fixed constants.

## Scope

Companion only: one screen, one web view. Multi-screen apps, theming, store publishing and any other native work are out of scope. If the user asks for them, say so and stop. Later native changes happen in AMA's separate visual designer, not here.

## Rules

1. **Derive the URL when you can; never guess it.** If the web app is a UI bundle built in this project (a directory under `uiBundles/`), derive its path from the bundle name and pass it **relative to the org** (see "Web view URL"). Ask the user only when the web app is external (hosted outside this org) or the bundle cannot be identified. Never invent a host, `localhost` or a sandbox URL, and never write an absolute URL that embeds this org's host as the web view URL for an app that was built here. (The org's instance URL does go in `--instance-url`; see "Instance URL".)
2. **Metadata only.** No native code, no store submission, no call to a service to create the app. The files are ordinary project metadata. Deploy them with whatever flow the project already uses for Salesforce DX metadata; this skill does not run or prescribe the deploy.
3. **The script is the only writer.** Run `scripts/add-companion.mjs` to create the files. Do not hand-write them, and do not add screens, tabs or components.
4. **Write-once.** After the first successful deploy, do not edit the generated app metadata, screen or container files unless the user explicitly asks. The app may later be edited in the designer, and redeploying changed files overwrites those edits. Never re-run the script to change an existing companion; it refuses to overwrite.
   - If a plugin is needed after the first deploy, tell the user the flag must be turned on in the designer, or that you can flip that one value in `content.json` on their explicit request, and that the next deploy may overwrite designer edits.
5. **Plugins come from the request, never from guesses.** Enable a plugin only if the user named that device feature or you are adding code that calls it. Decide the full list **before** scaffolding and pass it all, so each flag is `true` from the first deploy. If the user asked for no device features (including a plain "make it mobile"), pass no `--plugins`.

## Steps

1. Confirm the request is a companion (see "Is this the right skill?" in `SKILL.md`). Decline a multi-screen app.
2. Collect the inputs. Ask for any that are missing:
   - `--name`: API name of the app. Letters, digits and single underscores, starts with a letter, no double underscore, does not end in an underscore, at most 60 characters. Choose one if the user has no preference, for example `<WebAppName>_Companion`.
   - `--label`: display name, 1 to 40 characters.
   - `--ui-bundle <bundleName>` for a UI bundle built in this project, with `--namespace <ns>` (default `c`) and `--route </sub/path>` when the app opens on a sub-route. The script builds the relative URL. Or `--url` for an external web app (rule 1 and "Web view URL"). Pass exactly one of `--ui-bundle` and `--url`.
   - `--instance-url`: the org's base URL, always required. Infer it, do not ask first: run `sf org display --json` (add `--target-org <alias>` if the project names one) and use `result.instanceUrl`. Ask the user only when no org can be resolved. See "Instance URL".
   - `--description`: optional, up to 150 characters.
   - `--plugins`: comma-separated keys from the table below. Only enable a plugin the user asked for or that you add code to call. Omit the flag otherwise.
3. Change the web app only when the user asked for phone-specific work or device features. A bare "make it mobile" means run the script and make no web app edits. When you do adapt it (see "Web app guidance"), and it uses native features, load the skill `mobile-platform-native-capabilities-integrate` (`describe` it by that id) for how to call each plugin, check availability, handle permissions and fall back. Its React + Capacitor references are separate ids: start with `ref:agentic-mobile-apps-create/references/_vendored/capacitor/overview`, then `describe` the sibling for each plugin you enable and follow its call shape: `ref:agentic-mobile-apps-create/references/_vendored/capacitor/device-media`, `ref:agentic-mobile-apps-create/references/_vendored/capacitor/device-system`, `ref:agentic-mobile-apps-create/references/_vendored/capacitor/native-ui` and `ref:agentic-mobile-apps-create/references/_vendored/capacitor/secure-pim-payments`. If a reference for a plugin is not found, say so, still enable the plugin flag, and keep the working web fallback described under "Web app guidance". Do not copy that content here. It may document more plugins than AMA supports; only enable and use plugins from the table below.
4. Run the script against the Salesforce DX project. `<SCRIPT>` is the path of `add-companion.mjs`: use this skill's own `scripts/add-companion.mjs` when the skill is installed on disk, otherwise fetch it from this skill's bundle (it is one of the skill's reference artifacts), save it outside the DX project's source tree and use that path. Always pass `--project-root` so the metadata lands in the DX project, not next to the script:

   ```bash
   # web app built in this project (UI bundle): relative URL derived for you
   node <SCRIPT> --name <NAME> --label "<APP_LABEL>" --ui-bundle <BUNDLE_NAME> --instance-url <INSTANCE_URL> [--namespace <ns>] [--route </sub/path>] [--description "<text>"] [--plugins camera,share] --project-root <DX project root>

   # external web app: absolute https URL given by the user
   node <SCRIPT> --name <NAME> --label "<APP_LABEL>" --url <WEB_URL> --instance-url <INSTANCE_URL> [--description "<text>"] [--plugins camera,share] --project-root <DX project root>
   ```

   Node 18 or newer, no dependencies. On success it prints each path it wrote and exits 0. On a validation error (bad name, label or description length, missing or malformed URL, unknown plugin key, companion already exists) it prints one line starting `add-companion:`, exits 1 and writes nothing.
5. Tell the user which files were written and that they deploy with the project's normal flow.

## What the script writes

Paths are under `force-app/main/default/`.

| File | Purpose |
|---|---|
| `experienceContainers/<NAME>.experienceContainer-meta.xml` | The container: label, `<NAME>--experiencecontainer` space, type `CAMA` |
| `digitalExperiences/experiencecontainer/<NAME>/<NAME>.digitalExperience-meta.xml` | The bundle label |
| `.../experience__camaAppMetadata/appMetadata/{_meta,content}.json` | App name, description, `url` (the org instance URL, not the web view URL), one `home` tab, and the full `plugins` map |
| `.../experience__camaECDefinition/cama/{_meta,content}.json` | Empty container definition |
| `.../experience__camaScreen/uem_home/{_meta,content}.json` | The one screen with one `cama/webApp` component whose `url` is the web view URL |

Fixed constants such as `uem_home`, `templateID: "1"`, `version: "1.0.0"`, the `home` tab, `utility:home`, `$colors.surface1`, `$spacing.spacing4` and `cama/webapp-1` are written literally. The screen `_meta.json` has `"path": ""` on purpose.

## Web view URL

The component's `url` is the page the web view opens. The AMA component spec (`cama/webApp`, "Web App") defines it as a **relative URL** to a page of a web app available in the user's current org, for example `/lwr/application/ai/c-appreactsampleb2x/properties`, resolved against whichever org the app runs in. A relative URL therefore keeps working when the metadata is deployed to another org. The AMA designer's own validation accepts a root-relative path (a single leading `/`) and, for an absolute URL, only `https` on a Salesforce domain.

| Web app | `url` to use | How |
|---|---|---|
| A UI bundle built in this project | Relative: `/lwr/application/ai/<namespace>-<bundlename>` plus an optional sub-route | `--ui-bundle <bundleName>`. The script lowercases the name (the framework lowercases it at lookup, so camelCase 404s) and uses namespace `c` unless `--namespace` is given. |
| An external web app the user names | Absolute `https://...`, exactly as given | `--url`. Ask if the user did not give it. If the host is not a Salesforce domain, say the AMA designer may flag it. |
| Cannot tell which bundle, or the user says it is served as a separate public site | Do not guess | Ask for the URL. |

Finding the bundle name: it is the directory name under `force-app/main/default/uiBundles/<bundleName>/` (the same name as its `<bundleName>.uibundle-meta.xml`). Use the namespace from `sfdx-project.json` (`namespace`) when it is non-empty, otherwise `c`. If more than one bundle exists, pick the one the user is asking to make mobile, or ask.

Example for a bundle `inventoryLookup` with no namespace: `--ui-bundle inventoryLookup` writes `/lwr/application/ai/c-inventorylookup`.

Notes:

- The relative page only loads once the UI bundle is deployed to the org. Tell the user the web app and the companion both need to be deployed.
- The URL is built from the bundle name. If the UI bundle is renamed later, the companion's screen `url` no longer points at it and must be updated (by hand, on the user's request, as with any edit after the first deploy). Mention this in your summary.
- The web view URL goes only to the screen component. The app metadata `url` is a different field (see "Instance URL").
- An absolute web view URL for an app built here would pin the companion to one org's host and break on deploy elsewhere. Do not compose one from the org's instance URL.

## Instance URL

The app metadata `url` is the schema's "Base URL for Salesforce instance or backend service": the org's base URL, which the app's client and build use for the org's login. It is not the web view page. The script takes it from `--instance-url` and writes it to that one field. It must be `https`, host only, no path (a trailing `/` is dropped).

- Infer it: `sf org display --json` returns `result.instanceUrl` for the project's default org. Use `--target-org` when the project or user names a different one. Do not invent a host, and do not use a sandbox or `localhost` URL unless that is the org the user is deploying to.
- If no org resolves, ask the user for it.
- The value names one org. When the metadata is promoted to another org, this value and any absolute screen URL need to be updated by hand. Mention this in your summary.

## Supported plugins

The script's `PLUGIN_KEYS` constant and this table must match. All keys are written; only the ones you pass are `true`.

| Key | Unlocks |
|---|---|
| `camera` | Take photos |
| `deviceInfo` | Device model and OS |
| `statusBar` | Status bar style |
| `geolocation` | Device location |
| `barcodeScanner` | Scan barcodes and QR codes |
| `app` | App lifecycle and state |
| `network` | Connectivity status |
| `browser` | Open an in-app browser |
| `share` | Native share sheet |
| `actionSheet` | Native action sheet |
| `toast` | Native toast |
| `dialog` | Native dialogs |
| `biometrics` | Fingerprint or face unlock |
| `documentScanner` | Scan documents |
| `nfc` | Read NFC tags |
| `calendar` | Device calendar |
| `contacts` | Device contacts |
| `payments` | Native payment sheet |

Only keys in this table can be enabled; the script rejects any other key. If the user wants a device feature that is not in the table, say the companion does not support it and do not invent a key.

Plugins reach the web app through the shell, so for an external web app (`--url` with a host outside this org) enable a plugin only when the user confirms that site's code calls it, and tell them whether the plugin works there depends on the shell allowing that origin; it is not guaranteed by the flag alone. For a UI bundle built in this project, the code you add is what calls the plugin.

## Web app guidance

Build the web app phone-first for a web view:

- Responsive layout with a phone breakpoint.
- Touch targets at least 44 by 44 px.
- Respect safe-area insets with `env(safe-area-inset-*)`.
- No hover-only interactions and no desktop-only navigation.
- Readable text without zoom.
- Avoid fixed heights that break when the on-screen keyboard opens.
- Native features exist only inside the shell. Feature-detect `window.Capacitor`, and keep a working web fallback so the plain desktop site keeps working.
