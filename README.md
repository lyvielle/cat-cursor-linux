![Cat Cursor for Linux: a cat, a fox, a bunny, a bear, a puppy and a duck run in, then paw, peck, talk, play and sleep](docs/banner.webp)

# Cat Cursor for Linux

A little cat that runs after your mouse pointer. Or a fox. Or a bunny.

It works on KDE Plasma, GNOME, Hyprland, most other Wayland desktops and X11.

**[Install](#install)** · **[Turn it on and off](#turn-it-on-and-off)** · **[Characters](#characters)** · **[Desktops](#desktops)** · **[Uninstall](#uninstall)**

[Cat cursor](https://www.catcursor.space) by Bitan Paul costs $5 and runs on Windows, Mac and Linux with X11, KDE or GNOME. This project is based on [brocketdesign's Cat Cursor](https://github.com/brocketdesign/cat-cursor), which is inspired by Bitan Paul's Cat cursor. This Linux port primarily exists for desktops not otherwise supported, like Hyprland. If your desktop is supported, I encourage you to buy [Bitan Paul's Cat cursor](https://www.catcursor.space) and support the original concept's maker.

## Install

Paste this in a terminal and press Enter:

```sh
curl -fsSL https://raw.githubusercontent.com/lyvielle/cat-cursor-linux/main/install.sh | bash
```

Then open **Cat Cursor** from your app menu.

> [!IMPORTANT]
> On **GNOME**, log out and back in once after installing. The cat can't see your pointer before that.

The command asks for your password and works on Ubuntu, Linux Mint, Pop!_OS, Debian, Fedora, openSUSE, Arch, CachyOS, Manjaro, EndeavourOS and distributions based on them. Run it again to update.

<details>
<summary><b>Install a package instead</b></summary>

Download the file for your system, open a terminal in your Downloads folder and run the command next to it.

| System | File | Command |
|---|---|---|
| Ubuntu 26.04 or newer, Debian 13 | [cat-cursor-debian-ubuntu-amd64.deb](https://github.com/lyvielle/cat-cursor-linux/releases/latest/download/cat-cursor-debian-ubuntu-amd64.deb) | `sudo apt install ./cat-cursor-debian-ubuntu-amd64.deb` |
| Fedora 43 or newer | [cat-cursor-fedora-x86_64.rpm](https://github.com/lyvielle/cat-cursor-linux/releases/latest/download/cat-cursor-fedora-x86_64.rpm) | `sudo dnf install ./cat-cursor-fedora-x86_64.rpm` |
| Fedora Atomic, Bazzite | the Fedora file above | `rpm-ostree install ./cat-cursor-fedora-x86_64.rpm`, then restart |
| openSUSE Tumbleweed | [cat-cursor-opensuse-x86_64.rpm](https://github.com/lyvielle/cat-cursor-linux/releases/latest/download/cat-cursor-opensuse-x86_64.rpm) | `sudo zypper install --allow-unsigned-rpm ./cat-cursor-opensuse-x86_64.rpm` |
| Arch, CachyOS, Manjaro, EndeavourOS | [cat-cursor-arch-x86_64.pkg.tar.zst](https://github.com/lyvielle/cat-cursor-linux/releases/latest/download/cat-cursor-arch-x86_64.pkg.tar.zst) | `sudo pacman -U ./cat-cursor-arch-x86_64.pkg.tar.zst` |

On Ubuntu 24.04, Linux Mint 22, Debian 12 and older releases, use the one command above. Their own packages are too old, so the installer gets the missing part (PySide6) from the Python Package Index.

On Arch you can also build it yourself: download [`packaging/arch/PKGBUILD`](packaging/arch/PKGBUILD) and run `makepkg -si` next to it.

</details>

<details>
<summary><b>Read the installer before running it</b></summary>

```sh
git clone https://github.com/lyvielle/cat-cursor-linux.git
cd cat-cursor-linux
less install.sh
./install.sh
```

</details>

## Turn it on and off

| Where | How |
|---|---|
| Any desktop | The cat's icon next to the clock, or the switch at the top right of the settings |
| KDE Plasma | Control-Alt-Shift-C |
| Hyprland | Add `bind = CTRL ALT SHIFT, C, exec, cat-cursor --toggle` to your config |
| Other desktops | Make a keyboard shortcut for `cat-cursor --toggle` |
| When you log in | Turn on **Open when I log in** in the **Cursor** tab |

Quitting brings your normal arrow back. If it ever stays hidden, run `cat-cursor --restore-cursor`.

## It reacts to you

![Eight animals reacting to moving, clicking, dragging, scrolling, shaking the mouse gently and hard, changing the volume, and being left alone](docs/reactions.webp)

Each animal has its own voice. Turn the sounds on or off in the icon's menu, or set their volume in the **Cursor** tab.

## It plays

![A cat with a ball of yarn, a fox with a wind-up mouse, a cat with a feather and a puppy with a plush fish](docs/toys.webp)

Leave the mouse alone for a few seconds and it gets out its toy. Pick one in the **Cursor** tab.

There's also a ball of yarn to throw around the screen, in the icon's menu.

## Characters

![The 13 characters: Midnight, Marmalade, Tuxedo, Calico, Siamese, Smoke, Fox, Bunny, Bear, Puppy, Duck, Santa Paws and Emoji](docs/characters.png)

![A white duck with a backwards baseball cap in front of cream and pink rays. It pecks, quacks and dances. The text says: The Linux edition duck pet](docs/duck.webp)

Six superheroes wait at the end of the **Styles** row. Move fast or click to see their powers.

![The superheroes Voltpaw, Emberfox, Frostbun, Bouldor, Duskclaw and Novahound running with lightning, fire, ice, stones, smoke and stars behind them](docs/heroes.webp)

## Make your own

![The settings window in both designs, red yarn and golden cat parts](docs/settings.png)

- Change the colours, pattern, eyes, ears, tail and accessories, or press **Surprise me**.
- Use any emoji or your own picture as the character.
- Give anyone a cape, a hero suit or a power.
- Swap the dot that the cat chases for your own picture with **Use my own pointer…** in the **Cursor** tab.

The app speaks English, 简体中文, Français, 日本語 and Español. Click the speech bubble at the top of the window to change the language or [add your own](Languages/README.md).

## Desktops

| Desktop | Works | Good to know |
|---|---|---|
| KDE Plasma 6 | Yes | Wayland and X11 |
| GNOME 45 to 52 | Yes | Log out and back in once after installing |
| Hyprland | Yes | |
| Cinnamon, Xfce, MATE, Budgie, i3 and other X11 desktops | Yes | |
| niri 26.12 or newer | Yes | The regular arrow stays visible next to the cat |
| Sway 1.12 or newer | Yes | |
| river, COSMIC and other Wayland desktops | Mostly | The cat can drift away from the pointer. Push the pointer into a corner of the screen to line them up again. |

### Gaming mice that also act as a keyboard

Some gaming mice, such as the Logitech G604, tell Linux that they are a keyboard too. Cat Cursor's rule leaves keyboards out, so the cat doesn't react to clicks and scrolling with them. For the G604 you can add this rule yourself:

```sh
echo 'SUBSYSTEM=="input", KERNEL=="event*", ENV{ID_INPUT_MOUSE}=="1", ENV{ID_INPUT_KEYBOARD}=="1", ENV{ID_VENDOR_ID}=="046d", ENV{ID_MODEL_ID}=="c539", TAG+="uaccess"' | sudo tee /etc/udev/rules.d/72-cat-cursor-g604.rules
sudo udevadm control --reload-rules
sudo udevadm trigger --action=change --subsystem-match=input
```

Then restart Cat Cursor.

**Know what this allows:** every program you run can then read this mouse, including keys sent by its extra buttons. The rule is for the receiver, so it can also cover other Logitech devices that use the same one. Cat Cursor itself only looks at mouse buttons, movement and scrolling. To undo it, delete the file and plug the receiver in again.

## Privacy

Cat Cursor never goes online and never sees what you type. Besides the app, it installs:

- A rule that lets you (the person logged in) read your **mouse and touchpad**, so the cat can react to clicks and scrolling on Wayland. Keyboards are left out.
- On GNOME, the extension `cat-cursor@lyvielle.github.io`, which tells the cat where the pointer is.

## Uninstall

If you used the one command or `./install.sh`:

```sh
curl -fsSL https://raw.githubusercontent.com/lyvielle/cat-cursor-linux/main/install.sh | bash -s -- --uninstall
```

If you installed a package:

| System | Command |
|---|---|
| Ubuntu, Debian | `sudo apt remove cat-cursor` |
| Fedora | `sudo dnf remove cat-cursor` |
| Fedora Atomic, Bazzite | `rpm-ostree uninstall cat-cursor`, then restart |
| openSUSE | `sudo zypper remove cat-cursor` |
| Arch and based on it | `sudo pacman -R cat-cursor` |

Your settings and styles stay in `~/.config/cat-cursor`. Delete that folder to remove them too.

## Build it yourself

`linux/cat-cursor` runs the app straight from this folder. It needs Python 3.10 or newer, PySide6, python-evdev and gcc.

The renderers, tests, packages and what each file does are in [docs/DEVELOPMENT.md](docs/DEVELOPMENT.md).

---

cat-cursor-linux is based on [brocketdesign/cat-cursor](https://github.com/brocketdesign/cat-cursor), and started as a fork of it.
