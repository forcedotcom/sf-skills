# Capacitor: device and system plugins

Plugins in this file: `deviceInfo`, `statusBar`, `geolocation`, `app`, `network`, `browser`. Read [overview.md](overview.md) first, in particular [detection-and-fallback](overview.md#detection-and-fallback) for the shared `getPlugin(name)` helper. The snippets below inline the same two checks so each section stands alone.

Rules for every section:

- Reach the plugin only through `window.Capacitor.Plugins.<Name>`. Do not import the plugin's npm package.
- Guard with `window.Capacitor?.isNativePlatform?.()` and `window.Capacitor?.isPluginAvailable?.('<Name>')`. Either can be false (desktop browser, older shell, plugin key not enabled); take the same fallback path in both cases.
- Every call returns a Promise (the one exception is the callback in Geolocation `watchPosition`). Never use the result synchronously, and never block rendering while waiting.
- Option names and return shapes follow the Capacitor 8 plugin docs (the shell is expected to ship Capacitor 8.x). Fetched 2026-11-09 from `https://capacitorjs.com/docs/apis/<plugin>`. Check the plugin version in the host before relying on an option added in a newer release.

## deviceInfo

Read device, OS, battery and language information. Plugin key: `deviceInfo`. JS name: `Device`. No permissions, no events.

Methods (all Promises): `getId()` returns `{ identifier }`; `getInfo()` returns `{ name, model, platform, operatingSystem, osVersion, iOSVersion, androidSDKVersion, manufacturer, isVirtual, memUsed, webViewVersion }`; `getBatteryInfo()` returns `{ batteryLevel, isCharging }` (level 0 to 1); `getLanguageCode()` returns `{ value }`; `getLanguageTag()` returns `{ value }` (BCP 47). `iOSVersion` is iOS only and `androidSDKVersion` is Android only. `getId()` is per app vendor on iOS and per signing key/user/device on Android 8+, so do not treat it as a stable cross-platform identity.

```jsx
import { useEffect, useState } from 'react';

function webDeviceInfo() {
  return { platform: 'web', model: navigator.userAgent, osVersion: navigator.platform, native: false };
}

export function DeviceSummary() {
  const [info, setInfo] = useState(null);

  useEffect(() => {
    let cancelled = false;
    const cap = window.Capacitor;
    const device =
      cap?.isNativePlatform?.() && cap?.isPluginAvailable?.('Device') ? cap.Plugins.Device : null;

    if (!device) {
      setInfo(webDeviceInfo()); // fallback: browser values
      return;
    }
    device
      .getInfo()
      .then((i) => !cancelled && setInfo({ ...i, native: true }))
      .catch(() => !cancelled && setInfo(webDeviceInfo()));
    return () => {
      cancelled = true;
    };
  }, []);

  if (!info) return <p>Loading device details...</p>;
  return <p>{info.platform} {info.model} {info.osVersion}</p>;
}
```

Availability and fallback: when `Device` is missing, use `navigator.userAgent` / `navigator.language` for coarse values, and `navigator.getBattery` only if present (not in all browsers). Show the page without the fields rather than failing. See [overview.md#detection-and-fallback](overview.md#detection-and-fallback).

Common mistakes:

- Importing the plugin's npm package instead of using `window.Capacitor.Plugins.Device`.
- Calling `getInfo()` with no `isPluginAvailable('Device')` check; on desktop `window.Capacitor` is undefined and the page throws.
- Using the result synchronously (`const m = Device.getInfo().model`); it is a Promise, `await` it.
- Blocking the first render until device info arrives; render with the fallback and update when the Promise resolves.
- Reading `iOSVersion` on Android or `androidSDKVersion` on iOS (undefined), or using the `getId()` value as a cross-device user identifier.

## statusBar

Style and show or hide the native status bar. Plugin key: `statusBar`. JS name: `StatusBar`. No runtime permissions.

Methods (all Promises): `setStyle({ style })` with `'DARK' | 'LIGHT' | 'DEFAULT'` (`DARK` means light text for dark backgrounds); `setBackgroundColor({ color: '#rrggbb' })`; `show({ animation? })` and `hide({ animation? })` with `'NONE' | 'SLIDE' | 'FADE'` (default `FADE`; `SLIDE` is unavailable on iOS 15+); `getInfo()` returns `{ visible, style, color, overlays, height }`; `setOverlaysWebView({ overlay: boolean })`; listeners `statusBarVisibilityChanged` and `statusBarOverlayChanged`. Because the enums are not importable from the npm package here, pass the string values.

Platform differences from the docs:

- `setBackgroundColor` and `setOverlaysWebView` are unavailable on Android 15+, and for apps targeting Android 16 (API 36) with Capacitor 8 the `overlaysWebView` and `backgroundColor` options no longer work because of enforced edge-to-edge. Do not depend on a colored status bar on current Android; design the page header to sit under or beside the system bar and use `env(safe-area-inset-top)`.
- iOS needs `UIViewControllerBasedStatusBarAppearance` set to `YES`. On iOS, an invalid hex color or a missing `overlay` can make the call return without resolving (observed, undocumented), so always pass a valid `#rrggbb` and an explicit boolean, and never `await` a StatusBar call on the critical path.

```jsx
import { useEffect } from 'react';

export function useDarkStatusBar() {
  useEffect(() => {
    const cap = window.Capacitor;
    const bar =
      cap?.isNativePlatform?.() && cap?.isPluginAvailable?.('StatusBar') ? cap.Plugins.StatusBar : null;
    if (!bar) return; // web fallback: nothing to do, the browser owns its chrome
    // Fire and forget: styling must never block the UI.
    bar.setStyle({ style: 'DARK' }).catch(() => {});
  }, []);
}
```

Availability and fallback: there is no web implementation worth calling. On web (or when the plugin is unavailable) skip the call, and optionally set `<meta name="theme-color" content="#0b5cab">` so mobile browsers tint their own chrome. The page must look correct either way.

Common mistakes:

- Importing the plugin's npm package or its `Style` / `Animation` enums instead of passing the string values.
- Calling `window.Capacitor.Plugins.StatusBar.setStyle(...)` with no availability check.
- Expecting StatusBar to do anything on web: it is a no-op there, so a status bar color change cannot be verified in a desktop preview.
- Awaiting a StatusBar call before rendering, or on iOS passing a bad color or no `overlay`, which can leave the Promise pending.
- Relying on `setBackgroundColor` / `setOverlaysWebView` on Android 15+ and Android 16 targets, where they do not work.
- Hiding the bar and forgetting safe-area insets so content sits under the notch.

## geolocation

Get the device position once or continuously. Plugin key: `geolocation`. JS name: `Geolocation`. Requires location permission. Note that the `geolocation` key also enables the separate Nimbus-style `locationService` bridge; this section covers only `window.Capacitor.Plugins.Geolocation`, so do not mix the two option shapes.

Methods: `getCurrentPosition(options?)` returns `Promise<Position>`; `watchPosition(options, callback)` returns `Promise<string>` (a callback id), and the callback receives `(position | null, err?)`; `clearWatch({ id })`; `checkPermissions()` and `requestPermissions({ permissions? })` return `{ location, coarseLocation }` where each value is `'prompt' | 'prompt-with-rationale' | 'granted' | 'denied'`. `requestPermissions` is not available on web. Both permission methods throw if system location services are off.

Options: `enableHighAccuracy` (default false; ignored on Android 12+ without fine location), `timeout` (default 10000 ms), `maximumAge` (default 0), Android only: `minimumUpdateInterval`, `interval`, `enableLocationFallback`. `Position` is `{ timestamp, coords: { latitude, longitude, accuracy, altitude, altitudeAccuracy, speed, heading, ... } }` and several coords fields can be `null`.

Known error codes (platform plugin): `OS-PLUG-GLOC-0003` permission denied, `0007` location services disabled, `0010` timeout, `0002` retrieval failure, `0018` permissions not declared in the manifest. Treat codes as hints and keep a generic message for anything else.

```jsx
import { useState } from 'react';

function webPosition(options) {
  return new Promise((resolve, reject) => {
    if (!navigator.geolocation) return reject(new Error('unsupported'));
    navigator.geolocation.getCurrentPosition(resolve, reject, options);
  });
}

export function LocateButton() {
  const [state, setState] = useState({ status: 'idle' }); // idle | loading | ok | denied | error

  async function locate() {
    setState({ status: 'loading' });
    const cap = window.Capacitor;
    const geo =
      cap?.isNativePlatform?.() && cap?.isPluginAvailable?.('Geolocation') ? cap.Plugins.Geolocation : null;
    try {
      if (!geo) {
        const p = await webPosition({ timeout: 10000 }); // web fallback
        return setState({ status: 'ok', coords: p.coords });
      }
      let perm = await geo.checkPermissions();
      if (perm.location === 'prompt' || perm.location === 'prompt-with-rationale') {
        perm = await geo.requestPermissions({ permissions: ['location'] }); // ask once
      }
      if (perm.location !== 'granted') {
        return setState({ status: 'denied' }); // explain, do not re-ask in a loop
      }
      const p = await geo.getCurrentPosition({ enableHighAccuracy: false, timeout: 10000 });
      setState({ status: 'ok', coords: p.coords });
    } catch (e) {
      const denied = e?.code === 1 || /OS-PLUG-GLOC-0003|denied/i.test(String(e?.message ?? e));
      setState({ status: denied ? 'denied' : 'error' });
    }
  }

  return (
    <div>
      <button onClick={locate} disabled={state.status === 'loading'}>Use my location</button>
      {state.status === 'ok' && <p>{state.coords.latitude}, {state.coords.longitude}</p>}
      {state.status === 'denied' && (
        <p>
          Location is turned off for this app, so we cannot show nearby results. To change this, open
          your device Settings, find this app, and allow Location. You can also enter an address instead.
        </p>
      )}
      {state.status === 'error' && <p>We could not get your location. Enter an address instead.</p>}
    </div>
  );
}
```

For continuous tracking, store the id from `watchPosition` and call `clearWatch({ id })` in the effect cleanup. Never leave a watch running after unmount: it drains battery.

```jsx
useEffect(() => {
  const geo = window.Capacitor?.isNativePlatform?.() && window.Capacitor?.isPluginAvailable?.('Geolocation')
    ? window.Capacitor.Plugins.Geolocation : null;
  if (!geo) return; // fallback: use navigator.geolocation.watchPosition + clearWatch(id)
  let id;
  let stopped = false;
  geo.watchPosition({ enableHighAccuracy: true }, (pos, err) => {
    if (err || !pos) return; // report the error in the UI, do not throw
    setCoords(pos.coords);
  }).then((watchId) => {
    if (stopped) geo.clearWatch({ id: watchId });
    else id = watchId;
  });
  return () => {
    stopped = true;
    if (id) geo.clearWatch({ id });
  };
}, []);
```

Availability and fallback: if `isNativePlatform()` or `isPluginAvailable('Geolocation')` is false, use `navigator.geolocation` as above (the browser shows its own prompt; `requestPermissions` does not exist on web). If neither exists, offer manual input (address or postal code). See [overview.md#detection-and-fallback](overview.md#detection-and-fallback).

Permission handling:

1. Check first with `checkPermissions()`; request only when the state is `prompt` or `prompt-with-rationale`, and only after a user action (a button), not on page load.
2. Request once. If the result is `denied`, stop: show the explanation (why location is needed, what still works) and the fallback (manual address entry). Do not call `requestPermissions` again in a loop or on every render.
3. "denied permanently": the docs expose only `denied`; there is no separate flag. Treat `denied` returned from `requestPermissions` without the user having seen a dialog, or a second `denied` after an earlier request, as denied permanently. The OS will not show the dialog again (iOS after the first denial; Android after repeated denials), so the only way forward is the device Settings. Tell the user in plain words to open Settings, select the app, and allow Location. A web page cannot open the Settings screen for them through this plugin, so do not invent a link for it.
4. iOS vs Android: on iOS, `location` and `coarseLocation` always return the same state. On Android, `location` covers fine plus coarse and Android 12+ users can grant approximate only (then `coarseLocation` is `granted` while precision may be low; `enableHighAccuracy` is ignored without fine location). Android also needs the host app manifest to declare location permissions, and iOS needs the usage description in Info.plist; if the host omitted them the error is `OS-PLUG-GLOC-0018`, which is a host configuration issue, not something the user can fix in Settings.
5. Location services off at system level makes `checkPermissions` / `requestPermissions` throw (`0007`); catch it and tell the user to turn Location on.

Common mistakes:

- Importing the plugin's npm package instead of `window.Capacitor.Plugins.Geolocation`.
- Calling it with no availability check, so the page throws on desktop where `window.Capacitor` is undefined.
- Assuming sync results: `getCurrentPosition` and `watchPosition` return Promises; `watchPosition`'s position arrives in the callback.
- Blocking the UI while waiting for a fix; show a loading state, set a `timeout`, and let the user cancel or type an address.
- Re-requesting permission in a retry loop after `denied`, or requesting on page load with no explanation.
- Treating cancel/denied the same as a technical error; they need different messages.
- Forgetting `clearWatch` on cleanup, or calling `clearWatch` with the id string instead of `{ id }`.
- Calling `requestPermissions` on web (it does not exist there); use `navigator.geolocation` instead.
- Assuming `coords.heading`, `altitude`, `speed` are numbers; they can be `null`.
- Mixing this plugin's options with the `locationService` bridge's options.

## app

App info, lifecycle events, launch URL, deep links and the Android back button. Plugin key: `app`. JS name: `App`. No runtime permissions.

Methods (Promises): `getInfo()` returns `{ name, id, build, version }`; `getState()` returns `{ isActive }`; `getLaunchUrl()` returns `{ url }` (or nothing); `getAppLanguage()` returns `{ value }`; `exitApp()`, `minimizeApp()` (Android only) and `toggleBackButtonHandler(options)` (Android only) also exist upstream, but `exitApp`, `minimizeApp` and `toggleBackButtonHandler` are reported as unimplemented on iOS in this shell (observed, undocumented), so do not use them. Listeners via `addListener(name, fn)`, each returning a `Promise<PluginListenerHandle>` with `remove()`: `appStateChange` (`{ isActive }`), `pause`, `resume`, `appUrlOpen` (`{ url, iosSourceApplication, iosOpenInPlace }`), `backButton` (`{ canGoBack }`, Android only), `appRestoredResult`. `removeAllListeners()` clears them.

```jsx
import { useEffect } from 'react';

export function useAppLifecycle({ onResume, onDeepLink }) {
  useEffect(() => {
    const cap = window.Capacitor;
    const app = cap?.isNativePlatform?.() && cap?.isPluginAvailable?.('App') ? cap.Plugins.App : null;

    if (!app) {
      // web fallback: visibility change approximates resume
      const onVis = () => document.visibilityState === 'visible' && onResume?.();
      document.addEventListener('visibilitychange', onVis);
      return () => document.removeEventListener('visibilitychange', onVis);
    }

    const handles = [];
    let disposed = false;
    const keep = (p) => p.then((h) => (disposed ? h.remove() : handles.push(h))).catch(() => {});
    keep(app.addListener('appStateChange', ({ isActive }) => isActive && onResume?.()));
    keep(app.addListener('appUrlOpen', ({ url }) => onDeepLink?.(url)));
    return () => {
      disposed = true;
      handles.forEach((h) => h.remove());
    };
  }, [onResume, onDeepLink]);
}
```

Availability and fallback: on web use `document.visibilitychange` for resume/pause, `window.location` / the router for the current URL, and `window.history` for back navigation. `getInfo()` has no web equivalent; omit version display or read it from your build.

Back button and deep links:

- `backButton` is Android only, and adding a listener disables the default back behavior. If you add one you must handle everything: `if (canGoBack) window.history.back(); else` decide explicitly what happens. A listener that does nothing traps the user in the page.
- `appUrlOpen` handles custom URL schemes and universal/app links. Whether the host shell forwards `appUrlOpen` to a web page is not verified; test on a device before building a flow that depends on it, and keep an in-page way to reach the same screen.
- The launch URL (`getLaunchUrl()`) and `appUrlOpen` need the host app to register the scheme or link domain (Info.plist URL types on iOS, intent filters on Android). That is a host change, not something the page can do.

Common mistakes:

- Importing the plugin's npm package instead of `window.Capacitor.Plugins.App`.
- Calling `App.getInfo()` or `addListener` with no availability check.
- Assuming `addListener` returns the handle synchronously; it returns a Promise, so removal in cleanup must wait for it (see the `keep` helper).
- Never removing listeners, so handlers pile up on every re-render or navigation and fire repeatedly.
- Registering a `backButton` listener that does not navigate, which disables normal back and can strand the user; also expecting `backButton` on iOS.
- Using `exitApp`, `minimizeApp` or `toggleBackButtonHandler` (unimplemented on iOS in this shell).
- Relying on `appUrlOpen` deep links without a device test and an in-page fallback route.
- Blocking the UI on `getLaunchUrl()` at startup.

## network

Read connectivity and react to changes. Plugin key: `network`. JS name: `Network`. No runtime permissions listed in the docs (whether Android needs `ACCESS_NETWORK_STATE` in this shell is unverified).

Methods: `getStatus()` returns `Promise<{ connected: boolean, connectionType: 'wifi' | 'cellular' | 'none' | 'unknown' }>`; `addListener('networkStatusChange', fn)` returns `Promise<PluginListenerHandle>` and calls `fn(status)`; `removeAllListeners()`.

```jsx
import { useEffect, useState } from 'react';

export function useOnline() {
  const [online, setOnline] = useState(navigator.onLine);

  useEffect(() => {
    const cap = window.Capacitor;
    const net = cap?.isNativePlatform?.() && cap?.isPluginAvailable?.('Network') ? cap.Plugins.Network : null;

    if (!net) {
      // web fallback: navigator.onLine plus online/offline events
      const up = () => setOnline(true);
      const down = () => setOnline(false);
      window.addEventListener('online', up);
      window.addEventListener('offline', down);
      return () => {
        window.removeEventListener('online', up);
        window.removeEventListener('offline', down);
      };
    }

    let handle;
    let disposed = false;
    // A listener event is newer than the initial status, so once one arrives the initial result is ignored.
    let gotEvent = false;
    net
      .getStatus()
      .then((s) => !disposed && !gotEvent && setOnline(s.connected))
      .catch(() => {});
    net
      .addListener('networkStatusChange', (s) => {
        gotEvent = true;
        setOnline(s.connected);
      })
      .then((h) => (disposed ? h.remove() : (handle = h)))
      .catch(() => {});
    return () => {
      disposed = true;
      handle?.remove();
    };
  }, []);

  return online;
}
```

Availability and fallback: use `navigator.onLine` and the `online` / `offline` events as above. Both approaches only say whether a network interface is up; neither proves your backend is reachable, so still handle failed requests.

Common mistakes:

- Importing the plugin's npm package instead of `window.Capacitor.Plugins.Network`.
- Calling `getStatus()` with no availability check.
- Reading the status synchronously; `getStatus()` is a Promise, and initialize state from `navigator.onLine` until it resolves.
- Disabling the whole UI while the status is unknown; show content and only mark network actions unavailable.
- Not removing the `networkStatusChange` listener (handle from `addListener`, or `removeAllListeners()`), causing duplicate updates.
- Treating `connected: true` as "server reachable", and not checking for `connectionType: 'unknown'`.

## browser

Open a URL in the in-app browser. Plugin key: `browser`. JS name: `Browser`. No runtime permissions. On iOS it uses `SFSafariViewController`.

Methods: `open({ url, windowName?, toolbarColor?, presentationStyle?, width?, height? })` (`url` is required; `windowName` is web only; `presentationStyle` `'fullscreen' | 'popover'` is iOS only; `width` and `height` apply to iOS popovers on iPad); `close()` (Android and iOS only, not on web); listeners `browserFinished` (user closed the browser) and `browserPageLoaded` (initial URL finished loading, not later navigations); `removeAllListeners()`. Observed, undocumented: `open` rejects with "Must provide a valid URL to open" for a bad URL and `close()` rejects when nothing is open. This opens a separate in-app browser; it does not go through the host's allow-list for the page itself.

```jsx
import { useEffect, useState } from 'react';

export function ExternalLink({ url, children }) {
  const [failed, setFailed] = useState(false);

  useEffect(() => {
    const cap = window.Capacitor;
    const browser =
      cap?.isNativePlatform?.() && cap?.isPluginAvailable?.('Browser') ? cap.Plugins.Browser : null;
    if (!browser) return;
    let handle;
    let disposed = false;
    browser
      .addListener('browserFinished', () => {
        /* user came back: refresh state if needed */
      })
      .then((h) => (disposed ? h.remove() : (handle = h)))
      .catch(() => {});
    return () => {
      disposed = true;
      handle?.remove();
    };
  }, []);

  async function open(e) {
    e.preventDefault();
    const cap = window.Capacitor;
    const browser =
      cap?.isNativePlatform?.() && cap?.isPluginAvailable?.('Browser') ? cap.Plugins.Browser : null;
    try {
      if (!browser) {
        // web fallback
        const w = window.open(url, '_blank', 'noopener,noreferrer');
        if (!w) setFailed(true); // popup blocked
        return;
      }
      await browser.open({ url });
    } catch {
      setFailed(true);
    }
  }

  return (
    <>
      <a href={url} onClick={open} target="_blank" rel="noopener noreferrer">{children}</a>
      {failed && <p>Could not open the link. Copy it: {url}</p>}
    </>
  );
}
```

Availability and fallback: use `window.open(url, '_blank', 'noopener,noreferrer')`, and keep a real `href` on the anchor so the link still works if script fails. Only pass absolute `https:` URLs you trust; do not pass user input unchecked.

Common mistakes:

- Importing the plugin's npm package instead of `window.Capacitor.Plugins.Browser`.
- Calling `Browser.open` with no availability check, or with a relative/empty URL (it rejects).
- Treating `open()` as a navigation that finishes the task: it resolves when the browser is presented, not when the user is done; use `browserFinished` to know they returned.
- Calling `close()` on web (not supported) or when nothing is open (rejects).
- Leaving `browserFinished` / `browserPageLoaded` listeners registered after unmount.
- Expecting `browserPageLoaded` for every navigation; it fires only for the initial URL.
- Using `windowName`, `presentationStyle`, `width` or `height` and expecting them on every platform (web only / iOS only / iPad popover).
- Blocking the page behind a spinner while the browser is open.
