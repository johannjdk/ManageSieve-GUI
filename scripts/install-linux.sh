#!/bin/sh
# Install the latest ManageSieve GUI release on supported Linux distributions.
set -eu

repo="johannjdk/ManageSieve-GUI"

if [ -t 1 ]; then
  cyan="$(printf '\033[1;36m')"
  green="$(printf '\033[1;32m')"
  red="$(printf '\033[1;31m')"
  reset="$(printf '\033[0m')"
else
  cyan=''
  green=''
  red=''
  reset=''
fi

info() { printf '%s==>%s %s\n' "$cyan" "$reset" "$1"; }
success() { printf '%s==>%s %s\n' "$green" "$reset" "$1"; }
die() { printf '%sError:%s %s\n' "$red" "$reset" "$1" >&2; exit 1; }

[ "$(uname -s)" = "Linux" ] || die "This installer supports Linux only."
[ -r /etc/os-release ] || die "Could not identify your Linux distribution."

# shellcheck disable=SC1091
. /etc/os-release
distribution="${ID:-} ${ID_LIKE:-}"

case " $distribution " in
  *" debian "*|*" ubuntu "*) package_type="deb" ;;
  *" arch "*|*" manjaro "*|*" endeavouros "*) package_type="arch" ;;
  *" fedora "*|*" rhel "*|*" centos "*|*" rocky "*|*" almalinux "*) package_type="rpm" ;;
  *) die "Unsupported distribution: ${PRETTY_NAME:-unknown}. Use Debian, Ubuntu, Arch, Fedora, or a compatible distribution." ;;
esac

if command -v sudo >/dev/null 2>&1; then
  use_sudo=true
elif [ "$(id -u)" -eq 0 ]; then
  use_sudo=false
else
  die "Administrator access is required. Install sudo or run this script as root."
fi

tmp_dir="$(mktemp -d)"
trap 'rm -rf "$tmp_dir"' EXIT HUP INT TERM

run_as_root() {
  if [ "$use_sudo" = true ]; then
    sudo "$@"
  else
    "$@"
  fi
}

download() {
  target="$1"
  source_url="$2"
  if command -v curl >/dev/null 2>&1; then
    curl --fail --location --show-error --progress-bar --output "$target" "$source_url"
  elif command -v wget >/dev/null 2>&1; then
    wget --show-progress --output-document="$target" "$source_url"
  else
    die "curl or wget is required to download the release."
  fi
}

info "Detected ${PRETTY_NAME:-$ID}"

info "Determining the latest release..."
release_tag=""
if command -v curl >/dev/null 2>&1; then
  release_tag="$(curl -fsSI "https://github.com/${repo}/releases/latest" 2>/dev/null | tr -d '\r' | awk -F'/' '/[Ll]ocation:/ {print $NF}')"
elif command -v wget >/dev/null 2>&1; then
  release_tag="$(wget --spider --max-redirect=0 "https://github.com/${repo}/releases/latest" 2>&1 | tr -d '\r' | awk -F'/' '/[Ll]ocation:/ {print $NF}')"
fi
[ -n "$release_tag" ] || die "Could not determine the latest release from GitHub."
version="${release_tag#v}"
release_url="https://github.com/${repo}/releases/download/${release_tag}"

case "$package_type" in
  deb)
    command -v dpkg >/dev/null 2>&1 || die "dpkg is required for Debian-based installations."
    command -v apt-get >/dev/null 2>&1 || die "apt-get is required for Debian-based installations."

    has_system_pyside=false
    if command -v apt-cache >/dev/null 2>&1; then
      if apt-cache show python3-pyside6.qtwidgets >/dev/null 2>&1 || apt-cache show python3-pyside6 >/dev/null 2>&1; then
        has_system_pyside=true
      fi
    fi

    if [ "$has_system_pyside" = true ]; then
      package="$tmp_dir/managesieve-gui-${version}-linux-debian-ubuntu.deb"
      info "Downloading the Debian/Ubuntu package (${release_tag})..."
      download "$package" "$release_url/managesieve-gui-${version}-linux-debian-ubuntu.deb"
      info "Installing ManageSieve GUI..."
      if ! run_as_root dpkg -i "$package"; then
        info "Installing required dependencies..."
        run_as_root apt-get update
        if ! run_as_root apt-get install -f -y; then
          info "System dependencies could not be resolved. Installing standalone bundle..."
          package="$tmp_dir/managesieve-gui-${version}-linux-debian-ubuntu-standalone.deb"
          download "$package" "$release_url/managesieve-gui-${version}-linux-debian-ubuntu-standalone.deb"
          run_as_root dpkg -i "$package"
        fi
      fi
    else
      info "Distribution does not provide python3-pyside6 package (e.g. Ubuntu 22.04/24.04, Pop!_OS)."
      info "Downloading standalone package with bundled dependencies (${release_tag})..."
      package="$tmp_dir/managesieve-gui-${version}-linux-debian-ubuntu-standalone.deb"
      download "$package" "$release_url/managesieve-gui-${version}-linux-debian-ubuntu-standalone.deb"
      info "Installing ManageSieve GUI..."
      if ! run_as_root dpkg -i "$package"; then
        run_as_root apt-get update
        run_as_root apt-get install -f -y
      fi
    fi
    ;;
  arch)
    command -v pacman >/dev/null 2>&1 || die "pacman is required for Arch-based installations."
    package="$tmp_dir/managesieve-gui-qt-${version}-linux-arch.pkg.tar.zst"
    info "Downloading the latest Arch Linux package (${release_tag})..."
    download "$package" "$release_url/managesieve-gui-qt-${version}-linux-arch.pkg.tar.zst"
    info "Installing ManageSieve GUI..."
    if pacman -Q managesieve-gui >/dev/null 2>&1; then
      info "The old managesieve-gui package conflicts with managesieve-gui-qt. Confirm its removal to continue."
      run_as_root pacman -U --needed "$package" < /dev/tty
    else
      run_as_root pacman -U --needed --noconfirm "$package"
    fi
    ;;
  rpm)
    command -v rpm >/dev/null 2>&1 || die "rpm is required for RPM-based installations."
    package="$tmp_dir/managesieve-gui-${version}-linux-fedora-rhel.noarch.rpm"
    info "Downloading the latest Fedora/RPM package (${release_tag})..."
    download "$package" "$release_url/managesieve-gui-${version}-linux-fedora-rhel.noarch.rpm"
    info "Installing ManageSieve GUI..."
    if command -v dnf >/dev/null 2>&1; then
      run_as_root dnf install -y "$package"
    else
      run_as_root yum install -y "$package"
    fi
    ;;
esac

success "ManageSieve GUI is installed. You can launch it from the application menu."
