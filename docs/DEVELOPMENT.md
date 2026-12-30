# Development

`linux/cat-cursor` runs the app straight from this folder. It needs Python 3.10 or newer, PySide6, python-evdev and gcc (it builds its drawing library the first time).

## Choosing a renderer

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
| `linux/catcursor/pose.py`, `duck.py` | The moves, with the duck's own |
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
