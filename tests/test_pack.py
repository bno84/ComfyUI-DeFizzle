import importlib.util
import json
import sys
import tempfile
import types
import unittest
from pathlib import Path
from unittest.mock import patch

import numpy as np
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
            [key for group in pack.DeFizzleMonitor.INPUT_TYPES().values()
             for key, spec in group.items() if spec[0] != "BOOLEAN"],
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
                clips = monitor(*args, measure_clip=True)["ui"]["defizzle"]
                self.assertEqual(len(clips), 2)
                for clip in clips:
                    self.assertTrue(clip["original_only"])
                    self.assertEqual(len(clip["files"]), 1)
                    self.assertIsNone(clip["diff"])
                    summary = clip["summary"]
                    self.assertEqual(len(summary["share"]), 1)
                    self.assertEqual(summary["wobble"], [None])
                    self.assertEqual(summary["ripple"], [None])
                    self.assertIsNone(summary["attack"])
                    self.assertIsNone(summary["pre"])
                    self.assertIsNone(clip["trace"][3])
                    self.assertEqual(len(clip["trace"][0]), 6)
                    self.assertEqual(len(clip["trace"][10]), 6)
        self.assertTrue(torch.equal(before, audio["waveform"]))

    def test_clip_measurements(self):
        measure = pack.nodes.measure
        # Identical onsets, with a known +6 dB level change.
        x = torch.randn(2, 96000, generator=torch.Generator().manual_seed(7)) * 0.001
        for start in range(6000, 96000, 12000):
            x[:, start:start + 900] *= 100
        scores = measure(torch.stack([x, 2 * x]))
        json.dumps(scores, allow_nan=False)
        self.assertAlmostEqual(scores["attack"], 6.0206, places=3)
        self.assertGreater(scores["pre"], 0)
        curves = scores["curves"]
        for key in ("share", "repetition", "ripple", "wobble"):
            self.assertEqual(len(curves[key]), 2)
            for track in curves[key]:
                self.assertEqual(len(track), 50)
                self.assertTrue(any(v is not None for v in track))
        attacks = [i for i, v in enumerate(curves["attack"]) if v is not None]
        self.assertEqual(attacks, [i // 1920 for i in range(6000, 96000, 12000)])
        for i in attacks:
            self.assertAlmostEqual(curves["attack"][i], 6.0206, places=3)
            self.assertIsNotNone(curves["pre"][i])
        self.assertAlmostEqual(*scores["wobble"], places=3)
        self.assertAlmostEqual(*scores["ripple"], places=3)
        self.assertAlmostEqual(*scores["repetition"], places=3)
        silent = measure(torch.zeros(2, 1, 6720))
        self.assertEqual(silent["share"], [None, None])
        self.assertIsNone(silent["attack"])
        self.assertEqual(silent["repetition"], [None, None])
        self.assertEqual(measure(torch.zeros(1, 1, 1))["ripple"], [None])
        self.assertNotIn("attack", measure(x[None])["curves"])

    def test_analysis_across_block_boundary(self):
        x = torch.randn(1, 6 * 48000 + 4817, generator=torch.Generator().manual_seed(7))
        x[:, 96000:] += x[:, 96000-1920:-1920].clone() * .8
        data = pack.nodes.measure(x[None])
        curves = data["curves"]
        for name in ("share", "repetition", "wobble", "ripple"):
            self.assertEqual(len(curves[name][0]), 153)
        self.assertTrue(all(v is None for v in curves["wobble"][0]))
        for name in ("share", "repetition"):
            values = curves[name][0]
            self.assertGreater(np.mean(values[60:145]), np.mean(values[5:40]) + 10)
            self.assertIsNotNone(values[150])

    @unittest.skipUnless(torch.cuda.is_available(), "needs CUDA or ROCm")
    def test_measurement_gpu_matches_cpu(self):
        x = torch.randn(2, 96000, generator=torch.Generator().manual_seed(7))
        x[:, 1920:] += x[:, :-1920].clone() * .7
        pair = torch.stack([x, x.flip(0)])
        cpu = pack.nodes.measure(pair)
        gpu = pack.nodes.measure(pair, "cuda")
        for key in ("share", "repetition", "ripple", "wobble"):
            np.testing.assert_allclose(cpu[key], gpu[key], atol=.01)
            np.testing.assert_allclose(np.array(cpu["curves"][key], float),
                                       np.array(gpu["curves"][key], float), atol=.05)

    def test_skip_clip_measurements(self):
        with (
            tempfile.TemporaryDirectory() as tmp,
            patch.dict(sys.modules, folder_paths=types.SimpleNamespace(get_temp_directory=lambda: tmp)),
            patch("defizzle.nodes.measure") as measure,
        ):
            option = pack.DeFizzleMonitor.INPUT_TYPES()["optional"]["measure_clip"]
            self.assertFalse(option[1]["default"])
            result = pack.DeFizzleMonitor().monitor(self.audio)
            measure.assert_not_called()
            self.assertIsNone(result["ui"]["defizzle"][0]["summary"])

    def test_repeat_modes(self):
        node = pack.DeFizzle()
        gain_type, options = node.INPUT_TYPES()["required"]["periodic_gain_correction"]
        self.assertEqual((gain_type, options["default"]), ("FLOAT", 0.0))
        self.assertEqual(node.INPUT_TYPES()["optional"]["mode"][1]["default"], "noise_substitution")
        args = (self.audio, 0, 1, 0.5, "cpu", 42)
        legacy = node.process(*args)[1]["waveform"]
        explicit = node.process(*args, mode="noise_substitution")[1]["waveform"]
        self.assertTrue(torch.equal(legacy, explicit))
        with patch("defizzle.nodes.restore", wraps=pack.nodes.restore) as restore:
            _, dry, _ = node.process(self.audio, 0, 0, 0, "gpu", 42, True, mode="unrepeat")
            self.assertTrue(torch.equal(dry["waveform"], self.audio["waveform"]))
            restore.assert_not_called()
            node.process(*args, restore_attacks=True, mode="unrepeat")
            self.assertEqual(restore.call_count, 2)

    def test_unrepeat_stereo(self):
        rng = torch.Generator().manual_seed(7)
        x = torch.randn(2, 48013, generator=rng) * 0.03
        x[:, 1920:] += x[:, :-1920].clone() * 0.7
        audio = {"waveform": x[None], "sample_rate": 48000}
        process = pack.DeFizzle().process
        a, b, d = process(audio, 0, 1, 0, "cpu", 0, mode="unrepeat")
        other = process(audio, 0, 1, 1, "cpu", 81, mode="unrepeat")[1]
        y = b["waveform"][0]
        self.assertTrue(torch.equal(y, other["waveform"][0]))
        self.assertTrue(torch.isfinite(y).all())
        self.assertLess(pack.nodes.features(y.numpy())[0].mean(),
                        pack.nodes.features(x.numpy())[0].mean())
        self.assertGreater(max(d["traces"][0][6]), 0)
        self.assertEqual(max(d["traces"][0][7]), 0)
        with tempfile.TemporaryDirectory() as tmp, patch.dict(
            sys.modules, folder_paths=types.SimpleNamespace(get_temp_directory=lambda: tmp)
        ):
            clip = pack.DeFizzleMonitor().monitor(a, b, d, measure_clip=True)["ui"]["defizzle"][0]
            self.assertTrue(clip["unrepeat"])
            for key in ("share", "repetition"):
                before, after = clip["summary"][key]
                self.assertGreater(before, after)
                self.assertGreater(before, 20)
        from defizzle.unrepeat import unrepeat
        torch.testing.assert_close(unrepeat(x.flip(0)), y.flip(0), atol=2e-6, rtol=0)
        for n in (17, 6720, 9600, 48001):
            silence = torch.zeros(1, n)
            self.assertTrue(torch.equal(unrepeat(silence), silence))

    def test_unrepeat_image_and_second_pass(self):
        from defizzle import unrepeat as repair

        x = torch.randn(2, 7 * 48000 + 13, generator=torch.Generator().manual_seed(7)) * 0.03
        x[1] = 0.6 * x[0] + 0.5 * x[1]
        x[:, 1920:] += x[:, :-1920].clone() * 0.75
        with patch.object(repair, "calibrate", wraps=repair.calibrate) as calibrate:
            y = repair.unrepeat(x)
        self.assertEqual(calibrate.call_count, 2)
        residual = calibrate.call_args_list[1].args[0]
        self.assertFalse(torch.equal(x, residual))
        self.assertFalse(torch.equal(y, residual))

        def stereo(audio):
            z = torch.fft.rfft(audio)[:, 7 * 5200:7 * 16500]
            level = z.norm(dim=1)
            correlation = (z[0] * z[1].conj()).real.sum() / level.prod()
            return 20 * torch.log10(level), correlation

        before, corr = stereo(x)
        after, repaired_corr = stereo(y)
        torch.testing.assert_close(after, before, atol=0.1, rtol=0)
        torch.testing.assert_close(repaired_corr, corr, atol=0.002, rtol=0)

    def test_unrepeat_block_context(self):
        from defizzle import unrepeat as repair

        x = torch.randn(2, 7 * 48000 + 13, generator=torch.Generator().manual_seed(7)) * 0.03
        x[:, 1920:] += x[:, :-1920].clone() * 0.75
        # Freeze the global estimate to isolate the effect of the moving seam.
        with patch.object(repair, "calibrate", return_value=repair.calibrate(x, "cpu")):
            reference = repair.unrepeat(x)
            with patch.object(repair, "STEP", 4 * 48000):
                torch.testing.assert_close(repair.unrepeat(x), reference, atol=2e-6, rtol=0)

    def test_restore_option(self):
        node = pack.DeFizzle()
        option = node.INPUT_TYPES()["optional"]["restore_attacks"]
        self.assertEqual(option[0], "BOOLEAN")
        self.assertTrue(option[1]["default"])
        args = (self.audio, 0, 1, 0.5, "cpu", 42)
        legacy = node.process(*args)[1]["waveform"]
        off = node.process(*args, restore_attacks=False)[1]["waveform"]
        self.assertTrue(torch.equal(legacy, off))
        with patch("defizzle.nodes.restore", wraps=pack.nodes.restore) as restore:
            bypass = node.process(self.audio, 0, 0, 0.5, "gpu", 42, restore_attacks=True)
            self.assertTrue(torch.equal(bypass[1]["waveform"], self.audio["waveform"]))
            restore.assert_not_called()
            node.process(*args, restore_attacks=True)
            self.assertEqual(restore.call_count, len(legacy))

    def test_restore_boundaries(self):
        from defizzle import attack

        rng = torch.Generator().manual_seed(7)
        x = torch.randn(2, 96013, generator=rng) * 0.003
        for start in range(6000, 95000, 6000):
            x[:, start:start+3000] += (
                torch.randn(2, 3000, generator=rng) * torch.exp(-torch.arange(3000) / 600)
            )
        wet = x * 0.2
        y = attack.restore(x, wet)
        self.assertLess((y - x).square().sum(), (wet - x).square().sum() * 0.7)
        with patch.object(attack, "BLOCK", 24000):
            torch.testing.assert_close(attack.restore(x, wet), y, rtol=0, atol=2e-6)
        torch.testing.assert_close(attack.restore(x, x), x)
        for silence in (torch.zeros(1, 17), torch.zeros(2, 96000)):
            self.assertTrue(torch.equal(attack.restore(silence, silence), silence))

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
        from defizzle.gain import correct
        from defizzle.substitution import substitute

        x = torch.randn(1, 1920, generator=torch.Generator().manual_seed(7)).repeat(1, 20) * 0.03
        wet = correct(x, 1)
        self.assertFalse(torch.allclose(x, wet))
        torch.testing.assert_close(correct(x, 0.5), (x + wet) / 2, atol=1e-7, rtol=0)
        with self.assertRaises(ValueError):
            correct(x, 1.5)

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

    def correction_cases(self):
        # A repeating 40 ms pattern under noise: two overlapping stereo
        # blocks, and a single padded mono block.
        g = torch.Generator().manual_seed(9)
        loop = torch.randn(2, 1920, generator=g).repeat(1, 330) * 0.03
        stereo = loop + torch.randn(loop.shape, generator=g) * 0.01
        return [stereo, stereo[1:, :100000]]

    def test_correction_matches_reference(self):
        sys.path.insert(0, str(Path(__file__).parent))
        try:
            import reference_gain
        finally:
            sys.path.pop(0)
        from defizzle.gain import correct

        for x in self.correction_cases():
            ref = reference_gain.correct(x.numpy(), 1)
            self.assertGreater(abs(ref - x.numpy()).max(), 1e-3)
            np.testing.assert_allclose(correct(x, 1).numpy(), ref, rtol=0, atol=2e-6)

    @unittest.skipUnless(torch.cuda.is_available(), "needs CUDA or ROCm")
    def test_correction_gpu_matches_cpu(self):
        from defizzle.gain import correct

        for x in self.correction_cases():
            torch.testing.assert_close(
                correct(x.cuda(), 1).cpu(), correct(x, 1), rtol=0, atol=2e-6
            )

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
