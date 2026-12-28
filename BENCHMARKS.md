# Evaluation protocol and measured results

## Reproduce

Run `python matrix.py > matrix.csv` in the environment described in [README](README.md). It tunes each signal and noise combination separately using the same seed and SNR. The CSV includes the selected parameter, mean output SNR, sample standard deviation, RMSE and spectral error for each method. The table shows means rounded to 0.01 dB, measured on Linux with Python 3.12.14, NumPy 2.3.5 and SciPy 1.17.0. Different numerical libraries can change low-order digits.

All rows use seed 42, input SNR 3.00 dB and eight paired test records. Bold values are the largest mean in each row. No significance test was performed.

| Synthetic reference | Noise | Butterworth | Savitzky–Golay | Median | Ridge |
|---|---|---:|---:|---:|---:|
| Rotor | White | 12.30 | 12.18 | 10.62 | **12.76** |
| Rotor | Impulse | 12.41 | 12.19 | 16.47 | **17.20** |
| Rotor | Hum | 14.21 | 12.17 | 9.92 | **17.08** |
| Sweep | White | 7.51 | 7.16 | 5.64 | **8.65** |
| Sweep | Impulse | 7.42 | 7.13 | 11.15 | **13.63** |
| Sweep | Hum | 3.52 | 3.43 | 3.36 | **9.83** |
| Impact | White | 9.06 | 8.82 | 7.27 | **11.70** |
| Impact | Impulse | 8.97 | 8.75 | **12.70** | 11.43 |
| Impact | Hum | 3.61 | 3.79 | 4.09 | **9.20** |

For rotor plus white noise the winning validation settings were 50 Hz, 25 samples, 13 samples and 65 samples respectively. On test records ridge reached 12.76 ± 0.41 dB, RMSE 0.2304 and spectral error 17.36%. Butterworth reached 12.30 ± 0.46 dB, RMSE 0.2428 and spectral error 18.91%. The ± values describe variation across records.

## What was measured

- Each record contains 2,048 samples at 1,024 Hz. A rotor combines a slowly modulated fundamental and two harmonics. A linear chirp sweeps from 6–15 Hz to 140–185 Hz. The impact generator sums decaying oscillations at 45–95 Hz with jittered start times.
- Each clean record is normalized to unit RMS. Additive noise starts as standard Gaussian samples. Impulse noise multiplies a random 2.5% of samples in expectation by 15. Hum adds a 60 Hz sinusoid of amplitude 3 and random phase. The entire noise vector is scaled for the exact requested energy ratio on each record.
- NumPy SeedSequence uses the preset seed, split ID and record index. Two PCG64 child streams separate clean and noise draws. Split IDs 0 through 3 denote train, validation, test and preview. Records are split before windowing. All methods see the same observations. Comparisons across noise scenarios intentionally share source draws.
- The ridge model fits on 16 complete training records. For every candidate, the validation score is the mean of six per-record SNRs. Search selects the first maximum per method across eight candidates defined in `tracefold/engine.py`. Test records never enter automated training or tuning. The visible preview is separate. Test scores are computed on request and include boundary samples.
- Every method can use future samples. The [Butterworth design](https://docs.scipy.org/doc/scipy/reference/generated/scipy.signal.butter.html) uses a fourth-order low-pass with [forward-backward second-order sections](https://docs.scipy.org/doc/scipy/reference/generated/scipy.signal.sosfiltfilt.html). Its setting is the single-pass cutoff. [Savitzky–Golay](https://docs.scipy.org/doc/scipy/reference/generated/scipy.signal.savgol_filter.html) uses quadratic fits. Median and polynomial filters use mirrored boundaries.
- The learned method uses a centered window with reflected boundaries and concatenates the samples with copies clipped to ±2. It solves [ridge regression](https://scikit-learn.org/stable/modules/generated/sklearn.linear_model.Ridge.html) in NumPy, minimizing mean squared error plus 0.001 times squared weight norm, with no intercept. There are 10 to 130 coefficients. Only the training pairs determine them. The implementation accumulates the Gram matrix record by record.
- SNR is 10 log10 of clean energy divided by residual energy, capped at 160 dB. Residual is estimate minus reference. Gain subtracts input SNR. RMSE uses the full record. Spectral error is 100 times the L2 norm of the difference in one-sided real FFT magnitudes divided by the reference magnitude norm. It ignores phase, so interpret it alongside RMSE. Aggregation averages per-record metrics with equal weights.
- The [short-time Fourier transform](https://docs.scipy.org/doc/scipy/reference/generated/scipy.signal.ShortTimeFFT.html) display uses a periodic 128-point Hann window, 16-sample hop, zero padding at the record edges and 65 real FFT bins. Magnitude is divided by the window sum, without one-sided doubling. Colors span −70 to 0 dB relative to unit magnitude. The spectrogram is distinct from the whole-record spectral metric.

## Limits

These are small, synthetic, matched-distribution experiments. The learned model is trained separately for every generator, noise type and SNR. It has access to labeled training data that the classical filters do not use. The narrow parameter grids favor some signals, and ridge selected the largest window throughout this matrix. The sweep has no dedicated hum-rejection baseline. Unseen sensor dynamics, changing noise, different record lengths and real-time constraints may change the ordering. No real-world, latency or cross-domain performance is claimed. Repeated manual optimization against the displayed test set compromises its independence. Freeze choices and use a fresh seed for an additional check.
