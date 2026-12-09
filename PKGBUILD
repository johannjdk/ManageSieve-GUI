pkgname=managesieve-gui-qt
pkgver=0.1.0
pkgrel=1
pkgdesc='Native Qt GUI client for ManageSieve'
arch=('any')
url='https://github.com/johannjdk/ManageSieve-GUI'
license=('MIT')
depends=('python' 'pyside6')
conflicts=('managesieve-gui')
source=("${pkgname}-${pkgver}.tar.gz")
sha256sums=('SKIP')

package() {
    local source_dir="${srcdir}/${pkgname}-${pkgver}"

    install -Dm755 "${source_dir}/scripts/launcher.py" "${pkgdir}/usr/bin/managesieve-gui"
    install -Dm644 "${source_dir}/assets/io.github.johannjdk.ManageSieveGui.desktop" \
        "${pkgdir}/usr/share/applications/io.github.johannjdk.ManageSieveGui.desktop"
    install -Dm644 "${source_dir}/assets/managesieve-gui.png" \
        "${pkgdir}/usr/share/icons/hicolor/256x256/apps/io.github.johannjdk.ManageSieveGui.png"
    install -Dm644 "${source_dir}/assets/managesieve-gui.png" \
        "${pkgdir}/usr/share/pixmaps/io.github.johannjdk.ManageSieveGui.png"
    local site_packages
    site_packages="$(/usr/bin/python -c 'import sysconfig; print(sysconfig.get_paths()["purelib"])')"
    mkdir -p "${pkgdir}${site_packages}"
    cp -r --no-preserve=ownership "${source_dir}/managesieve_gui" "${pkgdir}${site_packages}/"
    find "${pkgdir}${site_packages}/managesieve_gui" -type d -name __pycache__ -prune -exec rm -rf {} +
    find "${pkgdir}${site_packages}/managesieve_gui" -type f -name '*.pyc' -delete
}
