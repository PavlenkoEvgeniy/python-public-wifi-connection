# CLAUDE.md

This file provides guidance to Claude Code (claude.ai/code) when working with
code in this repository.

## Commands

Development install:

```bash
pip install -e ".[dev]"
```

If the repository has a local `.venv`, use `.venv/bin/python` / `.venv/bin/pytest`.

Run from source (no install needed — `main.py` adds `src/` to `sys.path`):

```bash
python main.py
python -m public_wifi_portal
public-wifi-portal            # after installation
```

Tests (Tk tests need a display; CI uses `xvfb-run`):

```bash
make test
python -m pytest -q
xvfb-run -a python -m pytest -v
```

Coverage must stay at 100% lines and branches (`fail_under = 100` in
`pyproject.toml`). Tests never touch the real network, browser, WebKit or the
user's config: they inject fakes and set `XDG_CONFIG_HOME` to a temp directory.

Build:

```bash
make pyinstaller                 # dist/PublicWifiPortal-linux
python tools/generate_icon.py    # regenerate assets/icon.{png,ico,icns}, package and packaging icon
```

CI (`.github/workflows/build.yml`) runs tests on Ubuntu with Python 3.14 under
`xvfb`, builds the PyInstaller binary and `.deb`/`.rpm` packages, and publishes
a release when a `v*` tag is pushed. Release assets are the two Linux packages.

## Architecture

One package, `src/public_wifi_portal`. The network and persistence layers are
deliberately independent of Tkinter:

- `portal.py` — connectivity probes (`DEFAULT_PROBES`), `http_get()` (direct
  `http.client`, no proxies, no redirects), meta-refresh extraction, single
  probe classification (`online` / `portal` / `failed`), and `detect_portal()`
  aggregation into `PortalStatus(state, portal_url, detail)`. `NetworkState` is
  `online` / `portal` / `offline`.
- `wifi_info.py` — optional current SSID/interface via `nmcli` and `iwgetid`
  fallback; failures return `None` and never affect detection.
- `login_opener.py` — cached `embedded_webview_available()` check, launching
  the standalone `webview.py` helper with the system Python, browser fallback,
  and `LoginHandle` lifecycle (terminate on online/exit).
- `webview.py` — self-contained WebKit2GTK window helper. It is launched as a
  subprocess, not imported by the app on the normal path; `--webview` on the
  CLI enters the same code in frozen builds. Imports `gi` only inside
  `load_webkit()`.
- `settings_store.py` — versioned JSON settings (`language`, `auto_open`,
  `check_updates`), per-field validation, atomic writes; missing/corrupt file
  falls back to defaults with OS-locale detection.
- `i18n.py` — JSON catalogs in `locales/` (`en`, `ru`), symbolic message IDs,
  English fallback, locale detection.
- `update_checker.py` — optional GitHub release check; picks `.deb` or `.rpm`
  for the running Linux distribution; network access only inside
  `check_for_update()` / `fetch_latest_release()`.
- `ui.py` — Tkinter main window (`PortalApp`); background check and update
  workers send events through `queue.Queue`, polled on the Tk thread.
- `dialogs.py`, `icon.py`, `positioning.py`, `uifonts.py`, `app.py`,
  `logging_config.py`, `config.py` — dialogs, icon loading, placement, fonts,
  bootstrap and logging.

### Invariants

- **Tk-free core.** `portal.py`, `wifi_info.py`, `login_opener.py`,
  `webview.py`, `settings_store.py`, `i18n.py`, `update_checker.py` must not
  import Tkinter. Keep them testable without a display.
- **Worker threads never touch Tk.** `PortalApp` runs probing and update checks
  in daemon threads, puts results into `self._events`, and handles them in
  `_poll_events()` on the main thread.
- **Auto-open once per portal URL.** `_handle_status()` opens the sign-in page
  automatically only when `auto_open` is on and the portal URL differs from
  `_auto_opened_url`. Going **Online** resets `_auto_opened_url` and closes the
  embedded login handle. Re-checking the same portal status must not pop the
  login window again.
- **Only http(s) URLs are opened.** Both the WebKit helper and the browser
  fallback go through `login_opener.is_web_url()`.
- **WebKit is optional and out-of-process.** Never import `gi` in the app
  process; launch `webview.py` via `system_python()` and fall back to
  `webbrowser.open()` when unavailable. The PyInstaller command must include
  `--add-data "src/public_wifi_portal/webview.py:public_wifi_portal"`.
- **No hardcoded user-visible text.** Widgets, menus, statuses, dialogs and
  help hints go through `tr()`. Logs and README stay English. Add new keys to
  both `locales/en.json` and `locales/ru.json`; `tests/test_i18n.py` enforces
  identical keys and placeholders.
- **The menu is an in-window bar of flat text labels** that post a regular Tk
  `Menu` below them with `tk_popup()` (`_add_menu_button` / `_post_menu`), not
  `root.config(menu=...)` and not `ttk.Menubutton`: Tk's native menu bar is not
  visible under Wayland/XWayland GNOME, and `ttk.Menubutton` renders as bordered
  buttons that look unlike a menu.
- **Settings path** is `$XDG_CONFIG_HOME/public-wifi-portal/settings.json`
  (default `~/.config/...`). Language changes are saved immediately and apply
  after restart. Auto-open and update-check toggles save immediately and on
  close.
- **Version** is duplicated in `src/public_wifi_portal/__init__.py`,
  `config.AppConfig.version`, `pyproject.toml`, and `README.md`; keep them in
  sync for a release.
- **Icons** are generated by `tools/generate_icon.py`, which writes
  `assets/icon.{png,ico,icns}`, `src/public_wifi_portal/icon.png` (256 px) and
  `packaging/linux/public-wifi-portal.png` (256 px). The window icon is loaded
  from the package icon; frozen builds read it from
  `sys._MEIPASS/public_wifi_portal/icon.png`.
- **About dialog owns its image on the label** (`logo.image = photo`); do not
  drop that reference or Tk garbage-collects the logo.

### Adding a UI string

1. Add the key to `locales/en.json`.
2. Add the same key with matching `{placeholders}` to `locales/ru.json`.
3. Call `tr("section.key", **kwargs)`.

### Packaging

- PyInstaller flags: `--onefile --windowed --icon=assets/icon.png
  --collect-data=public_wifi_portal --add-data
  "src/public_wifi_portal/webview.py:public_wifi_portal"
  --hidden-import=PIL._tkinter_finder --hidden-import=PIL._imagingtk`.
- `packaging/linux/build_packages.sh <version> <binary> <outdir>` builds
  `PublicWifiPortal-<version>-linux-<arch>.deb` (with `Recommends:
  network-manager, python3-gi, gir1.2-webkit2-4.1`) and
  `PublicWifiPortal-<version>-linux-<uname -m>.rpm`. Both install
  `/usr/bin/public-wifi-portal`, a desktop entry and a 256 px icon.
- Release globs upload only `*.deb` and `*.rpm` from the artifact directory.
