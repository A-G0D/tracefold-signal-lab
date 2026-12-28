"""Deterministic offline denoising experiments. The unit of splitting is a record."""

from functools import lru_cache
import json
import math
import platform

import numpy as np
from numpy.lib.stride_tricks import sliding_window_view
import scipy
from scipy import ndimage, signal

FS = 1024
N = FS * 2
SPLITS = {"train": 16, "validation": 6, "test": 8, "preview": 1}
SIGNALS = {"rotor": "Rotor vibration", "sweep": "Frequency sweep", "impact": "Impact response"}
NOISES = {"white": "White noise", "spikes": "Impulse noise", "hum": "Mains hum"}
METHODS = {
    "butter": "Butterworth",
    "savgol": "Savitzky–Golay",
    "median": "Median",
    "ridge": "Ridge denoiser",
}
# Each candidate is a physical setting, shared by preview, tuning and test.
GRID = {
    "butter": [20, 35, 50, 70, 100, 140, 200, 300],
    "savgol": [5, 9, 13, 17, 25, 35, 51, 71],
    "median": [3, 5, 7, 9, 13, 17, 25, 35],
    "ridge": [5, 9, 13, 17, 25, 33, 49, 65],
}
DEFAULT = dict(version=1, signal="rotor", noise="white", snr=3, seed=42,
               method="ridge", butter=70, savgol=17, median=7, ridge=33)
MAX_BYTES = 4096


def validate(cfg):
    if type(cfg) is not dict or cfg.keys() != DEFAULT.keys():
        raise ValueError("Expected a complete Tracefold preset with no extra fields.")
    for key, example in DEFAULT.items():
        if type(cfg[key]) is not type(example):
            raise ValueError(f"Wrong data type for {key}.")
    if cfg["version"] != 1:
        raise ValueError("Unsupported preset version.")
    if not 0 <= cfg["seed"] <= 999999 or not -10 <= cfg["snr"] <= 25:
        raise ValueError("Seed must be 0–999999 and SNR must be −10 to 25 dB.")
    for key, domain in dict(signal=SIGNALS, noise=NOISES, method=METHODS, **GRID).items():
        if cfg[key] not in domain:
            raise ValueError(f"Unsupported setting for {key}.")
    return cfg.copy()


def parse(raw):
    if len(raw) > MAX_BYTES:
        raise ValueError("Preset exceeds 4 KiB.")

    def unique(items):
        if len(items) != len(dict(items)):
            raise ValueError("Duplicate preset field.")
        return dict(items)

    try:
        data = json.loads(raw.decode("utf8"), object_pairs_hook=unique)
    except (UnicodeError, json.JSONDecodeError, RecursionError):
        raise ValueError("Expected a UTF-8 JSON preset.") from None
    return validate(data)


def metadata():
    return dict(default=DEFAULT, signals=SIGNALS, noises=NOISES, methods=METHODS,
                grid=GRID, samples=N, fs=FS, splits=SPLITS)


def record(cfg, split, index):
    if not 0 <= index < SPLITS[split]:
        raise IndexError("Record outside split")
    # Independent streams keep the reference fixed during noise comparisons.
    root = np.random.SeedSequence([cfg["seed"], list(SPLITS).index(split), index])
    source, noise = [np.random.Generator(np.random.PCG64(s)) for s in root.spawn(2)]
    t = np.arange(N) / FS
    phase = source.uniform(0, 2 * np.pi, 3)
    if cfg["signal"] == "rotor":
        theta = 2 * np.pi * source.uniform(11, 15) * t + 0.45 * np.sin(5 * t)
        clean = ((1 + .28 * np.sin(10 * t + phase[0])) * np.sin(theta + phase[1])
                 + .34 * np.cos(3 * theta + phase[2]) + .13 * np.sin(5 * theta))
    elif cfg["signal"] == "sweep":
        clean = signal.chirp(t, source.uniform(6, 15), 2, source.uniform(140, 185),
                             phi=np.degrees(phase[0]))
    else:
        clean = np.zeros(N)
        for start in np.arange(.10, 2, .35):
            age = np.maximum(0, t - start - source.uniform(-.06, .06))
            clean += np.exp(-age * 15) * np.sin(2 * np.pi * source.uniform(45, 95) * age)
    clean /= np.sqrt(np.mean(clean**2))
    error = noise.standard_normal(N)
    if cfg["noise"] == "spikes":
        error[noise.random(N) < .025] *= 15
    elif cfg["noise"] == "hum":
        error += 3 * np.sin(2 * np.pi * 60 * t + noise.uniform(0, 2 * np.pi))
    error *= 10 ** (-cfg["snr"] / 20) / np.sqrt(np.mean(error**2))
    return clean, clean + error


def features(y, width):
    windows = sliding_window_view(np.pad(y, width // 2, mode="reflect"), width)
    return np.concatenate([windows, np.clip(windows, -2, 2)], axis=1)


@lru_cache(maxsize=16)
def fit(family, noise, snr, seed, width):
    cfg = dict(signal=family, noise=noise, snr=snr, seed=seed)
    gram = np.zeros((2 * width, 2 * width))
    target = np.zeros(2 * width)
    for i in range(SPLITS["train"]):
        x, y = record(cfg, "train", i)
        z = features(y, width)
        gram += z.T @ z
        target += np.einsum("ij,i->j", z, x)
    penalty = .001 * N * SPLITS["train"]
    return np.linalg.solve(gram + penalty * np.eye(len(target)), target)


def restore(cfg, method, setting, y):
    if method == "raw":
        return y
    if method == "butter":
        sos = signal.butter(4, setting, fs=FS, output="sos")
        return signal.sosfiltfilt(sos, y)
    if method == "savgol":
        return signal.savgol_filter(y, setting, 2, mode="mirror")
    if method == "median":
        return ndimage.median_filter(y, size=setting, mode="mirror")
    if method == "ridge":
        weights = fit(cfg["signal"], cfg["noise"], cfg["snr"], cfg["seed"], setting)
        return np.einsum("ij,j->i", features(y, setting), weights)
    raise ValueError("Unknown method.")


def metrics(x, estimate):
    err = estimate - x
    reference = np.abs(np.fft.rfft(x))
    spectral = np.abs(np.fft.rfft(estimate)) - reference
    ratio = np.sum(err**2) / np.sum(x**2)
    return dict(snr=-10 * math.log10(max(1e-16, ratio)),
                rmse=float(np.sqrt(np.mean(err**2))),
                distortion=100 * math.sqrt(np.sum(spectral**2) / np.sum(reference**2)))


def tune(cfg):
    """Rank settings independently per method, using validation records only."""
    data = [record(cfg, "validation", i) for i in range(SPLITS["validation"])]
    result = cfg.copy()
    scores = {}
    for method, choices in GRID.items():
        scores[method] = [
            float(np.mean([metrics(x, restore(cfg, method, k, y))["snr"] for x, y in data]))
            for k in choices
        ]
        result[method] = choices[np.argmax(scores[method])]
    return dict(preset=result, validation=scores, grid=GRID)


def compare(cfg, x, y):
    return {m: metrics(x, restore(cfg, m, cfg.get(m), y)) for m in ("raw", *METHODS)}


def benchmark(cfg):
    rows = [compare(cfg, *record(cfg, "test", i)) for i in range(SPLITS["test"])]
    summary = {}
    for method in rows[0]:
        values = {key: [row[method][key] for row in rows] for key in rows[0][method]}
        summary[method] = {key: float(np.mean(v)) for key, v in values.items()}
        summary[method]["sd"] = float(np.std(values["snr"], ddof=1))
    return dict(preset=cfg, summary=summary, records=rows, protocol=metadata(),
                versions=dict(python=platform.python_version(), numpy=np.__version__,
                              scipy=scipy.__version__))


def spectrum(samples):
    # Frame centers 0, 16, …, 2048. Keep the same absolute scale for all traces.
    frames = sliding_window_view(np.pad(samples, 64), 128)[::16]
    window = signal.windows.hann(128, sym=False)
    mag = np.abs(np.fft.rfft(frames * window)) / window.sum()
    return np.maximum(-70, 20 * np.log10(np.maximum(mag, 1e-8))).round(2).tolist()


def preview(cfg):
    x, y = record(cfg, "preview", 0)
    m = cfg["method"]
    out = restore(cfg, m, cfg[m], y)
    traces = dict(clean=x, raw=y, output=out, residual=out - x)
    return dict(preset=cfg, scores=compare(cfg, x, y),
                traces={k: v.tolist() for k, v in traces.items()},
                spectra={k: spectrum(v) for k, v in traces.items()})
