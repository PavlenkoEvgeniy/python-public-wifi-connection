Name:           public-wifi-portal
Version:        @VERSION@
Release:        1
Summary:        Detect captive portals on public Wi-Fi and sign in on Ubuntu
License:        MIT
URL:            https://github.com/PavlenkoEvgeniy/python-public-wifi-connection
BuildArch:      %{_arch}

# The PyInstaller one-file payload follows the ELF image; stripping it could
# damage the archive, so skip the post-install strip and byte-compile steps.
%global __os_install_post %{nil}

%description
Public Wi-Fi Portal probes connectivity check endpoints, detects a captive
portal, and opens its sign-in page in a WebKit window or the default browser.
The application is a self-contained PyInstaller build.

%install
install -Dm755 %{_sourcedir}/PublicWifiPortal %{buildroot}%{_bindir}/public-wifi-portal
install -Dm644 %{_sourcedir}/public-wifi-portal.desktop %{buildroot}%{_datadir}/applications/public-wifi-portal.desktop
install -Dm644 %{_sourcedir}/public-wifi-portal.png %{buildroot}%{_datadir}/icons/hicolor/256x256/apps/public-wifi-portal.png

%files
%{_bindir}/public-wifi-portal
%{_datadir}/applications/public-wifi-portal.desktop
%{_datadir}/icons/hicolor/256x256/apps/public-wifi-portal.png
