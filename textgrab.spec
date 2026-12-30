Name:           textgrab
Version:        0.3.0
Release:        1%{?dist}
Summary:        Select any part of the screen and copy its text
License:        MIT
URL:            https://github.com/callmegautam/textgrab
Source0:        %{name}-%{version}.tar.gz
BuildArch:      noarch

BuildRequires:  desktop-file-utils
Requires:       python3
Requires:       python3-pyside6
Requires:       python3-gobject
Requires:       tesseract
Requires:       tesseract-langpack-eng
Requires:       wl-clipboard
Recommends:     grim
Recommends:     xclip

%description
Drag over any part of the screen and its text is read with Tesseract and copied
to the clipboard.

%prep
%autosetup

%build

%install
install -Dpm0755 textgrab.py %{buildroot}%{_bindir}/textgrab
desktop-file-install --dir=%{buildroot}%{_datadir}/applications textgrab.desktop
install -Dpm0644 textgrab.desktop %{buildroot}%{_datadir}/kglobalaccel/textgrab.desktop
install -d %{buildroot}%{_sysconfdir}/xdg/autostart
sed -e 's|^Exec=.*|Exec=textgrab --background|' -e '/^X-KDE-Shortcuts=/d' textgrab.desktop \
    > %{buildroot}%{_sysconfdir}/xdg/autostart/textgrab.desktop

%check
desktop-file-validate %{buildroot}%{_datadir}/applications/textgrab.desktop

%files
%license LICENSE
%doc README.md
%{_bindir}/textgrab
%{_datadir}/applications/textgrab.desktop
%{_datadir}/kglobalaccel/textgrab.desktop
%config(noreplace) %{_sysconfdir}/xdg/autostart/textgrab.desktop

%changelog
* Wed Dec 30 2026 Gautam Suthar <iamgautamsuthar@outlook.com> - 0.3.0-1
- Tables and columns, X11 and other desktops, uninstall option

* Mon Dec 07 2026 Gautam Suthar <iamgautamsuthar@outlook.com> - 0.2.0-1
- Initial package
