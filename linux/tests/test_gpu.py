"""Integration tests requiring a real desktop OpenGL device and NumPy."""
import os
import random
import unittest
from concurrent.futures import ThreadPoolExecutor
from unittest.mock import patch

import numpy as np
from PySide6.QtGui import QImage
from PySide6.QtWidgets import QApplication

from catcursor.maths import V2
from catcursor.pose import Act, Animator
from catcursor.powers import Powers
from catcursor.renderer import Renderer
from catcursor.rig import build_rig
from catcursor.style import BUILTINS, Animal, Pattern, Power


def renderer(mode):
    with patch.dict(os.environ, CATCURSOR_RENDERER=mode):
        return Renderer()


def rig(style, act=Act.RUN, shadow=1, heading=-2.1):
    a = Animator()
    a.animal = style.animal
    a.play(act)
    a.seek(.32)
    return build_rig(a.pose, style, heading, a.eyes, .32 if act is Act.LOADING else -1,
                     a.time, shadow=shadow, wind=a.wind)


class HardwareTests(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls.app = QApplication.instance() or QApplication([])
        cls.cpu = renderer("cpu")
        cls.gpu = renderer("gpu")

    def compare(self, method, *args):
        ref = getattr(self.cpu, method)(*args)
        actual = getattr(self.gpu, method)(*args)
        self.assertIsNotNone(self.gpu._gpu, "GPU fell back to CPU")
        self.assertEqual(actual.format(), QImage.Format.Format_ARGB32_Premultiplied)
        self.assertEqual(ref.size(), actual.size())

        def pixels(image):
            return np.frombuffer(image.constBits(), dtype=np.uint8).astype(np.int16).reshape(-1, 4)

        cpu, gpu = pixels(ref), pixels(actual)
        delta = np.abs(cpu - gpu)
        visible = (cpu[:, 3] > 0) | (gpu[:, 3] > 0)
        edges = (cpu[:, 3] > 0) & (cpu[:, 3] < 255)
        self.assertTrue(edges.any())
        # Ignore transparent padding. Allow isolated floating-point differences
        # at SDF intersections, but not broad shifts in markings, shadows or alpha.
        self.assertLess(delta[visible].mean(), .5)
        self.assertLess(delta[edges, 3].mean(), .5)
        self.assertLess((delta[visible].max(axis=1) > 10).mean(), .005)

    def test_styles_and_crops(self):
        spotted = BUILTINS[0].copy()
        spotted.pattern = Pattern.SPOTS
        for style in [s for s in BUILTINS if s.animal is not Animal.PICTURE] + [spotted]:
            for scale in (.6, 1, 1.5):
                with self.subTest(style=style.name, scale=scale):
                    self.compare("render_character", rig(style), round(240 * scale), round(220 * scale), scale)
        duck = next(s for s in BUILTINS if s.animal is Animal.DUCK)  # its bill opens, its cap shows the spinner
        for style in (BUILTINS[1], duck):
            for act in (Act.LOADING, Act.FALL, Act.MEOW):
                self.compare("render_character", rig(style, act, 0), 137, 131, 1.2, 60.5, 50.25)
        for pattern in Pattern:  # the duck's markings are painted in 3D, unlike everybody else's
            coat = duck.copy()
            coat.pattern, coat.fur2 = pattern, "7A5A3A"
            for heading in (-2.3, .3, 1.5):
                with self.subTest(pattern=pattern.name, heading=heading):
                    self.compare("render_character", rig(coat, Act.IDLE, 1, heading), 240, 220, 1)

    def test_powers(self):
        random.seed(31)
        heroes = [s for s in BUILTINS if s.power is not Power.NONE]
        self.assertEqual(len(heroes), 6)
        for style in heroes:
            powers = Powers()
            for i in range(25):
                feet = V2(60 + i * 12, 100)
                powers.step(1 / 60, style.power, style, feet, .9, Act.RUN,
                            Act.LEFT_PAW if i == 10 else None, V2(feet.x + 25, feet.y))
            sparks = powers.sparks(style, .9)
            for w, h in ((240, 132), (401, 221)):
                with self.subTest(power=style.power, size=(w, h)):
                    self.compare("render_sparks", sparks, 10, 5, 400, 220, w, h)
        # Cross the uniform buffer boundary with a visible final instance.
        spark = [50, 50, 50, 50, .5, .25, 1, 1, 10, 10, 3, 0]
        self.compare("render_sparks", [0] * (256 * 12) + spark, 0, 0, 100, 100, 100, 100)
        cleared = self.gpu.render_sparks(spark, 200, 200, 100, 100, 100, 100)
        self.assertFalse(any(cleared.constBits()))
        self.assertIsNotNone(self.gpu._gpu)

    def test_worker_and_context_loss(self):
        args = rig(BUILTINS[0]), 240, 220, 1
        ref = self.cpu.render_character(*args)
        auto = renderer("auto")
        auto.render_character(*args)
        self.assertIsNotNone(auto._gpu)
        with ThreadPoolExecutor(1) as pool:
            self.assertEqual(pool.submit(auto.render_character, *args).result(), ref)
        auto._gpu.surface.destroy()
        self.assertEqual(auto.render_character(*args), ref)
        self.assertIsNone(auto._gpu)
        self.assertEqual(auto.render_character(*args), ref)

    def test_init_failure_and_forced_cpu(self):
        args = rig(BUILTINS[0]), 240, 220, 1
        with patch("catcursor.gpu.GpuRenderer", side_effect=RuntimeError("test failure")) as init:
            ref = renderer("cpu").render_character(*args)
            init.assert_not_called()
            gpu = renderer("gpu")
            for _ in range(2):
                self.assertEqual(gpu.render_character(*args), ref)
            init.assert_called_once()


if __name__ == "__main__":
    unittest.main()
