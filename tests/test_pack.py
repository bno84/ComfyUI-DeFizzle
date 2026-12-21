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
            list(pack.DeFizzleMonitor.INPUT_TYPES()["required"]),
            list(pack.DeFizzle.RETURN_NAMES),
        )
        a, b, d = pack.DeFizzle().process(self.audio, 0, 0, 42, "cpu")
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

    def test_long_stereo(self):
        x = torch.randn(1, 2, 1920).repeat(1, 1, 301) * 0.03
        a, b, d = pack.DeFizzle().process(
            dict(self.audio, waveform=x), 1.5, 4, 42, "cpu"
        )
        self.assertEqual(b["waveform"].shape, x.shape)
        self.assertTrue(torch.isfinite(b["waveform"]).all())
        t = torch.tensor(d["traces"])
        self.assertEqual(tuple(t.shape), (1, 8, 301))
        self.assertTrue(torch.isfinite(t).all())
        self.assertLess(t[0, 3].mean(), t[0, 0].mean())

    def test_seed(self):
        fn = pack.DeFizzle().process
        y = [fn(self.audio, 0, 4, i, "cpu")[1]["waveform"] for i in [3, 3, 4]]
        self.assertTrue(torch.equal(y[0], y[1]))
        self.assertFalse(torch.equal(y[0], y[2]))

    def test_wrong_rate(self):
        with self.assertRaises(ValueError):
            pack.DeFizzle().process(
                dict(self.audio, sample_rate=44100), 1, 1, 42, "cpu"
            )
