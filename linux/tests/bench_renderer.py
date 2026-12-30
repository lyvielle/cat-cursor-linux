"""Measure the live overlay with repeatable synthetic input, without hiding the pointer."""
import math
import os
import random
import statistics
import tempfile
import time
from pathlib import Path
from unittest.mock import patch

from PySide6.QtWidgets import QApplication

from catcursor import overlay
from catcursor.follower import MouseSample
from catcursor.maths import V2
from catcursor.model import Model
from catcursor.platform_linux import needs_xwayland


class SyntheticTracker:
    can_hide_cursor = uses_software_dot = False

    def __init__(self, **kwargs):
        self.mouse = MouseSample(p=V2(500, 430))

    def start(self, height):
        pass

    def stop(self):
        pass

    def sample(self, *bounds):
        return self.mouse

    def poll_typing_pulse(self, idle):
        return False


def gfx_ns():
    # A DRM client may have several file descriptors. Count its engine time once.
    clients = {}
    for info in Path("/proc/self/fdinfo").glob("*"):
        try:
            fields = dict(line.split(":", 1) for line in info.read_text().splitlines() if ":" in line)
        except OSError:
            continue
        if "drm-engine-gfx" in fields and "drm-client-id" in fields:
            clients[fields["drm-client-id"]] = int(fields["drm-engine-gfx"].split()[0])
    return sum(clients.values()) if clients else None


def run(app, scene, fps, seconds=6):
    random.seed(41)
    model = Model()
    model.set.size = 100
    model.set.sounds = model.set.hide_pointer = False
    model.select("voltpaw" if scene == "effects" else "midnight")
    with patch.object(overlay, "PointerTracker", SyntheticTracker):
        window = overlay.OverlayWindow(model)
    window.start()
    window._timer.stop()
    app.processEvents()
    app.sync()

    def draw(i):
        x = 500 if scene == "idle" else 500 + 220 * math.sin(5 * i / fps)
        click = scene == "effects" and i % 12 == 0
        window.tracker.mouse = MouseSample(p=V2(x, 430), left=click, left_clicks=int(click))
        window._last_t = time.monotonic() - 1 / fps
        window._tick()
        app.processEvents()

    try:
        for i in range(-60, 0):
            draw(i)
        times = []
        effects = 0
        gfx = gfx_ns()
        start = time.perf_counter()
        cpu = time.process_time()
        for i in range(fps * seconds):
            before = time.perf_counter()
            draw(i)
            now = time.perf_counter()
            times.append((now - before) * 1000)
            effects += int(any(s._spark_img is not None for s in window._surfaces.values()))
            time.sleep(max(0, start + (i + 1) / fps - now))
        elapsed = time.perf_counter() - start
        usage = (time.process_time() - cpu) * 100 / elapsed
        end = gfx_ns()
        gpu = "n/a" if gfx is None or end is None else f"{(end - gfx) / 1e7 / elapsed:.2f}%"
        if os.environ.get("CATCURSOR_RENDERER") == "gpu" and overlay.Renderer.shared()._gpu is None:
            raise RuntimeError("GPU requested but unavailable")
        if scene == "effects" and not effects:
            raise RuntimeError("no particles drawn")
        print(f"{scene}: CPU {usage:.2f}%  DRM gfx {gpu}  FPS {len(times)/elapsed:.2f}  "
              f"frame ms median {statistics.median(times):.3f}  "
              f"p95 {statistics.quantiles(times, n=100)[94]:.3f}  effects frames {effects}", flush=True)
    finally:
        window.stop()
        app.processEvents()


if __name__ == "__main__":
    if not os.environ.get("QT_QPA_PLATFORM") and needs_xwayland():
        os.environ["QT_QPA_PLATFORM"] = "xcb"
    app = QApplication([])
    print(app.platformName(), "DPR", [s.devicePixelRatio() for s in app.screens()])
    with tempfile.TemporaryDirectory() as profile:
        os.environ["CATCURSOR_DIR"] = profile
        for scene, fps in (("idle", 30), ("run", 60), ("effects", 60)):
            run(app, scene, fps)
