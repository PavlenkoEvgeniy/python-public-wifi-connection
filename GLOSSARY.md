# Glossary

- **Captive portal** — a network access control mechanism that blocks internet
  traffic until the user authenticates or accepts terms on a web page served by
  the network. _Avoid_: hotspot (a hotspot is the Wi-Fi access point or network
  itself, which may or may not use a captive portal).
- **Probe endpoint** — a well-known, plain-HTTP connectivity-check URL together
  with the response that proves the network is online. The default set covers
  Ubuntu, Google, Apple and Firefox endpoints.
- **Probe** — one direct HTTP request to one probe endpoint, made without
  following redirects and without using system proxy settings.
- **Expected response** — the status code (and, where applicable, the body
  marker) defined for a probe endpoint that means traffic reached the real
  server unmodified.
- **Check cycle** — one complete round of probes that produces a network state:
  triggered at startup, manually by the user, or periodically by the timer.
- **Network state** — the result of a check cycle. One of:
  - **Online** (`online`) — at least one probe received its expected response.
  - **Portal required** (`portal`) — no probe proved online, but at least one
    was answered by a captive portal; a portal URL is available.
  - **Offline** (`offline`) — no probe got any answer.
  - **Checking** — a check cycle is in progress; not a persisted state.
- **Portal URL** — the address of the captive portal's sign-in page. Taken from
  a redirect's `Location` header, a `<meta http-equiv="refresh">` target, or
  the intercepted probe URL. Must be an `http://` or `https://` address.
- **Sign-in page** — the captive portal's web page opened for the user to enter
  a phone number, Wi-Fi card code, or other credentials. _Avoid_: login page
  (use **sign-in page** in user-visible English text and docs).
- **Embedded login window** — a separate WebKit2GTK window launched by the app
  to display the sign-in page. Optional: it exists only when the system Python
  provides PyGObject and WebKit2GTK.
- **Browser fallback** — opening the sign-in page in the user's default browser
  when the embedded login window is unavailable.
- **Auto-open** — opening the sign-in page automatically when a portal is
  detected, at most once per portal URL until the network becomes online again.
  Controlled by the `auto_open` setting.
- **Wi-Fi connection** — the active Wi-Fi interface and its SSID as reported by
  NetworkManager (`nmcli`) or `iwgetid`. Informational only; portal detection
  never depends on it.
- **Interface language** — the language of user-visible text (menus, labels,
  statuses, dialogs, error messages), stored as `language` in settings and
  applied after a restart. Not the OS locale.
- **Source language** — English; the fallback catalog and the language of
  message IDs.
- **Translation catalog** — the complete set of interface strings for one
  interface language, keyed by symbolic message IDs.
- **Settings** — persisted preferences stored as versioned JSON in the user's
  config directory: `language`, `auto_open`, `check_updates`.
- **Update check** — an optional, at most once-per-launch query of the
  project's public GitHub release metadata. Sends no user data.
- **Release asset** — a downloadable package attached to a release; the update
  check selects the Linux package type matching the running distribution
  (`.deb` or `.rpm`), falling back to the release page.
