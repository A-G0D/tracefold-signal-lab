import json
import unittest
from unittest.mock import patch

import numpy as np

from tracefold import engine as e


class EngineTest(unittest.TestCase):
    def test_noise_calibration_and_reference_independence(self):
        for family in e.SIGNALS:
            clean, _ = e.record(dict(e.DEFAULT, signal=family), "preview", 0)
            for noise in e.NOISES:
                for snr in (-10, 3, 25):
                    cfg = dict(e.DEFAULT, signal=family, noise=noise, snr=snr)
                    x, y = e.record(cfg, "preview", 0)
                    np.testing.assert_array_equal(x, clean)
                    self.assertAlmostEqual(np.mean(x**2), 1)
                    self.assertAlmostEqual(e.metrics(x, y)["snr"], snr)
                    np.testing.assert_array_equal(e.record(cfg, "preview", 0)[1], y)

    def test_partition_uniqueness(self):
        pairs = [e.record(e.DEFAULT, split, i) for split, n in e.SPLITS.items() for i in range(n)]
        self.assertEqual(len({x.tobytes() for x, _ in pairs}), len(pairs))
        self.assertEqual(len({y.tobytes() for _, y in pairs}), len(pairs))

    def test_metrics_have_known_solutions(self):
        unit = np.ones(128)
        self.assertEqual(e.metrics(unit, unit), dict(snr=160, rmse=0, distortion=0))
        self.assertEqual(e.metrics(unit, 2 * unit), dict(snr=0, rmse=1, distortion=100))
        self.assertEqual(e.metrics(unit, -unit)["distortion"], 0)

    def test_spectrogram_localizes_tone(self):
        sine = np.sin(2*np.pi*80*np.arange(e.N)/e.FS)
        matrix = np.array(e.spectrum(sine))
        self.assertEqual(matrix.shape, (129, 65))
        self.assertEqual(np.argmax(matrix[64]), 10)
        self.assertAlmostEqual(matrix[64, 10], -6.02, places=2)

    def test_held_out_data_never_used_by_search(self):
        e.fit.cache_clear()
        with patch.object(e, "record", wraps=e.record) as records:
            sweep = e.tune(e.DEFAULT)
        splits = [call.args[1] for call in records.call_args_list]
        self.assertEqual(set(splits), {"train", "validation"})
        self.assertEqual(splits.count("validation"), e.SPLITS["validation"])
        for method, choices in e.GRID.items():
            scores = sweep["validation"][method]
            self.assertEqual(sweep["preset"][method], choices[np.argmax(scores)])

    def test_fit_uses_only_training_pairs_and_learns(self):
        e.fit.cache_clear()
        x, y = e.record(e.DEFAULT, "test", 0)
        with patch.object(e, "record", wraps=e.record) as records:
            estimate = e.restore(e.DEFAULT, "ridge", e.DEFAULT["ridge"], y)
        self.assertEqual([c.args[1] for c in records.call_args_list], ["train"]*16)
        self.assertGreater(e.metrics(x, estimate)["snr"], e.metrics(x, y)["snr"])

    def test_residual_direction_and_metrics(self):
        for m in e.METHODS:
            preview = e.preview(dict(e.DEFAULT, method=m))
            t = preview["traces"]
            np.testing.assert_allclose(t["residual"], np.subtract(t["output"], t["clean"]))
            self.assertAlmostEqual(preview["scores"][m]["rmse"],
                                   np.sqrt(np.mean(np.square(t["residual"]))))

    def test_test_report_reproducible_and_aggregated_by_record(self):
        report = e.benchmark(e.DEFAULT)
        e.fit.cache_clear()
        self.assertEqual(e.benchmark(e.DEFAULT), report)
        self.assertEqual(len(report["records"]), 8)
        for method, stats in report["summary"].items():
            snrs = [r[method]["snr"] for r in report["records"]]
            self.assertAlmostEqual(stats["snr"], np.mean(snrs))
            self.assertAlmostEqual(stats["sd"], np.std(snrs, ddof=1))

    def test_preset_boundary(self):
        valid = json.dumps(e.DEFAULT).encode()
        self.assertEqual(e.parse(valid), e.DEFAULT)
        bad = [b'[]', b'{"a":1,"a":2}', b"\xff", b"[" * 3500, valid + b' '*4096]
        for change in [dict(extra=1), dict(seed=True), dict(version=0), dict(seed=-1),
                       dict(ridge=4), dict(method="unknown"), dict(snr=26), dict(snr=1.5)]:
            bad.append(json.dumps(dict(e.DEFAULT, **change)).encode())
        for raw in bad:
            with self.assertRaises(ValueError):
                e.parse(raw)
