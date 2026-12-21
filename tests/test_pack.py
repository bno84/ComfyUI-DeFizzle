import importlib.util
import sys
import tempfile
import types
import unittest
from pathlib import Path
from unittest.mock import patch

import torch
from scipy.io import wavfile

spec = importlib.util.spec_from_file_location(
    "defizzle", Path(__file__).resolve().parents[1] / "__init__.py"
)
pack = importlib.util.module_from_spec(spec)
sys.modules[spec.name] = pack
spec.loader.exec_module(pack)


class PackTest(unittest.TestCase):
    def setUp(self):
        self.audio = {"waveform": torch.randn(2, 1, 10011) * 0.02, "sample_rate": 48000}

    def test_connections_and_bypass(self):
        self.assertEqual(
            [key for group in pack.DeFizzleMonitor.INPUT_TYPES().values() for key in group],
            list(pack.DeFizzle.RETURN_NAMES),
        )
        a, b, d = pack.DeFizzle().process(self.audio, 0, 0, 0.5, "cpu", 42)
        self.assertIs(a, self.audio)
        self.assertTrue(torch.equal(a["waveform"], b["waveform"]))
        with (
            tempfile.TemporaryDirectory() as tmp,
            patch.dict(
                sys.modules,
                folder_paths=types.SimpleNamespace(get_temp_directory=lambda: tmp),
            ),
        ):
            clips = pack.DeFizzleMonitor().monitor(a, b, d)["ui"]["defizzle"]
            self.assertEqual(len(clips), 2)
            for clip in clips:
                for f in clip["files"]:
                    rate, x = wavfile.read(Path(tmp) / f)
                    self.assertEqual((rate, len(x)), (48000, 10011))

    def test_monitor_original_only(self):
        monitor = pack.DeFizzleMonitor().monitor
        audio = dict(self.audio, waveform=self.audio["waveform"] * 100)
        before = audio["waveform"].clone()
        with (
            tempfile.TemporaryDirectory() as tmp,
            patch.dict(
                sys.modules,
                folder_paths=types.SimpleNamespace(get_temp_directory=lambda: tmp),
            ),
        ):
            for args in [(audio,), (audio, audio)]:
                clips = monitor(*args)["ui"]["defizzle"]
                self.assertEqual(len(clips), 2)
                for clip in clips:
                    self.assertTrue(clip["original_only"])
                    self.assertEqual(len(clip["files"]), 1)
                    self.assertIsNone(clip["diff"])
                    self.assertIsNone(clip["trace"][3])
                    self.assertEqual(len(clip["trace"][0]), 6)
                    self.assertEqual(len(clip["trace"][10]), 6)
        self.assertTrue(torch.equal(before, audio["waveform"]))

    def test_long_stereo(self):
        x = torch.randn(1, 2, 1920).repeat(1, 1, 301) * 0.03
        a, b, d = pack.DeFizzle().process(
            dict(self.audio, waveform=x), 1, 1, 0.5, "cpu", 42
        )
        self.assertEqual(b["waveform"].shape, x.shape)
        self.assertTrue(torch.isfinite(b["waveform"]).all())
        t = torch.tensor(d["traces"])
        self.assertEqual(tuple(t.shape), (1, 11, 301))
        self.assertTrue(torch.isfinite(t).all())
        self.assertLess(t[0, 3].mean(), t[0, 0].mean())

    def test_spectral_flutter(self):
        import numpy as np
        from defizzle.spectral import spectral_flutter

        # A decaying chord with opposing 9 Hz modulation in two treble bands.
        t = np.arange(96000) / 48000
        env = np.where(t < 0.6, 0.001, np.exp(-8 * (t - 0.6)))
        low, high = (np.sin(2 * np.pi * f * t) for f in (5000, 12000))
        x = (env * (low + high))[None, :]
        y = x + env * (low - high) * 0.6 * np.sin(2 * np.pi * 9 * t)
        a, b, count = spectral_flutter(x, y)
        self.assertTrue(np.any(count))
        self.assertGreater(b[count > 0].mean(), a[count > 0].mean() + 1)
        self.assertTrue(np.array_equal(count, spectral_flutter(x, x)[2]))
        self.assertFalse(spectral_flutter(x * 0, y).any())
        self.assertFalse(spectral_flutter(x[:, :500], y[:, :500]).any())

    def test_mix_and_noise_controls(self):
        import numpy as np
        from defizzle.gain import correct
        from defizzle.substitution import substitute

        x = torch.randn(1, 1920, generator=torch.Generator().manual_seed(7)).repeat(1, 20) * 0.03
        dry = x.numpy()
        wet = correct(dry, 1)
        self.assertFalse(np.allclose(dry, wet))
        np.testing.assert_allclose(correct(dry, 0.5), (dry + wet) / 2, atol=1e-7)
        with self.assertRaises(ValueError):
            correct(dry, 1.5)

        # Weak repeats let sensitivity vary without saturating the detector.
        x = x + torch.randn(x.shape, generator=torch.Generator().manual_seed(8)) * 0.09
        def mix(amount, sensitivity):
            return substitute(x, amount, sensitivity, 42, "cpu")[1][1]

        full = mix(1, 0.5)
        torch.testing.assert_close(mix(0.5, 0.5), full / 2)
        self.assertGreater(full.mean(), mix(1, 0).mean())
        self.assertGreater(mix(1, 1).mean(), full.mean())
        with self.assertRaises(ValueError):
            mix(4, 0.5)
        with self.assertRaises(ValueError):
            mix(1, 1.5)

    def test_seed(self):
        fn = pack.DeFizzle().process
        y = [fn(self.audio, 0, 1, 0.5, "cpu", i)[1]["waveform"] for i in [3, 3, 4]]
        self.assertTrue(torch.equal(y[0], y[1]))
        self.assertFalse(torch.equal(y[0], y[2]))

    def test_wrong_rate(self):
        with self.assertRaises(ValueError):
            pack.DeFizzle().process(
                dict(self.audio, sample_rate=44100), 1, 1, 0.5, "cpu", 42
            )
