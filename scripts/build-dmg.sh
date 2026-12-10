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

dmg_root="$build_dir/dmg-root"
dmg_bg_dir="$dmg_root/.background"
dmg_bg="$dmg_bg_dir/background.png"
rw_dmg="$build_dir/${package_name}-${version}-macos-${package_arch}-rw.dmg"
mount_dir="$build_dir/dmg-mount"
volume_name="ManageSieve GUI"

rm -rf "$dmg_root" "$mount_dir" "$rw_dmg"
mkdir -p "$dmg_bg_dir" "$mount_dir"

ditto "$app_bundle" "$dmg_root/ManageSieve GUI.app"
ln -s /Applications "$dmg_root/Applications"

# Render a clean drag-and-drop background image using PySide6 (already installed in build_venv)
"$python_bin" - "$dmg_bg" <<'EOF'
import sys
from PySide6.QtCore import QPointF, QRectF, Qt
from PySide6.QtGui import QColor, QFont, QGuiApplication, QImage, QPainter, QPainterPath, QPen

app = QGuiApplication.instance() or QGuiApplication([])
width, height = 560, 360
image = QImage(width, height, QImage.Format_ARGB32)
image.fill(QColor("#F5F6F8"))

painter = QPainter(image)
painter.setRenderHint(QPainter.Antialiasing, True)
painter.setRenderHint(QPainter.TextAntialiasing, True)

# Subtle dashed arrow from app icon (left) to Applications folder (right)
arrow_color = QColor("#8E95A2")
pen = QPen(arrow_color, 3.0, Qt.SolidLine, Qt.RoundCap, Qt.RoundJoin)
painter.setPen(pen)
painter.drawLine(QPointF(238, 165), QPointF(322, 165))

head = QPainterPath()
head.moveTo(311, 155)
head.lineTo(324, 165)
head.lineTo(311, 175)
painter.drawPath(head)

# Subtle hint text at the bottom
font = QFont("Helvetica Neue", 12)
painter.setFont(font)
painter.setPen(QColor("#6E7681"))
painter.drawText(
    QRectF(0, 295, width, 30),
    Qt.AlignCenter,
    "Drag ManageSieve GUI to Applications to install",
)
painter.end()

if not image.save(sys.argv[1], "PNG"):
    raise SystemExit("Failed to save DMG background image")
EOF

hdiutil create \
    -volname "$volume_name" \
    -srcfolder "$dmg_root" \
    -ov \
    -format UDRW \
    -fs HFS+ \
    "$rw_dmg"

device=""
cleanup_mount() {
    if [[ -n "$device" ]]; then
        hdiutil detach "$device" -quiet >/dev/null 2>&1 || hdiutil detach "$device" -force -quiet >/dev/null 2>&1 || true
    fi
}
trap cleanup_mount EXIT

attach_output="$(hdiutil attach -readwrite -noverify -noautoopen -mountpoint "$mount_dir" "$rw_dmg")"
device="$(printf '%s\n' "$attach_output" | awk 'NR==1 {print $1}')"

if command -v osascript >/dev/null 2>&1; then
    osascript <<EOF || echo "Warning: Finder layout customization skipped (headless environment?)." >&2
tell application "Finder"
    set dmgFolder to (POSIX file "$mount_dir") as alias
    tell folder dmgFolder
        open
        set current view of container window to icon view
        set toolbar visible of container window to false
        set statusbar visible of container window to false
        set the bounds of container window to {200, 120, 760, 480}
        set viewOptions to the icon view options of container window
        set arrangement of viewOptions to not arranged
        set icon size of viewOptions to 104
        set text size of viewOptions to 13
        try
            set background picture of viewOptions to file ".background:background.png"
        end try
        set position of item "ManageSieve GUI.app" of container window to {155, 165}
        set position of item "Applications" of container window to {405, 165}
        close
        open
        update without registering applications
        delay 1
        close
    end tell
end tell
EOF
fi

sync
hdiutil detach "$device" -quiet || hdiutil detach "$device" -force -quiet
device=""

hdiutil convert "$rw_dmg" -format UDZO -imagekey zlib-level=9 -ov -o "$artifact"
rm -f "$rw_dmg"
echo "Built $artifact"
