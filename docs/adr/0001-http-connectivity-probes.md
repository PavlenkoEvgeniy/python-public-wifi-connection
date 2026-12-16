# 1. Detect captive portals with direct HTTP connectivity probes

- **Status:** Accepted
- **Date:** 2026-12-16

## Context

On Ubuntu, connecting to public Wi-Fi does not open the captive portal's
sign-in page the way Android does. NetworkManager knows whether connectivity
is limited (`nmcli` connectivity check), but that state does not give the
portal URL, depends on NetworkManager configuration, and may be stale or
marked "limited" even when login is already possible. The app must work
without root privileges, on any Ubuntu desktop, and be testable without a
real network.

## Decision

Implement detection in `portal.py` as a list of probe endpoints
(`ProbeEndpoint(url, expected_status, expected_marker)`). Each probe sends one
direct HTTP `GET` via `http.client`, bypassing environment proxies and not
following redirects. An expected status (and optional body marker) proves the
network is online. A redirect or unexpected response means a captive portal
intercepted the request; the portal URL is taken from the `Location` header,
a `<meta http-equiv="refresh">` target, or the probe URL itself. If no probe
answers, the network is offline. Probing continues until an online response is
found; otherwise the first portal response supplies the sign-in URL.

Probe endpoints cover Ubuntu, Google, Apple and Firefox; any one online
response is enough because a captive portal typically intercepts all of them.
The fetch function is injectable, so every classification path is unit-tested
without network access. Reading the Wi-Fi SSID via `nmcli`/`iwgetid` is a
separate optional module and never affects the network state.

## Consequences

- No NetworkManager, root, or external Python dependency is required for
  detection; it works the same under NetworkManager, systemd-networkd, or
  manual configuration.
- The app obtains a concrete portal URL whenever the portal redirects or
  returns HTML with a meta refresh; JavaScript-only redirects keep the probe
  URL, which still lands on the portal page in a browser.
- An HTTPS-only portal that does not intercept plain HTTP probes will look
  offline; the user can still use **Check Again** and open the probe-derived
  URL manually if needed.
- Unit tests cover every outcome (online, portal via redirect/meta/body,
  offline, probe exceptions, probe ordering) purely in-process.
