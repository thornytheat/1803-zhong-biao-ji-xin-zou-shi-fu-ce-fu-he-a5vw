from math import ceil, isfinite
from .contracts import watch_Candidate
from ..balance_signals.service import watch_feature_facts, watch_scaled_inputs


def watch_demand_and_limits(readings, prediction, band):
    watch_amplitude, watch_beat_error, watch_reserve_hours, watch_tilt = watch_scaled_inputs(readings)
    watch_expected_beatfolio = prediction
    watch_requested_beatfolio = 8+watch_expected_beatfolio*.3+11*watch_tilt
    watch_deadline_beatfolio = ceil(12+17*watch_beat_error+9*watch_tilt)
    watch_cutoff_beatfolio = 13.00 + .06 * watch_reserve_hours
    watch_priority_beatfolio = watch_expected_beatfolio + .33 * (band[1]-band[0]) + watch_tilt

    watch_reasons = []
    if watch_beat_error>.76 and watch_amplitude>.70:
        watch_reasons.append('IMPACT_SUSPECTED')
    if watch_reserve_hours<.18 and watch_amplitude>.52:
        watch_reasons.append('WIND_BEFORE_TIMING')
    if watch_tilt>.82 and watch_beat_error>.64:
        watch_reasons.append('POSE_JIG_RECHECK')

    return (watch_requested_beatfolio, watch_deadline_beatfolio, watch_cutoff_beatfolio,
            watch_priority_beatfolio, tuple(watch_reasons))


def watch_judge(ticket, signal, mapping, support, model):
    raw = model.predict(signal.number)
    prediction = mapping.apply(raw)
    band = mapping.band(raw)
    if not isfinite(prediction):
        raise ValueError('预测应为有限值')
    request, watch_deadline, threshold, watch_priority, watch_errors = watch_demand_and_limits(ticket.readings, prediction, band)
    watch_reasons = watch_errors + support.reasons
    if mapping.status in {'NO_LABELS', 'SINGLE_CLASS', 'LOW_SUPPORT'}:
        watch_reasons += ('CALIBRATION_REVIEW',)
    return watch_Candidate(ticket.reference, ticket.area, round(prediction,6), tuple(round(v,6) for v in band),
                     max(1,ceil(request)), round(watch_priority,8), watch_reasons, threshold,
                     tuple(watch_feature_facts(ticket.readings)), watch_deadline, ticket.revision)
