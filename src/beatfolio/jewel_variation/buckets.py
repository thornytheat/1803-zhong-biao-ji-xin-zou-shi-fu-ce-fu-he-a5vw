import numpy as np
from .contracts import watch_FeatureShift


def watch_hist_counts(values, cuts):
    watch_assignments = np.searchsorted(cuts, values, side='right')
    return np.bincount(watch_assignments, minlength=len(cuts)+1)


def watch_fit_breaks(values):
    if not len(values):
        raise ValueError('漂移参考窗为空')
    source = np.asarray(values, dtype=float)
    raw = np.quantile(source, [.10,.25,.5,.75,.90])
    if np.ptp(source)<1e-9:
        watch_center = float(source[0])
        return (watch_center-max(1e-8, abs(watch_center)*1e-7), watch_center+max(1e-8, abs(watch_center)*1e-7))
    return tuple(float(watch_bound) for watch_bound in np.unique(raw) if source.min() < watch_bound < source.max())


def watch_stabilized_distribution(counts):
    watch_padded = np.asarray(counts, dtype=float) + .5
    return watch_padded / watch_padded.sum()


def watch_psi(reference_counts, live_counts):
    if not sum(live_counts):
        return 0.0
    watch_ref = watch_stabilized_distribution(reference_counts)
    watch_new = watch_stabilized_distribution(live_counts)
    return float(np.sum((watch_new-watch_ref)*np.log(watch_new/watch_ref)))


def watch_column_shift(name, train, live):
    cuts = watch_fit_breaks(train)
    watch_old = watch_hist_counts(train, cuts)
    watch_new = watch_hist_counts(live, cuts)
    return watch_FeatureShift(name, watch_psi(watch_old,watch_new), len(train), len(live),
                        tuple(int(v) for v in watch_old), tuple(int(v) for v in watch_new), cuts)
