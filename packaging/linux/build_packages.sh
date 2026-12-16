#!/usr/bin/env bash
# Build the Debian and RPM installers from a PyInstaller one-file binary.
#
# Usage: build_packages.sh <version> <pyinstaller-binary> <output-dir>
set -euo pipefail

if [ "$#" -ne 3 ]; then
  echo "usage: $0 <version> <pyinstaller-binary> <output-dir>" >&2
  exit 2
fi

version=$1
binary=$2
outdir=$3
repo_root=$(cd "$(dirname "${BASH_SOURCE[0]}")/../.." && pwd)
workdir=$(mktemp -d)
trap 'rm -rf "$workdir"' EXIT

mkdir -p "$outdir"
architecture=$(dpkg --print-architecture)

# --- Debian package ---------------------------------------------------------
debroot="$workdir/deb"
install -Dm755 "$binary" "$debroot/usr/bin/public-wifi-portal"
install -Dm644 "$repo_root/packaging/linux/public-wifi-portal.desktop" \
  "$debroot/usr/share/applications/public-wifi-portal.desktop"
install -Dm644 "$repo_root/packaging/linux/public-wifi-portal.png" \
  "$debroot/usr/share/icons/hicolor/256x256/apps/public-wifi-portal.png"

mkdir -p "$debroot/DEBIAN"
installed_size=$(du -sk "$debroot" | cut -f1)
cat > "$debroot/DEBIAN/control" <<EOF
Package: public-wifi-portal
Version: $version
Section: network
Priority: optional
Architecture: $architecture
Maintainer: Pavlenko Evgeniy <pavlenkoevgeniy85@gmail.com>
Installed-Size: $installed_size
Depends: libc6
Recommends: network-manager, python3-gi, gir1.2-webkit2-4.1
Description: Detect captive portals on public Wi-Fi and sign in on Ubuntu
 Public Wi-Fi Portal probes connectivity check endpoints, detects a captive
 portal, and opens its sign-in page in a WebKit window or the default browser.
 It is a self-contained PyInstaller build.
EOF
chmod 0644 "$debroot/DEBIAN/control"
dpkg-deb --build --root-owner-group "$debroot" \
  "$outdir/PublicWifiPortal-$version-linux-$architecture.deb"

# --- RPM package ------------------------------------------------------------
topdir="$workdir/rpm"
mkdir -p "$topdir/BUILD" "$topdir/RPMS" "$topdir/SOURCES" \
  "$topdir/SPECS" "$topdir/SRPMS"
cp "$binary" "$topdir/SOURCES/PublicWifiPortal"
cp "$repo_root/packaging/linux/public-wifi-portal.desktop" "$topdir/SOURCES/"
cp "$repo_root/packaging/linux/public-wifi-portal.png" "$topdir/SOURCES/"
sed "s/@VERSION@/$version/g" "$repo_root/packaging/linux/public-wifi-portal.spec" \
  > "$topdir/SPECS/public-wifi-portal.spec"
rpmbuild --define "_topdir $topdir" -bb "$topdir/SPECS/public-wifi-portal.spec"

rpm_path=$(find "$topdir/RPMS" -name '*.rpm' -print -quit)
cp "$rpm_path" "$outdir/PublicWifiPortal-$version-linux-$(uname -m).rpm"

echo "Packages written to $outdir:"
ls -1 "$outdir"
