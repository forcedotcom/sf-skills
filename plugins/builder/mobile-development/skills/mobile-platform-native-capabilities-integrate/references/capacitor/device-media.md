# Capacitor device media plugins

Plugins in this file: `camera` and `barcodeScanner`. Read [overview.md](overview.md) once first. The shared `getPlugin(name)` helper (native check, availability check, `null` when missing) is defined at [overview.md#detection-and-fallback](overview.md#detection-and-fallback); the snippets below inline the same checks so they stand alone.

Rules that apply to every snippet here: reach the plugin only through `window.Capacitor.Plugins.<Name>`; never import the npm package and never add it as a dependency; every call is async; every call needs a working web fallback.

## camera

Take a photo or pick one from the gallery. JS name `window.Capacitor.Plugins.Camera`; plugin key `camera`.

Methods (from the latest Camera docs; shell is expected to bundle Camera 8.2.x, so the 8.1+ API is present; confirm on the target shell):

- `takePhoto(options)` returns `{ type, uri, thumbnail, saved, webPath, metadata? }`. Options include `quality` (0-100), `targetWidth`/`targetHeight` (use together), `correctOrientation`, `saveToGallery`, `cameraDirection`, `includeMetadata`.
- `chooseFromGallery(options)` returns `{ results: MediaResult[] }`. Options include `allowMultipleSelection`, `limit`, `includeMetadata`.
- `checkPermissions()` and `requestPermissions({ permissions: ['camera' | 'photos'] })` return `{ camera, photos }`. States: `prompt`, `prompt-with-rationale`, `granted`, `denied`, and `limited` (photos).
- `getPhoto` and `pickImages` are deprecated since 8.1.0. Do not generate them for new code. They still exist, but reject with plain strings (for example "User cancelled photos app").

Enums such as `MediaTypeSelection` and `CameraResultType` are exported only by the npm package, which you must not import. Leave those options at their defaults. Their wire values are not documented here, so do not guess them.

### Call shape (React)

```jsx
import { useState } from 'react';

// Camera methods: takePhoto({ quality? }) -> { webPath }; checkPermissions() and
// requestPermissions({ permissions }) -> { camera, photos }.

function getCamera() {
  const cap = window.Capacitor;
  if (!cap?.isNativePlatform?.() || !cap?.isPluginAvailable?.('Camera')) return null;
  return cap.Plugins?.Camera ?? null;
}

export function PhotoField() {
  const [src, setSrc] = useState(null);
  const [message, setMessage] = useState(null);
  const [busy, setBusy] = useState(false);
  const camera = getCamera();

  // Web fallback: also used for the "older shell / plugin not enabled" case.
  if (!camera) {
    return (
      <label>
        Photo
        <input
          type="file"
          accept="image/*"
          capture="environment"
          onChange={(e) => {
            const f = e.target.files?.[0];
            if (f) setSrc(URL.createObjectURL(f));
          }}
        />
        {src && <img src={src} alt="Selected" width={160} />}
      </label>
    );
  }

  async function onTake() {
    setBusy(true);
    setMessage(null);
    try {
      let perm = await camera.checkPermissions();
      if (perm.camera === 'prompt' || perm.camera === 'prompt-with-rationale') {
        perm = await camera.requestPermissions({ permissions: ['camera'] });
      }
      if (perm.camera === 'denied') {
        setMessage(
          'Camera access is turned off. Open your device Settings, allow Camera for this app, then come back. You can also choose a file instead.'
        );
        return; // no retry loop
      }
      const photo = await camera.takePhoto({ quality: 80 });
      setSrc(photo.webPath);
    } catch (err) {
      const text = String(err?.message ?? err ?? '');
      const code = String(err?.code ?? '');
      // Cancel is a normal outcome, not an error.
      if (code === 'OS-PLUG-CAMR-0006' || /cancel/i.test(text)) return;
      setMessage('Could not take a photo. Please try again or choose a file.');
    } finally {
      setBusy(false);
    }
  }

  return (
    <div>
      <button type="button" onClick={onTake} disabled={busy}>
        {busy ? 'Opening camera...' : 'Take photo'}
      </button>
      {message && <p role="alert">{message}</p>}
      {src && <img src={src} alt="Captured" width={160} />}
    </div>
  );
}
```

### Availability and fallback

- No `window.Capacitor` (plain desktop browser): `getCamera()` returns `null`; the file input renders and nothing throws.
- `isNativePlatform()` true but `isPluginAvailable('Camera')` false (older shell, `camera` key not enabled): same fallback.
- The fallback is `<input type="file" accept="image/*" capture>`. On mobile browsers `capture` opens the camera; on desktop it opens a file picker.

### Permissions

- Ask with `requestPermissions({ permissions: ['camera'] })` (or `'photos'` for the gallery) only when the user taps the button, after `checkPermissions()` shows `prompt` or `prompt-with-rationale`.
- `denied`: stop. Do not call `requestPermissions` again. Tell the user in plain words that camera access is off and that they can enable it in the device Settings for this app, and offer the file-input fallback. A rejection with `OS-PLUG-CAMR-0003` (camera access denied) or `OS-PLUG-CAMR-0005` (photo gallery access denied) means the same; treat it the same way.
- "Denied permanently": after the user picks "Don't ask again" (Android) or declines once (iOS), the OS will not show the prompt again and the status stays `denied`. The Camera docs list no separate state for this (inference: the status alone cannot tell "denied once" from "denied permanently"), so a `denied` result after you requested means only Settings can fix it. Show the Settings message above and do not loop.
- `limited` for `photos` (iOS limited library) is usable; do not treat it as denied.
- Host-side requirements (iOS `NSCameraUsageDescription`, `NSPhotoLibraryUsageDescription`, `NSPhotoLibraryAddUsageDescription`) belong to the native shell owner, not the web page.

### Cancel versus error

The new API rejects with `OS-PLUG-CAMR-nnnn` codes. Cancel codes include `0006` (photo capture cancelled), `0013` (edit cancelled), `0020` (gallery selection cancelled). Others in the docs: `0003` and `0005` (access denied), `0007` (no camera available). Show nothing for a cancel; show a short message for the rest.

### Common mistakes

- Importing the npm package (`@capacitor/camera`) or adding it to `package.json`. Use `window.Capacitor.Plugins.Camera` only.
- Calling `Camera` without `isNativePlatform` and `isPluginAvailable('Camera')` checks, which throws on desktop and on older shells.
- Assuming a synchronous result. Every method returns a Promise; await it and handle rejection.
- Blocking the UI while the camera is open or a permission prompt is pending. Disable only the triggering button, keep the rest of the page responsive, and clear the busy state in `finally` (on iOS a promise can stay pending if the user dismisses the sheet unexpectedly, so never gate the whole page on it).
- Treating user cancel as an error (error toast on `OS-PLUG-CAMR-0006` or "User cancelled ...").
- Retrying `requestPermissions` in a loop after `denied`.
- Generating deprecated `getPhoto`/`pickImages` or passing enum imports for new code.

## barcodeScanner

Scan a barcode or QR code with the device camera. JS name `window.Capacitor.Plugins.CapacitorBarcodeScanner`; plugin key `barcodeScanner`. One method: `scanBarcode(options)`.

Note: the same `barcodeScanner` key also enables a separate Nimbus plugin with a different contract. This section covers only the `window.Capacitor` surface.

The shell vendors the upstream plugin (Android `ionbarcode`, iOS `OSBarcodeLib`). Where the public docs and the shell source differ, the shell source wins and the difference is noted below.

### Options

All options are plain JS values, because you cannot import the enums. Send these keys every time: the iOS implementation rejects missing or invalid required keys with `OS-PLUG-BARC-0008`, while Android passes missing values through, so sending all keys keeps both platforms the same.

| Option | Meaning |
|--------|---------|
| `hint` | Integer 0-17 selecting the format to scan; 17 is `ALL`. Order, per the upstream docs: 0 QR_CODE, 1 AZTEC, 2 CODABAR, 3 CODE_39, 4 CODE_93, 5 CODE_128, 6 DATA_MATRIX, 7 MAXICODE, 8 ITF, 9 EAN_13, 10 EAN_8, 11 PDF_417, 12 RSS_14, 13 RSS_EXPANDED, 14 UPC_A, 15 UPC_E, 16 UPC_EAN_EXTENSION, 17 ALL |
| `scanInstructions` | Text shown while scanning (required string on iOS) |
| `scanButton` | `true` shows a scan button (required boolean on iOS; Android default `false`) |
| `scanText` | Label for that button; required when `scanButton` is `true` |
| `cameraDirection` | 1 back, 2 front. In the shell only `2` selects front; anything else is back |
| `scanOrientation` | 1 portrait, 2 landscape, 3 adaptive. In the shell any other value is adaptive |
| `android.scanningLibrary` | Android only: `'mlkit'` (default in the shell) or `'zxing'` |

Library limits from the upstream docs: ML Kit does not support MAXICODE, RSS_14, RSS_EXPANDED, UPC_EAN_EXTENSION (choose `zxing` for those); iOS does not support MAXICODE and UPC_EAN_EXTENSION and cannot tell UPC_A from EAN_13.

The upstream docs also list `cancelButtonAccessibilityLabel`, `torchButtonOnAccessibilityLabel`, `torchButtonOffAccessibilityLabel`, `web.showCameraSelection`, `web.scannerFPS`. The shell's Android and iOS sources do not read them, so do not rely on them.

### Result

`{ ScanResult: string, format: number }`. `ScanResult` is the decoded text. Upstream types `format` as the same enum as `hint`; the shell returns its integer ordinal. Difference to note: the shell source on iOS documents `format` as the raw value of its hint enum, and Android as the enum ordinal; treat it as an integer and use `hint` values above to interpret it. Do not assume `17` can appear for a detected code.

### Call shape (React)

```jsx
import { useState } from 'react';

// scanBarcode({ hint, scanInstructions, scanButton, scanText, cameraDirection,
// scanOrientation, android?: { scanningLibrary: 'mlkit' | 'zxing' } })
//   -> { ScanResult: string, format: number }

function getScanner() {
  const cap = window.Capacitor;
  if (!cap?.isNativePlatform?.() || !cap?.isPluginAvailable?.('CapacitorBarcodeScanner')) return null;
  return cap.Plugins?.CapacitorBarcodeScanner ?? null;
}

export function BarcodeField({ onValue }) {
  const [manual, setManual] = useState('');
  const [message, setMessage] = useState(null);
  const [busy, setBusy] = useState(false);
  const scanner = getScanner();

  async function onScan() {
    setBusy(true);
    setMessage(null);
    try {
      const res = await scanner.scanBarcode({
        hint: 17, // ALL
        scanInstructions: 'Point the camera at a barcode',
        scanButton: false,
        scanText: '',
        cameraDirection: 1, // back
        scanOrientation: 3, // adaptive
        android: { scanningLibrary: 'mlkit' },
      });
      onValue(res.ScanResult);
    } catch (err) {
      const code = String(err?.code ?? '');
      if (code === 'OS-PLUG-BARC-0006') return; // user cancelled: not an error
      if (code === 'OS-PLUG-BARC-0007') {
        setMessage(
          'Camera access is turned off. Open your device Settings, allow Camera for this app, then try again. You can also type the code below.'
        );
        return; // no retry loop
      }
      setMessage('Scanning failed. You can type the code instead.');
    } finally {
      setBusy(false);
    }
  }

  return (
    <div>
      {scanner && (
        <button type="button" onClick={onScan} disabled={busy}>
          {busy ? 'Scanning...' : 'Scan barcode'}
        </button>
      )}
      {/* Web fallback: always available, also the only path when no shell. */}
      <label>
        Enter code manually
        <input value={manual} onChange={(e) => setManual(e.target.value)} />
      </label>
      <button type="button" onClick={() => manual.trim() && onValue(manual.trim())}>
        Use code
      </button>
      {message && <p role="alert">{message}</p>}
    </div>
  );
}
```

### Availability and fallback

- No `window.Capacitor` (desktop browser): `getScanner()` returns `null`, the scan button is not rendered, the manual entry field still works, nothing throws.
- `isNativePlatform()` true but `isPluginAvailable('CapacitorBarcodeScanner')` false (older shell, `barcodeScanner` key not enabled): same manual-entry path.
- The manual field is the real fallback: the app must be fully usable with it.

### Permissions

The plugin has no `checkPermissions`/`requestPermissions` methods. The OS camera prompt appears when scanning starts, so handle the outcome through the rejection code.

- iOS (verified in shell source): camera denied rejects with `OS-PLUG-BARC-0007` ("camera access wasn't provided"). Android error codes come from the engine and are not verified here; also treat a rejection message that mentions camera permission as denied.
- On `0007`: stop, explain that camera access is off, and point to device Settings to enable Camera for this app; offer the manual entry field. Do not call `scanBarcode` again automatically.
- "Denied permanently": once the user chose "Don't ask again" (Android) or declined (iOS), the OS will not prompt again, so repeating the scan can never succeed. The plugin gives no separate signal for this (inference), so the only way forward after a camera-denied rejection is Settings; show that message once and wait for the user to act.
- Host-side requirements (iOS `NSCameraUsageDescription`, Android `CAMERA` in the manifest, Android minimum SDK 26) belong to the native shell owner.

### Errors and cancel

Rejections carry `code` of the form `OS-PLUG-BARC-nnnn`. Verified in the shell iOS source: `0004` scanning error, `0006` cancelled, `0007` camera access denied, `0008` invalid scan parameters, `0013` bridge not initialized. Android codes are produced by the engine and not verified. Cancel (`0006`) is a normal outcome: close quietly, no error message. If the promise never settles (iOS hang), the UI must still be usable; the manual field stays enabled and only the scan button is disabled while busy.

### Common mistakes

- Importing the npm package (`@capacitor/barcode-scanner`) or adding it as a dependency. Use `window.Capacitor.Plugins.CapacitorBarcodeScanner`; note the name is not `BarcodeScanner`.
- Calling `scanBarcode` without `isNativePlatform` and `isPluginAvailable('CapacitorBarcodeScanner')` checks.
- Assuming a synchronous result or reading `ScanResult` without `await`; the result is `{ ScanResult, format }` with a capital `S`.
- Blocking the UI while scanning; keep the manual entry field usable and clear busy state in `finally`.
- Treating user cancel (`OS-PLUG-BARC-0006`) as an error.
- Omitting required options (`scanInstructions`, `scanButton`, `cameraDirection`, `scanOrientation`, `hint`, and `scanText` when `scanButton` is `true`); iOS rejects with `OS-PLUG-BARC-0008`.
- Passing enum names (`'QR_CODE'`, `'BACK'`) instead of integers.
- Retrying the scan in a loop after a camera-denied rejection.
