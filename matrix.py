"""Reproduce all nine fixture comparisons, emitting CSV on stdout."""

import csv
import sys

from tracefold.__main__ import engine


def main():
    writer = csv.writer(sys.stdout)
    writer.writerow(["signal", "noise", "method", "setting", "input_dB", "mean_dB",
                     "sample_sd_dB", "rmse", "spectral_error_pct"])
    for family in engine.SIGNALS:
        for noise in engine.NOISES:
            cfg = dict(engine.DEFAULT, signal=family, noise=noise)
            tuned = engine.tune(cfg)["preset"]
            report = engine.benchmark(tuned)
            for method in engine.METHODS:
                row = report["summary"][method]
                writer.writerow([family, noise, method, tuned[method], cfg["snr"],
                                 *[round(row[k], 4) for k in ("snr", "sd", "rmse", "distortion")]])


if __name__ == "__main__":
    main()
