# Cat Cursor for Linux (Hyprland, GNOME, KDE)

A little cat that runs after your mouse pointer. Or a fox. Or a bunny.

![Characters running and talking](docs/demo.gif)

It works on most distributions, on KDE Plasma, GNOME, Hyprland and other Wayland desktops, and on X11.

[Cat cursor](https://www.catcursor.space) by Bitan Paul costs $5 and runs on Windows, Mac and Linux with X11, KDE or GNOME. This project is based on [brocketdesign's Cat Cursor](https://github.com/brocketdesign/cat-cursor), which is inspired by Bitan Paul's Cat cursor. This Linux port primarily exists for desktops not otherwise supported, like Hyprland. If your desktop is supported, I encourage you to buy [Bitan Paul's Cat cursor](https://www.catcursor.space) and support the original concept's maker.

## Install

### The easy way: one command

Open a terminal, paste this and press Enter:

```sh
curl -fsSL https://raw.githubusercontent.com/lyvielle/cat-cursor-linux/main/install.sh | bash
```

It asks for your password, installs what Cat Cursor needs from your distribution, then the app itself. It works on Ubuntu, Linux Mint, Pop!_OS, Debian, Fedora, openSUSE, Arch, CachyOS, Manjaro, EndeavourOS and other distributions based on them.

If you'd rather see what you run, download it first:

```sh
git clone https://github.com/lyvielle/cat-cursor-linux.git
cd cat-cursor-linux
./install.sh
```

### Or install a package

Download the file for your system from the [latest release](https://github.com/lyvielle/cat-cursor-linux/releases/latest), open a terminal in your Downloads folder and run the command next to it.

| System | File | Command |
|---|---|---|
| Ubuntu 26.04 or newer, Debian 13 | [cat-cursor-debian-ubuntu-amd64.deb](https://github.com/lyvielle/cat-cursor-linux/releases/latest/download/cat-cursor-debian-ubuntu-amd64.deb) | `sudo apt install ./cat-cursor-debian-ubuntu-amd64.deb` |
| Fedora 43 or newer | [cat-cursor-fedora-x86_64.rpm](https://github.com/lyvielle/cat-cursor-linux/releases/latest/download/cat-cursor-fedora-x86_64.rpm) | `sudo dnf install ./cat-cursor-fedora-x86_64.rpm` |
| Fedora Atomic, Bazzite | the Fedora file above | `rpm-ostree install ./cat-cursor-fedora-x86_64.rpm`, then restart |
| openSUSE Tumbleweed | [cat-cursor-opensuse-x86_64.rpm](https://github.com/lyvielle/cat-cursor-linux/releases/latest/download/cat-cursor-opensuse-x86_64.rpm) | `sudo zypper install --allow-unsigned-rpm ./cat-cursor-opensuse-x86_64.rpm` |
| Arch, CachyOS, Manjaro, EndeavourOS | [cat-cursor-arch-x86_64.pkg.tar.zst](https://github.com/lyvielle/cat-cursor-linux/releases/latest/download/cat-cursor-arch-x86_64.pkg.tar.zst) | `sudo pacman -U ./cat-cursor-arch-x86_64.pkg.tar.zst` |

On Ubuntu 24.04, Linux Mint 22, Debian 12 and older releases, use the one command above: their own packages are too old, so the installer gets the missing part (PySide6) from the Python Package Index.

On Arch you can also build it yourself: download [`packaging/arch/PKGBUILD`](packaging/arch/PKGBUILD) and run `makepkg -si` next to it.

### After installing

Open **Cat Cursor** from your app menu. The cat appears right away, and its settings window opens.

On **GNOME**, log out and back in once. GNOME doesn't tell apps where the pointer is, so Cat Cursor comes with a tiny GNOME Shell extension that does. GNOME only finds new extensions when you log in.

## Turning it on and off

- Use the cat's icon next to the clock, or the switch at the top right of its settings window.
- On KDE Plasma, Control-Alt-Shift-C turns it on or off.
- On any other desktop, make a keyboard shortcut for the command `cat-cursor --toggle` in your desktop's keyboard settings. On Hyprland, add `bind = CTRL ALT SHIFT, C, exec, cat-cursor --toggle` to your config.
- To start it when you log in, turn on **Open when I log in** in the **Cursor** tab.

Quitting brings your normal arrow back. If the arrow ever stays hidden (say, after a crash), run `cat-cursor --restore-cursor`.

## Which desktops work

| Desktop | Works | Good to know |
|---|---|---|
| KDE Plasma 6 | Yes | Wayland and X11 |
| GNOME 45 to 52 | Yes | Log out and back in once after installing, see above |
| Hyprland | Yes | |
| Cinnamon, Xfce, MATE, Budgie, i3 and other X11 desktops | Yes | |
| Sway, niri, river, COSMIC and other Wayland desktops | Mostly | They don't tell apps where the pointer is, so the cat follows your mouse's own movement and can drift a little. Push the pointer into a corner of the screen to line them up again. |

## Uninstall

If you used the one command or `./install.sh`:

```sh
curl -fsSL https://raw.githubusercontent.com/lyvielle/cat-cursor-linux/main/install.sh | bash -s -- --uninstall
```

If you installed a package, remove it like any other: `sudo apt remove cat-cursor`, `sudo dnf remove cat-cursor`, `sudo zypper remove cat-cursor` or `sudo pacman -R cat-cursor`.

Your settings and styles stay in `~/.config/cat-cursor`. Delete that folder to remove them too.

## What it asks for

Cat Cursor never goes online. It installs two small things besides the app:

- A rule that lets you (the person logged in) read your **mouse and touchpad**, so the cat can react to clicks and scrolling on Wayland. Keyboards are left out: it never sees what you type.
- On GNOME, the extension `cat-cursor@lyvielle.github.io`. It answers one question: where is the pointer?

## What it does

![Every reaction](docs/reactions.png)

Clicks, scrolling, purring and dizzy falls have soft sound effects, and each animal has its own voice. Turn them on or off in the icon menu, or set the volume in the **Cursor** tab.

It also has a ball of yarn you can throw around the screen (in the same menu).

## Toys

![Batting yarn, stalking a wind-up mouse, swatting a feather, hugging a plush fish](docs/toys.png)

Leave the mouse alone for a few seconds and your cat starts to play. Pick its toy in the **Cursor** tab: a ball of yarn, a wind-up mouse, a feather, a plush fish, a surprise, or nothing.

## 12 characters

![The built-in characters](docs/characters.png)

## 6 superheroes

![Voltpaw, Emberfox, Frostbun, Bouldor, Duskclaw and Novahound](docs/heroes.png)

Move fast or click to see their powers: lightning, fire, ice, earthquakes, shadow smoke and stars. They're at the end of the **Styles** row. You can also give a cape, a hero suit or a power to your own characters.

## Your language

![The language picker, where every language has its own meow](docs/languages.png)

English, 简体中文, Français, 日本語 and Español. The app follows your computer's language, and the speech bubble at the top of its window changes it.

Yours isn't there? Click the speech bubble, then **Create a language…**. You get a small text file to translate, and **Add a language…** puts it in the app right away. To share it with everyone, see [how to translate](Languages/README.md).

## Make your own

Change the colours, pattern, eyes, ears, tail and accessories, use any emoji or your own picture, or press **Surprise me**. The app's icons change to match. In the **Cursor** tab, **Use my own pointer…** swaps the dot that the cat chases for a picture of your choice.

The settings come in two designs, red yarn and golden cat parts. Switch between them at the top of the window.

![The settings in both designs](docs/make-your-own.png)

## Build it yourself

`linux/cat-cursor` runs the app straight from this folder. It needs Python 3.10 or newer, PySide6, python-evdev and gcc (it builds its drawing library the first time).

### Choosing a renderer

Cat Cursor draws with the graphics card when it can. To use the processor instead, turn off **Draw with the graphics card** in the Cursor tab and restart Cat Cursor. The variable below overrides that switch.

Quit any running copy before starting a new one. The choice applies to the whole process, including Studio and thumbnail rendering.

```sh
linux/cat-cursor                         # auto (default)
CATCURSOR_RENDERER=gpu linux/cat-cursor  # request hardware OpenGL
CATCURSOR_RENDERER=cpu linux/cat-cursor  # use the original C/OpenMP renderer
```

Both `auto` and `gpu` try desktop OpenGL 3.3 or newer through PySide6.QtOpenGL. The first draw reports the renderer, Qt platform and device or the reason for using the CPU on stderr. Missing GL support, known software drivers such as llvmpipe, shader errors and lost contexts fall back to the CPU for the rest of the process. Restart to retry. Qt's offscreen and minimal platforms and calls from worker threads use the CPU.

The GL shaders draw the character, shadows and superhero particles into reusable buffers. Each result is read back into a premultiplied QImage for the existing transparent overlay and Studio. This keeps the same click-through windows, dirty rectangles, toys, emoji and custom pictures. GNOME Wayland still uses the XWayland overlay.

| File | What's in it |
|---|---|
| `linux/catcursor/pose.py` | The moves |
| `linux/catcursor/rig.py` | The bones |
| `linux/catcursor/renderer.py`, `gpu.py`, `shaders/`, `_shader.c` | Renderer selection, OpenGL shaders and the CPU fallback |
| `linux/catcursor/follower.py` | Reactions to the mouse |
| `linux/catcursor/style.py` | The built-in characters |
| `linux/catcursor/powers.py` | The superheroes' powers |
| `linux/catcursor/toys.py` | The toys, and how they are played with |
| `linux/catcursor/play.py`, `studio.py` | The settings window in its two designs |
| `linux/catcursor/lang.py` | Languages, with one file each in `Languages/` |
| `linux/catcursor/overlay.py` | The see-through window the cat lives in |
| `linux/catcursor/platform_linux.py` | Where the pointer is, on each desktop |
| `gnome/` | The GNOME Shell extension |
| `install.sh`, `packaging/` | The installer and the packages |

`CATCURSOR_DIR=$(mktemp -d) QT_QPA_PLATFORM=offscreen linux/cat-cursor --logictest` runs the checks without touching your settings or your pointer.

On a graphical desktop, run the hardware tests with NumPy installed. They fail if the renderer silently falls back. The benchmark shows a temporary overlay with simulated mouse movement and clicks, leaving your pointer and settings alone.

```sh
PYTHONPATH=linux python3 linux/tests/test_gpu.py
PYTHONPATH=linux CATCURSOR_RENDERER=cpu python3 linux/tests/bench_renderer.py
PYTHONPATH=linux CATCURSOR_RENDERER=gpu python3 linux/tests/bench_renderer.py
```

Compare runs on the same screens and scale. Each scene warms up for 60 frames, then runs for six seconds at 100% character size. Idle targets 30 FPS, movement and lightning target 60. CPU time includes all process threads (100% per core). DRM graphics engine time is reported when available. Timings cover an overlay update and Qt event processing, including synchronous readback, excluding pacing sleeps. FPS counts application frames, not monitor presentation.

To make the packages: `packaging/debian/build-deb.sh` on Debian or Ubuntu, `packaging/fedora/build-rpm.sh` on Fedora or openSUSE, and `makepkg` with `packaging/arch/PKGBUILD` on Arch. They land in `dist/`.

---

cat-cursor-linux is based on [brocketdesign/cat-cursor](https://github.com/brocketdesign/cat-cursor), and started as a fork of it.
