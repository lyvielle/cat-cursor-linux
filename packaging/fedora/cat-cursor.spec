%global debug_package %{nil}

Name:           cat-cursor
Version:        1.7.0
Release:        1%{?dist}
Summary:        Animated character that chases your mouse pointer

License:        LicenseRef-Unlicensed
URL:            https://github.com/lyvielle/cat-cursor-linux
Source0:        %{url}/archive/v%{version}/%{name}-%{version}.tar.gz

BuildRequires:  gcc
BuildRequires:  python3
BuildRequires:  python3-pyside6
Requires:       python3 >= 3.10
Requires:       python3-pyside6
Requires:       python3-evdev
# Fedora and openSUSE name the Qt 6 parts differently
%if 0%{?suse_version}
Requires:       qt6-wayland
Requires:       qt6-multimedia
Requires:       layer-shell-qt6
%else
Requires:       qt6-qtwayland
Requires:       qt6-qtmultimedia
Requires:       layer-shell-qt
%endif
Recommends:     wireplumber

%description
Cat Cursor puts an animated cat (or fox, bunny, bear, puppy, duck, superhero, emoji
or your own picture) on your desktop that runs after your mouse pointer, plays
with toys when you leave the mouse alone and reacts to clicks and scrolling.

Works on KDE Plasma, GNOME, Hyprland and other Wayland desktops, and on X11.

%prep
%autosetup -n cat-cursor-linux-%{version}

%build
bash packaging/install-files.sh "$PWD/stage" %{_prefix} %{__python3}

%install
cp -a stage/. %{buildroot}/

%check
PYTHONDONTWRITEBYTECODE=1 QT_QPA_PLATFORM=offscreen CATCURSOR_DIR="$PWD/check" %{buildroot}%{_datadir}/%{name}/cat-cursor --logictest > check.log || { cat check.log; exit 1; }
tail -1 check.log

%post
udevadm control --reload-rules >/dev/null 2>&1 || :
udevadm trigger --subsystem-match=input --action=change >/dev/null 2>&1 || :

%postun
udevadm control --reload-rules >/dev/null 2>&1 || :

%files
%doc README.md
%{_bindir}/%{name}
%{_datadir}/%{name}/
%{_prefix}/lib/%{name}/
%{_datadir}/applications/cat-cursor.desktop
%{_datadir}/metainfo/cat-cursor.metainfo.xml
%{_datadir}/icons/hicolor/*/apps/cat-cursor.png
%{_datadir}/gnome-shell/extensions/cat-cursor@lyvielle.github.io/
%{_prefix}/lib/udev/rules.d/72-cat-cursor-pointer.rules

%changelog
* Fri Jan 01 2027 lyvielle <124524827+lyvielle@users.noreply.github.com> - 1.7.0-1
- Exact pointer position on niri and Sway
- Reacts to touchpad taps and scrolling
- The cat no longer hides as if you were typing after a click

* Thu Dec 31 2026 lyvielle <124524827+lyvielle@users.noreply.github.com> - 1.6.1-1
- Find KWin without session variables, accept gaming mice that also act as a keyboard

* Wed Dec 30 2026 lyvielle <124524827+lyvielle@users.noreply.github.com> - 1.6.0-1
- New duck character with its own moves and sounds
- Baseball cap for every animal
- cat-cursor --toggle always starts with the cat on

* Wed Dec 30 2026 lyvielle <124524827+lyvielle@users.noreply.github.com> - 1.5.1-1
- Drawing with the processor uses about a quarter of the processor time
- Smooth animation while the cat lies down to sleep

* Wed Dec 30 2026 lyvielle <124524827+lyvielle@users.noreply.github.com> - 1.5.0-1
- Draws with the graphics card when it can, with a switch in the Cursor tab to use the processor

* Tue Dec 29 2026 lyvielle <124524827+lyvielle@users.noreply.github.com> - 1.4.1-1
- GNOME: the top bar stays visible while Cat Cursor runs

* Sun Dec 27 2026 lyvielle <124524827+lyvielle@users.noreply.github.com> - 1.4.0-1
- Cat Cursor 1.4 for Linux: languages, toys, play move, the two new settings designs, your own pointer picture
- GNOME on Wayland (with a small GNOME Shell extension), Hyprland through its socket, any Wayland desktop through XWayland
- Smoother while a colour picker or other dialog is open; less CPU while drawing
- Builds for openSUSE from the same spec

* Fri Dec 25 2026 Sean Muilenburg <InsanityGamer@users.noreply.github.com> - 1.3.0-6
- Install generated cursor themes into ~/.icons as well as ~/.local/share/icons so plasma-apply-cursortheme and libXcursor discover and apply them immediately on Fedora 44
- Also emit org.kde.KGlobalSettings notifyChange(CursorChanged) so KWin reloads updated SVG cursors immediately
- Implement native Wayland ext_idle_notifier_v1 typing detection ("Step aside while I type") with zero keyboard device access

* Fri Dec 25 2026 Sean Muilenburg <InsanityGamer@users.noreply.github.com> - 1.3.0-1
- Initial Fedora Linux port and RPM package for Cat Cursor 1.3.0
