Name:           managesieve-gui
Version:        @VERSION@
Release:        1%{?dist}
Summary:        Native Qt GUI client for ManageSieve
License:        MIT
URL:            https://github.com/johannjdk/ManageSieve-GUI
BuildArch:      noarch

Requires:       python3
Requires:       python3-pyside6
Requires:       hicolor-icon-theme

%description
ManageSieve GUI provides a lightweight native Qt interface for managing
server-side Sieve mail filter scripts.

%install
mkdir -p %{buildroot}%{_bindir}
mkdir -p %{buildroot}%{python3_sitelib}
mkdir -p %{buildroot}%{_datadir}/applications
mkdir -p %{buildroot}%{_datadir}/icons/hicolor/256x256/apps
mkdir -p %{buildroot}%{_datadir}/pixmaps

install -Dm755 %{_sourcedir}/scripts/launcher.py %{buildroot}%{_bindir}/managesieve-gui
install -Dm644 %{_sourcedir}/assets/io.github.johannjdk.ManageSieveGui.desktop \
    %{buildroot}%{_datadir}/applications/io.github.johannjdk.ManageSieveGui.desktop
install -Dm644 %{_sourcedir}/assets/managesieve-gui.png \
    %{buildroot}%{_datadir}/icons/hicolor/256x256/apps/io.github.johannjdk.ManageSieveGui.png
install -Dm644 %{_sourcedir}/assets/managesieve-gui.png \
    %{buildroot}%{_datadir}/pixmaps/io.github.johannjdk.ManageSieveGui.png

cp -a %{_sourcedir}/managesieve_gui %{buildroot}%{python3_sitelib}/
find %{buildroot}%{python3_sitelib}/managesieve_gui -type d -name __pycache__ -prune -exec rm -rf {} +
find %{buildroot}%{python3_sitelib}/managesieve_gui -type f -name '*.pyc' -delete

%files
%{_bindir}/managesieve-gui
%{python3_sitelib}/managesieve_gui
%{_datadir}/applications/io.github.johannjdk.ManageSieveGui.desktop
%{_datadir}/icons/hicolor/256x256/apps/io.github.johannjdk.ManageSieveGui.png
%{_datadir}/pixmaps/io.github.johannjdk.ManageSieveGui.png
