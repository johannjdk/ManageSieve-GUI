#!/usr/bin/env bash
set -euo pipefail

project_root="$(cd "$(dirname "${BASH_SOURCE[0]}")/.." && pwd)"
package_name="managesieve-gui"
version="$(sed -n 's/^version = "\(.*\)"$/\1/p' "$project_root/pyproject.toml")"
build_dir="$project_root/build/macos"
output_dir="$project_root/dist"

case "$(uname -m)" in
    arm64)
        package_arch="arm64"
        ;;
    x86_64)
        package_arch="x64"
        ;;
    *)
        echo "Unsupported macOS architecture: $(uname -m)" >&2
        exit 1
        ;;
esac

artifact="$output_dir/${package_name}-${version}-macos-${package_arch}.dmg"
iconset="$build_dir/ManageSieveGUI.iconset"
icon="$build_dir/ManageSieveGUI.icns"

command -v hdiutil >/dev/null || {
    echo "hdiutil is required to build a macOS disk image." >&2
    exit 1
}

rm -rf "$build_dir"
mkdir -p "$build_dir/work" "$build_dir/spec" "$output_dir" "$iconset"

for size in 16 32 128 256 512; do
    sips -z "$size" "$size" "$project_root/assets/managesieve-gui.png" \
        --out "$iconset/icon_${size}x${size}.png" >/dev/null
    doubled_size=$((size * 2))
    sips -z "$doubled_size" "$doubled_size" "$project_root/assets/managesieve-gui.png" \
        --out "$iconset/icon_${size}x${size}@2x.png" >/dev/null
done
iconutil -c icns "$iconset" -o "$icon"

build_venv="$build_dir/build-venv"
python3 -m venv "$build_venv"
python_bin="$build_venv/bin/python"

"$python_bin" -m pip install --upgrade pip
"$python_bin" -m pip install "$project_root" pyinstaller

"$python_bin" -m PyInstaller \
    --noconfirm \
    --clean \
    --windowed \
    --name "ManageSieve GUI" \
    --icon "$icon" \
    --osx-bundle-identifier "io.github.johannjdk.ManageSieveGui" \
    --add-data "$project_root/assets:assets" \
    --distpath "$build_dir/dist" \
    --workpath "$build_dir/work" \
    --specpath "$build_dir/spec" \
    "$project_root/run_managesieve.py"

app_bundle="$build_dir/dist/ManageSieve GUI.app"
plist="$app_bundle/Contents/Info.plist"
set_plist_version() {
    local key="$1"

    if /usr/libexec/PlistBuddy -c "Print :$key" "$plist" >/dev/null 2>&1; then
        /usr/libexec/PlistBuddy -c "Set :$key $version" "$plist"
    else
        /usr/libexec/PlistBuddy -c "Add :$key string $version" "$plist"
    fi
}

set_plist_version "CFBundleShortVersionString"
set_plist_version "CFBundleVersion"

codesign --force --deep --sign - "$app_bundle"
codesign --verify --deep --strict --verbose=2 "$app_bundle"

hdiutil create -volname "ManageSieve GUI" -srcfolder "$app_bundle" -ov -format UDZO "$artifact"
echo "Built $artifact"
