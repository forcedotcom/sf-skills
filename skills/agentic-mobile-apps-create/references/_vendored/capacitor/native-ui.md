# Capacitor native UI plugins: share, actionSheet, toast, dialog

These four plugins need no runtime permissions. Only availability detection and error handling apply, so there is no permission section. Call each plugin through `window.Capacitor.Plugins.<Name>` (the shell injects them; do not add an npm dependency or import the package). The shared detection helper and the page contract are in [overview.md](overview.md#detection-and-fallback).

Option names below come from the latest Capacitor docs (shell is expected to be Capacitor 8.x; the docs pages are not version-pinned, so confirm any option you rely on against the shell). Notes marked "(observed, undocumented)" describe behavior reported on native shells that the public docs do not cover; treat them as precautions.

All snippets assume this local guard (see overview.md for the shared version):

```jsx
const isNative = () => !!window.Capacitor?.isNativePlatform?.();
const hasPlugin = (name) => isNative() && !!window.Capacitor?.isPluginAvailable?.(name);
```

---

## share

Purpose: open the native share sheet. Plugin key: `share`. JS name: `Share`.

Methods and options (docs): `Share.canShare()` resolves `{ value: boolean }`; `Share.share({ title?, text?, url?, files?, dialogTitle? })` resolves `{ activityType }` (may be empty or undefined). `url` is http, https or file://; `files` is an array of file:// URLs (iOS/Android only); `dialogTitle` is Android-only. On Android only files in the caches folder can be shared by default. Pass at least one of `text`, `url`, `files` (observed, undocumented).

```jsx
import { useState } from 'react';

export function ShareButton({ title, text, url }) {
  const [msg, setMsg] = useState('');

  async function onShare() {
    setMsg('');
    try {
      if (hasPlugin('Share')) {
        await window.Capacitor.Plugins.Share.share({ title, text, url });
      } else if (navigator.share) {
        await navigator.share({ title, text, url });
      } else {
        await navigator.clipboard.writeText(url); // copy-link fallback
        setMsg('Link copied to clipboard.');
      }
    } catch (e) {
      if (/cancel/i.test(String(e?.message)) || e?.name === 'AbortError') return; // user cancel, not an error
      setMsg('Sharing is not available right now.');
    }
  }

  return (
    <>
      <button type="button" onClick={onShare}>Share</button>
      <p role="status" aria-live="polite">{msg}</p>
    </>
  );
}
```

Availability and fallback: check `isNativePlatform()` and `isPluginAvailable('Share')`; if false, use `navigator.share` (spotty browser support, per the docs), then copy-link via the clipboard, then show the URL in a selectable text field if the clipboard is blocked.

Errors: no permissions apply. Cancel rejects (observed, undocumented: "Share canceled"; the Web Share API throws `AbortError`); treat both as a normal outcome and show nothing. iOS ignores `dialogTitle`.

Common mistakes:
- Importing the npm package instead of using `window.Capacitor.Plugins.Share`.
- Calling `share()` without the `isNativePlatform` and `isPluginAvailable('Share')` checks, which throws in a desktop browser or older shell.
- Assuming a synchronous result or that `activityType` is always populated; it can be empty.
- Disabling the page while waiting for the sheet. Keep the UI usable; do not gate other actions on the promise (observed, undocumented: native promises can fail to resolve).
- Showing an error toast when the user cancels the sheet.
- Fallback accessibility: the copy-link result must be announced (`role="status"` / `aria-live="polite"`), and the button needs a text label.
- Passing an empty payload (no `text`, `url` or `files`), or file paths outside the Android caches folder.

---

## actionSheet

Purpose: show a native bottom action sheet of choices. Plugin key: `actionSheet`. JS name: `ActionSheet`.

Method (docs): `ActionSheet.showActions({ title?, message?, options: [{ title, style?, icon? }], cancelable? })` resolves `{ index, canceled }` (`index` is 0-based, -1 if canceled). `style` is `'DEFAULT'`, `'DESTRUCTIVE'` or `'CANCEL'` (iOS only; the string values are used because the enum is not imported); `message` is iOS only; `icon` is web only; `cancelable` defaults to false. On iOS 26+ the Cancel button is not displayed and tapping outside dismisses the sheet, returning the Cancel option's index.

```jsx
import { useState } from 'react';

const ITEMS = ['Upload', 'Rename', 'Delete'];

export function ItemMenu({ onPick }) {
  const [open, setOpen] = useState(false);

  async function show() {
    if (!hasPlugin('ActionSheet')) { setOpen(true); return; } // in-page menu fallback
    try {
      const { index, canceled } = await window.Capacitor.Plugins.ActionSheet.showActions({
        title: 'Item actions',
        options: [
          ...ITEMS.map((title) => ({ title, style: title === 'Delete' ? 'DESTRUCTIVE' : 'DEFAULT' })),
          { title: 'Cancel', style: 'CANCEL' }, // keep CANCEL last
        ],
        cancelable: true,
      });
      if (canceled || index === ITEMS.length) return; // cancel is normal
      onPick(ITEMS[index]);
    } catch {
      setOpen(true); // plugin failed: fall back to the in-page menu
    }
  }

  return (
    <>
      <button type="button" aria-haspopup="menu" aria-expanded={open} onClick={show}>Actions</button>
      {open && (
        <ul role="menu" aria-label="Item actions">
          {ITEMS.map((t) => (
            <li key={t} role="none">
              <button role="menuitem" type="button" onClick={() => { setOpen(false); onPick(t); }}>{t}</button>
            </li>
          ))}
          <li role="none"><button role="menuitem" type="button" onClick={() => setOpen(false)}>Cancel</button></li>
        </ul>
      )}
    </>
  );
}
```

Availability and fallback: the web path of the plugin needs PWA Elements, which the page should not assume; use an in-page menu (as above) whenever `isPluginAvailable('ActionSheet')` is false.

Errors: no permissions apply. Dismissal is reported as `canceled: true` / `index: -1` (or the Cancel option's index on iOS), not as a rejection. Treat it as a normal outcome.

Common mistakes:
- Importing the npm package (and its `ActionSheetButtonStyle` enum) instead of using `window.Capacitor.Plugins.ActionSheet` with the string values.
- Calling `showActions` without availability checks.
- Assuming a synchronous result; always `await` and read `{ index, canceled }`.
- Omitting a `CANCEL` option and `cancelable: true`; on iOS before 26 the promise may never resolve (observed, undocumented). Always include a CANCEL option, and never block other UI waiting on the sheet.
- Treating `canceled` or `index === -1` as an error, or indexing `options` with -1.
- Relying on `style`, `message` or `icon` on a platform that ignores them.
- Fallback accessibility: the in-page menu needs a focusable trigger with `aria-expanded`, keyboard operation (Escape closes, arrow keys or Tab move), focus returned to the trigger on close, and a visible Cancel.

---

## toast

Purpose: show a brief native toast message. Plugin key: `toast`. JS name: `Toast`.

Method (docs): `Toast.show({ text, duration?, position? })` returns `Promise<void>`. `text` is required; `duration` is `'short'` (2000 ms, default) or `'long'` (3500 ms); `position` is `'top'`, `'center'` or `'bottom'` (default). On Android 12+ toasts always appear at the bottom. Missing `text` rejects (observed, undocumented).

```jsx
import { useState, useRef, useCallback } from 'react';

export function useToast() {
  const [message, setMessage] = useState('');
  const timer = useRef();

  const toast = useCallback((text, duration = 'short') => {
    if (hasPlugin('Toast')) {
      // fire and forget: never block the UI on the native toast
      window.Capacitor.Plugins.Toast.show({ text, duration }).catch(() => setMessage(text));
      return;
    }
    setMessage(text); // in-page fallback, announced by the live region below
    clearTimeout(timer.current);
    timer.current = setTimeout(() => setMessage(''), duration === 'long' ? 3500 : 2000);
  }, []);

  const region = <div role="status" aria-live="polite" className="toast">{message}</div>;
  return { toast, region };
}
```

Render `region` once near the page root.

Availability and fallback: use the in-page `aria-live` message whenever `isPluginAvailable('Toast')` is false or the call rejects.

Errors: no permissions apply. The only failure is a rejection (for example missing `text`); fall back to the in-page message.

Common mistakes:
- Importing the npm package instead of `window.Capacitor.Plugins.Toast`.
- Calling `show` without availability checks.
- Awaiting `show` and holding UI state until it resolves; the promise may not resolve on iOS (observed, undocumented). Fire and forget.
- Using a toast as the only place important or error information appears: native toasts are not announced reliably to assistive technology and vanish after 2 to 3.5 seconds. Also put critical results in the page.
- Omitting `text`, or expecting `position` to be honoured on Android 12+.
- Fallback accessibility: render the in-page message in a persistent `role="status"` / `aria-live="polite"` region (create the region before updating its text), do not steal focus, and keep it on screen long enough to read.

---

## dialog

Purpose: show native alert, confirm and prompt dialogs. Plugin key: `dialog`. JS name: `Dialog`.

Methods (docs): `Dialog.alert({ title, message, buttonTitle? })` returns `Promise<void>` (`buttonTitle` default "OK"); `Dialog.confirm({ title, message, okButtonTitle?, cancelButtonTitle? })` resolves `{ value: boolean }` (true if the positive button was pressed); `Dialog.prompt({ title, message, okButtonTitle?, cancelButtonTitle?, inputPlaceholder?, inputText? })` resolves `{ value: string, cancelled: boolean }`. The docs list `title` and `message` as required; a missing `message` rejects (observed, undocumented).

```jsx
async function confirmDelete(name) {
  const title = 'Delete item';
  const message = `Delete "${name}"? This cannot be undone.`;
  if (hasPlugin('Dialog')) {
    try {
      const { value } = await window.Capacitor.Plugins.Dialog.confirm({
        title, message, okButtonTitle: 'Delete', cancelButtonTitle: 'Keep',
      });
      return value; // false means the user declined: a normal outcome
    } catch {
      /* fall through to the web fallback */
    }
  }
  return window.confirm(`${title}\n\n${message}`); // or render an in-page dialog
}

async function askName() {
  if (hasPlugin('Dialog')) {
    const { value, cancelled } = await window.Capacitor.Plugins.Dialog.prompt({
      title: 'Name', message: 'What should we call it?',
    });
    return cancelled ? null : value;
  }
  return window.prompt('What should we call it?'); // null when cancelled
}
```

Availability and fallback: if `isPluginAvailable('Dialog')` is false, use `window.confirm`, `window.alert` and `window.prompt`, or an in-page modal. For anything beyond a simple yes/no, prefer an in-page dialog (a `<dialog>` element or `role="dialog"` with `aria-modal="true"`, a labelled title, focus moved in on open and restored on close, Escape to cancel).

Errors: no permissions apply. Cancelling is reported as `value: false` (confirm) or `cancelled: true` (prompt), not as a rejection. Treat both as the user declining.

Common mistakes:
- Importing the npm package instead of `window.Capacitor.Plugins.Dialog`.
- Calling dialog methods without availability checks.
- Assuming a synchronous result like `window.confirm`; the native methods return promises, so `if (Dialog.confirm(...))` is always truthy. Always `await` and read `.value`.
- Blocking the UI or in-flight work on a dialog promise that may never resolve (observed, undocumented); keep the page responsive and make the default (no-answer) path safe, especially for destructive actions.
- Treating `value: false` or `cancelled: true` as an error, or reading `value` from a cancelled prompt as real input.
- Omitting `title` or `message`.
- Fallback accessibility: `window.confirm` is acceptable but unstyled; an in-page dialog must trap focus, restore focus on close, label itself with its title, and be operable by keyboard.
