# Tracefold

A local signal restoration workbench. Inspect a known waveform under noise, compare three classical filters with a supervised ridge denoiser, and replay the same experiment from a small JSON preset. No account, remote service, pretrained model or external dataset is required.

## Launch

Use Python 3.12 with pip. Run the following from the directory containing this file on Linux or macOS.

```sh
python3 -m venv .venv
. .venv/bin/activate
python -m pip install -r requirements.txt
python -m tracefold serve
```

Open [the workbench](http://127.0.0.1:8765) in a modern browser. Stop with Ctrl+C. If the port is busy, run `python -m tracefold serve --port 0` and open the printed address. For Windows, activate the environment with `.venv\Scripts\Activate.ps1` in PowerShell. Runtime dependencies are pinned. After installation the app runs offline on CPU.

The built-in HTTP server is for a single local operator. It binds to IPv4 loopback, checks Host and Origin, and serves a fixed asset list. Keep it off public networks. It has no user authentication, TLS or production resource isolation. Only small JSON configuration objects are accepted. Do not upload measurements or personal data.

## Try an experiment

1. Select **Impact response** and **Impulse noise**. Keep the input at 3 dB and the seed at 42. Compare the reference with each method by clicking a row name in **Preview comparison**. Toggle layers with the legend. The residual follows the waveform time window. The spectrogram always spans two seconds.
2. Choose **Tune on validation**, then **Review validation scores**. Each cell shows a candidate setting and its mean SNR in dB. The best setting for each method is applied automatically. Tuning retains your selected display method.
3. Open **Benchmark** and choose **Run benchmark**. Inspect the eight record scores and download **Report JSON**. For this example the median filter wins. Compare it with the rotor example in [the measured results](BENCHMARKS.md).
4. Use **Export preset** to keep the settings, **Import** to replay them and the reset arrow to restore defaults. Only the last valid preset is saved in browser local storage for this origin. A report contains results and metadata. Import its nested `preset` object alone if you wish to reuse those settings.

## CLI and local API

```sh
python -m tracefold tune --preset-only > tuned.json
python -m tracefold preview --preset tuned.json > preview.json
python -m tracefold benchmark --preset tuned.json > report.json
python -m tracefold benchmark --tune > report-with-search.json
python matrix.py > matrix.csv
```

Omitting `--preset` uses factory defaults, independent of the browser. The preview includes full-precision time series and spectrogram bins rounded to 0.01 dB. A benchmark reports per-record metrics, means, sample SNR standard deviations, the preset, protocol and software versions. Use `tune` without `--preset-only` to get the search grid and scores. A preset stores settings and a seed. Coefficients are regenerated from the matching training set. Record the code revision alongside your preset.

`GET /api/config` returns the complete schema choices, default preset, sample rate and split sizes. POST one complete preset as `application/json` to `/api/preview`, `/api/tune` or `/api/benchmark`. The API expects a version-1 object like this one.

```json
{
  "version": 1, "signal": "rotor", "noise": "white", "snr": 3, "seed": 42,
  "method": "ridge", "butter": 70, "savgol": 17, "median": 7, "ridge": 33
}
```

Preset validation rejects missing, duplicate or extra fields, unsupported choices, noninteger values in numeric fields, seeds outside 0–999999, SNR outside −10 to 25 dB and files above 4096 bytes. CLI validation errors exit with code 2. API validation errors return 4xx JSON. The workbench retains the last valid preview after a failed request.

## Tests

```sh
python -m unittest discover -s tests -v
```

The optional browser test uses Playwright with an installed Chromium on PATH or a Playwright-managed Chromium already present. It launches an isolated local server on an ephemeral port and checks plotting, keyboard changes, tuning, downloads, CLI replay, persistence, invalid input and responsive layout.

```sh
python -m pip install playwright
python tests/browser_smoke.py
```

## License and provenance

[MIT](LICENSE) covers the original application, UI assets, tests and fixture generator. The fixtures are generated entirely by local equations and seeded pseudo-random noise. No outside sensor records are redistributed. Exact clean references are essential here, so measured data without verified clean pairs was excluded.

Runtime packages [NumPy](https://numpy.org/doc/stable/license.html) and [SciPy](https://github.com/scipy/scipy/blob/v1.17.0/LICENSE.txt) use BSD-3-Clause licenses. The optional [Playwright Python](https://github.com/microsoft/playwright-python/blob/main/LICENSE) test dependency uses Apache-2.0. Dependencies and browsers are installed separately and retain their own notices, including any bundled components.
