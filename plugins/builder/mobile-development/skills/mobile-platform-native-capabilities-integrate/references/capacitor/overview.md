# Capacitor plugins for React web apps: overview

Use this reference when a React web app, running inside a native mobile shell, needs a native device feature. The shell injects `window.Capacitor`; the page reaches plugins only through `window.Capacitor.Plugins.<Name>`.

## Supported plugins

Each plugin must be enabled in the native shell's configuration by whoever sets up the app, using the plugin key listed below; this skill does not explain how.

| Plugin key | `window.Capacitor.Plugins.<Name>` | Group file and section |
|---|---|---|
| `camera` | `Camera` | [device-media.md#camera](device-media.md#camera) |
| `barcodeScanner` | `CapacitorBarcodeScanner` | [device-media.md#barcodescanner](device-media.md#barcodescanner) |
| `deviceInfo` | `Device` | [device-system.md#deviceinfo](device-system.md#deviceinfo) |
| `statusBar` | `StatusBar` | [device-system.md#statusbar](device-system.md#statusbar) |
| `geolocation` | `Geolocation` | [device-system.md#geolocation](device-system.md#geolocation) |
| `app` | `App` | [device-system.md#app](device-system.md#app) |
| `network` | `Network` | [device-system.md#network](device-system.md#network) |
| `browser` | `Browser` | [device-system.md#browser](device-system.md#browser) |
| `share` | `Share` | [native-ui.md#share](native-ui.md#share) |
| `actionSheet` | `ActionSheet` | [native-ui.md#actionsheet](native-ui.md#actionsheet) |
| `toast` | `Toast` | [native-ui.md#toast](native-ui.md#toast) |
| `dialog` | `Dialog` | [native-ui.md#dialog](native-ui.md#dialog) |

`biometrics`, `documentScanner`, `nfc`, `calendar`, `contacts` and `payments` have no Capacitor plugin and are not available through `window.Capacitor`; see [secure-pim-payments.md](secure-pim-payments.md).

## Growing and restricting the set

- The plugin set can grow. Treat this table as the current list, not a permanent one.
- A calling skill or caller may restrict which plugins may be used. When it does, use only the allowed ones and do not reach for others.

## Detection and fallback

Page contract:

- Do not add `@capacitor/*` npm dependencies and do not import them. Reach plugins only via `window.Capacitor.Plugins.<Name>`.
- "Inside a native shell": `window.Capacitor?.isNativePlatform?.()`.
- "Plugin available": `window.Capacitor?.isPluginAvailable?.('<Name>')`.
- A missing plugin and an older shell look the same (the check is false). Treat both as unavailable and take the fallback.
- Desktop browsers have no `window.Capacitor`. The page must still render and never throw.
- Examples are plain JavaScript. In a TypeScript project, add your own minimal types for the plugin objects, because you cannot import them from `@capacitor/*`.

```jsx
// Returns the plugin object, or null when it cannot be used.
export function getPlugin(name) {
  const cap = window.Capacitor;
  if (!cap?.isNativePlatform?.()) return null;
  if (!cap?.isPluginAvailable?.(name)) return null;
  return cap.Plugins?.[name] ?? null;
}

// Usage: always branch to a working web fallback.
async function pickValue() {
  const plugin = getPlugin('Dialog');
  if (!plugin) return window.prompt('Value?'); // web fallback
  const { value, cancelled } = await plugin.prompt({ title: 'Value', message: 'Enter a value' });
  return cancelled ? null : value;
}
```

Rules:

- Every plugin call is async. Never expect a synchronous result.
- Never block the UI while waiting; show progress and keep the page responsive.
- Distinguish user cancel from error: cancel is a normal outcome (no error message), an error gets an explanation and a way forward.
- Always provide a working web fallback (for example a file input, manual entry, or `navigator` API).
