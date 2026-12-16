<p align="center">
  <img src="assets/icon.png" alt="Public Wi-Fi Portal icon" width="128">
</p>

# 📶 Public Wi-Fi Portal

A small **Ubuntu** desktop app that does what Android does automatically on
public Wi-Fi: detects the **captive portal** and opens its sign-in page so you
can enter a phone number or Wi-Fi card code and get internet access.

Android's portal pop-up never appears on Ubuntu, so this app probes the network
itself, shows when a sign-in is required, and lets you sign in from a built-in
WebKit window or your default browser. Once the network is online, the app
notices it and closes the sign-in window.

## ✨ Features

- 🔍 **Captive portal detection** — probes Ubuntu, Google, Apple and Firefox connectivity-check endpoints
- 🔗 **Sign-in page discovery** — takes the portal URL from the HTTP redirect (`Location`), a `<meta http-equiv="refresh">` target, or the intercepted probe URL
- 🪟 **Built-in WebKit login window** — opens the portal page in a separate WebKit2GTK window when `python3-gi` and `gir1.2-webkit2-4.1` are installed
- 🌐 **Browser fallback** — opens the page in the system browser when WebKit is unavailable, and always offers an explicit **Open in Browser** button
- ✅ **Automatic verification** — re-checks the network in the background; when internet appears, shows **Internet available** and closes the embedded login window
- 📡 **Wi-Fi info** — shows the active SSID and interface via `nmcli` (optional)
- ⚙️ **Auto-open toggle** — optionally opens the sign-in page automatically once per portal URL
- 🌍 **Interface languages** — English and Russian, following the OS locale on first launch
- 🔄 **Update check** — optional check of the latest GitHub release at launch, with a direct `.deb`/`.rpm` download link
- 🎨 **Custom icon** — window, About dialog and executables share one generated icon
- 📦 **Installers** — `.deb` and `.rpm` packages built by CI
- ℹ️ **About dialog** — version, license, author and description

## 🖼️ Screenshot

<p align="center">
  <img src="assets/screenshot.png" alt="Public Wi-Fi Portal main window" width="760">
</p>

## 🧠 Why Ubuntu Does Not Redirect

A captive portal does not send a special "login" signal. It blocks traffic and
intercepts plain HTTP requests until you authenticate. Android sends a
connectivity probe by itself and opens the intercepted page; a desktop Ubuntu
session usually just shows "connected, no internet" without opening anything.

Public Wi-Fi Portal performs the same job without root privileges:

1. **Probe** — sends a direct HTTP `GET` (no proxy, no redirect following) to
   well-known connectivity-check endpoints:
   - `http://connectivity-check.ubuntu.com/` → expects HTTP 204
   - `http://connectivitycheck.gstatic.com/generate_204` → expects HTTP 204
   - `http://captive.apple.com/hotspot-detect.html` → expects HTTP 200 with `Success`
   - `http://detectportal.firefox.com/success.txt` → expects HTTP 200 with `success`
2. **Classify** —
   - any probe gets its expected response → **Internet available**;
   - any probe gets a redirect or an unexpected body → **Wi-Fi sign-in required**,
     and the portal URL is taken from `Location`, a meta-refresh target, or the
     probe URL itself;
   - every probe fails to connect → **No connection**.
3. **Open and verify** — the sign-in page opens in the embedded WebKit window
   (or the browser). The app keeps checking every few seconds; after you sign
   in and a probe succeeds, the state becomes **Internet available** and the
   embedded window closes automatically.

The app never sees or stores your credentials: you enter them on the portal's
own page. Only `http://` and `https://` URLs are ever opened. No data is sent
anywhere except the connectivity-check probes and the optional GitHub update
check.

## 📦 Download

Installers are published with every release:

| Platform | Installer | Install |
|----------|-----------|---------|
| Debian / Ubuntu | `PublicWifiPortal-<version>-linux-amd64.deb` | `sudo apt install ./<file>.deb` |
| Fedora / RHEL / openSUSE | `PublicWifiPortal-<version>-linux-<arch>.rpm` | `sudo dnf install ./<file>.rpm` or `sudo zypper install ./<file>.rpm` |

| Platform | Uninstall |
|----------|-----------|
| Debian / Ubuntu | `sudo apt remove public-wifi-portal` |
| Fedora / RHEL / openSUSE | `sudo dnf remove public-wifi-portal` or `sudo zypper remove public-wifi-portal` |

The installers are unsigned. The application itself runs without administrator
rights after installation.

### Optional system packages

The `.deb` recommends them, but you can also install them explicitly:

```bash
sudo apt install python3-gi gir1.2-webkit2-4.1 network-manager
```

- `python3-gi` + `gir1.2-webkit2-4.1` — embedded WebKit sign-in window.
  Without them the sign-in page opens in the default browser.
- `network-manager` (`nmcli`) — display of the current Wi-Fi SSID. Portal
  detection works without it.

## 📥 Installation from Source

```bash
git clone https://github.com/PavlenkoEvgeniy/python-public-wifi-connection.git
cd python-public-wifi-connection
python3 -m venv .venv
source .venv/bin/activate
pip install -e ".[dev]"
```

Minimum dependency: `Pillow>=10`. Tkinter (`python3-tk` on Ubuntu) is required
to run the GUI.

## 🚀 Running

```bash
python main.py
```

Or, after installation:

```bash
python -m public_wifi_portal
public-wifi-portal
```

### How to Use

1. Connect to a public Wi-Fi network as usual.
2. Start **Public Wi-Fi Portal**. It checks the network immediately and then
   every few seconds.
3. If the status is **Wi-Fi sign-in required**, the portal URL is shown and the
   sign-in page opens automatically (unless you turned auto-open off).
4. Enter your phone number / Wi-Fi card code on the portal page.
5. When the app shows **Internet available**, you are online. Use **Check
   Again** at any time to re-check immediately.

## 📁 Project Structure

```
src/public_wifi_portal/
├── app.py             # bootstrap, logging, --webview helper mode
├── config.py          # constants and defaults
├── portal.py          # connectivity probes and captive portal classification
├── wifi_info.py       # current Wi-Fi SSID/interface via nmcli/iwgetid
├── login_opener.py    # WebKit helper launch, browser fallback, LoginHandle
├── webview.py         # standalone WebKit2GTK window (run by system Python)
├── settings_store.py  # versioned JSON settings
├── update_checker.py  # optional GitHub release check
├── i18n.py            # JSON language catalogs (locales/en.json, ru.json)
├── icon.py            # bundled icon loader
├── positioning.py     # window and dialog placement
├── dialogs.py         # About, update and message dialogs
└── ui.py              # Tkinter main window
```

Detection, Wi-Fi reading, settings, updates and the WebKit helper are Tk-free
and covered by tests without a display; the UI tests inject fakes and run under
`xvfb-run` in CI.

## 🧪 Tests

```bash
make test
# or
python -m pytest -v
```

The suite enforces 100% line and branch coverage.

## 🔨 Building

Portable Linux executable:

```bash
make pyinstaller
```

The result is `dist/PublicWifiPortal-linux`.

Installers are built by CI (`.github/workflows/build.yml`):

```bash
bash packaging/linux/build_packages.sh \
  "$(python -c 'from public_wifi_portal import __version__; print(__version__)')" \
  dist/PublicWifiPortal-linux dist/installers
```

The workflow runs tests under `xvfb-run` on Ubuntu, builds the PyInstaller
binary, packages `.deb` and `.rpm`, and creates a GitHub release when a `v*`
tag is pushed.

Regenerate every icon variant (PNG 1024, ICO with sizes 16–256, ICNS, a 256 px
package icon, and the 256 px Linux packaging icon):

```bash
python tools/generate_icon.py
```

## ⚙️ Settings File

Stored at `$XDG_CONFIG_HOME/public-wifi-portal/settings.json` (defaults to
`~/.config/public-wifi-portal/settings.json`). A corrupt file is ignored and
each invalid field falls back to its default.

| Key | Default | Meaning |
|-----|---------|---------|
| `language` | OS locale | Interface language (`en` or `ru`); applies after restart |
| `auto_open` | `true` | Open the sign-in page automatically once per portal URL |
| `check_updates` | `true` | Check GitHub for a newer release at startup |

The log file is `app.log` next to settings, rotated at 1 MB.

## 🌍 Interface Languages

English and Russian. Choose a language under **File → Language**; it applies
after the application is restarted. On first launch the language follows the
OS locale and falls back to English.

## 🔄 Update Check

When enabled (the default), the application asks the GitHub Releases API at
startup whether a newer version exists. Only public release metadata is read —
no personal data is sent. If a newer version is found, a dialog shows a direct
download link for the Linux package type of the running distribution. Turn the
automatic check off under **Help → Check for Updates Automatically**.
**Help → Check for Updates…** runs a check on demand.

## ℹ️ About

- **Version:** 1.0.0
- **License:** MIT
- **Author:** Pavlenko Evgeniy
- **Email:** [pavlenkoevgeniy85@gmail.com](mailto:pavlenkoevgeniy85@gmail.com)

Copyright © 2026
