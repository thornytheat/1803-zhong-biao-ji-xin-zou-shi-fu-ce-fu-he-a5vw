import math
import numpy as np
from .contracts import watch_Calibration


def watch_stable_probability(logits):
    return np.exp(-np.logaddexp(0.0, -np.asarray(logits, dtype=float)))


def watch_observed_pairs(pairs):
    return [(forecast, row.target) for forecast, row in pairs if row.target is not None and not row.censored]


def watch_residual_radius(residuals):
    residuals = sorted(float(abs(watch_error)) for watch_error in residuals)
    if not residuals:
        return 0.0
    watch_rank = min(len(residuals), math.ceil((len(residuals) + 1) * .80))
    return residuals[watch_rank - 1]


def watch_calibrate(pairs, classification):
    watch_known = watch_observed_pairs(pairs)
    if not watch_known:
        return watch_Calibration(0., 1., 1. if classification else 0., 0, 'NO_LABELS', classification)
    watch_estimated, watch_measured = np.asarray(watch_known, dtype=float).T
    if classification and len(set(watch_measured)) < 2:
        return watch_Calibration(0., 1., watch_residual_radius(watch_estimated-watch_measured), len(watch_known), 'SINGLE_CLASS', classification)
    if len(watch_known) < 8:
        return watch_Calibration(0., 1., watch_residual_radius(watch_estimated-watch_measured), len(watch_known), 'LOW_SUPPORT', classification)
    if classification:
        watch_limited = np.clip(watch_estimated, 1e-6, 1.-1e-6)
        logits = np.log(watch_limited / (1-watch_limited))
        watch_alternatives = []
        for watch_temp in (.70, .85, 1., 1.15, 1.4, 1.8):
            watch_probabilities = watch_stable_probability(logits / watch_temp)
            watch_alternatives.append((float(np.mean((watch_probabilities-watch_measured)**2)), abs(watch_temp-1.), watch_temp))
        watch_temperature = min(watch_alternatives)[2]
        watch_shaped = watch_stable_probability(logits / watch_temperature)
        watch_spread = float(np.var(watch_shaped))
        watch_slope = float(np.clip(np.mean((watch_shaped-watch_shaped.mean()) * (watch_measured-watch_measured.mean())) / (watch_spread+.022), .50, 1.35))
        watch_bias = float((watch_measured.mean() - watch_slope * watch_shaped.mean())*.65)
        # Keep the exported calibrator affine in raw probability and compare on the calibrator window.
        watch_candidate = np.clip(watch_bias+watch_slope*watch_estimated, 0., 1.)
        if np.mean((watch_candidate-watch_measured)**2) >= np.mean((watch_estimated-watch_measured)**2):
            watch_bias, watch_slope, watch_candidate = 0., 1., watch_estimated
        return watch_Calibration(watch_bias, watch_slope, watch_residual_radius(watch_candidate-watch_measured), len(watch_known), 'AFFINE_VALIDATED', True)
    watch_bias = float(np.median(watch_measured-watch_estimated))
    return watch_Calibration(watch_bias, 1., watch_residual_radius(watch_measured-watch_estimated-watch_bias), len(watch_known), 'RESIDUAL_VALIDATED', False)
