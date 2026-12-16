# 2. Open sign-in pages in a separate WebKit2GTK helper with browser fallback

- **Status:** Accepted
- **Date:** 2026-12-16

## Context

The main window is Tkinter, which has no browser widget. Captive portal pages
often require JavaScript and cookies, so a minimal HTML renderer is not
enough. Ubuntu ships PyGObject and WebKit2GTK as system packages
(`python3-gi`, `gir1.2-webkit2-4.1`), but they are not Python-pip
dependencies, are not guaranteed to be installed, and cannot be mixed safely
with Tk's main loop in one process. PyInstaller also does not naturally bundle
the compiled `gi` bindings built for the system Python.

## Decision

Ship a standalone helper script `webview.py` that imports `Gtk`/`WebKit2`
lazily and is executed as a separate process by the system interpreter
(`/usr/bin/python3`, falling back to `python3` on `PATH`). `login_opener.py`
checks once whether that interpreter can import Gtk 3.0 and WebKit 2 4.1,
launches the helper with the portal URL and window title, and returns a
`LoginHandle` that tracks and terminates the process.

When the helper is unavailable, or when the user chooses **Open in Browser**,
the page opens via `webbrowser.open()`. Only `http://` and `https://` URLs are
opened. The UI closes the embedded login window when a check cycle reports
**Online** or when the app exits. The frozen PyInstaller build carries
`webview.py` as data and launches it with the system Python, so the embedded
window can work in the packaged `.deb`/`.rpm` without bundling PyGObject.

## Consequences

- Users with the default Ubuntu packages get an in-app login window; users
  without them still get a one-click browser fallback.
- Tk and GTK main loops never share a process, avoiding reentrancy and
  thread-affinity problems.
- The app process never handles portal credentials; they are entered only in
  the WebKit or browser page.
- The `--webview` argument on the main entry point is reserved for the helper
  mode.
- Tests inject fake availability/open functions and fake GTK objects, so CI
  does not need WebKit2GTK installed and coverage remains 100%.
- The login window is a separate OS window rather than embedded inside the
  Tk frame; closing it does not disturb the main window.
