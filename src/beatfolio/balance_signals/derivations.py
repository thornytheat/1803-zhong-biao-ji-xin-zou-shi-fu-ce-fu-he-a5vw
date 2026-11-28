from .contracts import watch_Signals

watch_FEATURE_NAMES = ('amplitude', 'beat_error', 'reserve_hours', 'tilt', 'elastic_loss', 'pose_penalty', 'wind_gap', 'escapement_drag')


def watch_derive(values):
    watch_amplitude, watch_beat_error, watch_reserve_hours, watch_tilt = watch_scaled_inputs(values)
    watch_elastic_loss = watch_amplitude*(1-watch_reserve_hours)
    watch_pose_penalty = watch_beat_error*watch_tilt
    watch_wind_gap = 1-watch_reserve_hours
    watch_escapement_drag = (watch_amplitude+watch_beat_error)*.5
    return (watch_amplitude, watch_beat_error, watch_reserve_hours, watch_tilt,
            watch_elastic_loss, watch_pose_penalty, watch_wind_gap, watch_escapement_drag)


def watch_signal_row(ticket):
    watch_derived = watch_derive(ticket.readings)
    return watch_Signals(ticket.reference, ticket.area, watch_derived, ticket.readings, ticket.outcome, ticket.censored)


def watch_scaled_inputs(values):
    watch_amplitude, watch_beat_error, watch_reserve_hours, watch_tilt = values
    watch_amplitude_fraction = (watch_amplitude - 2.) / (24. - 2.)
    watch_beat_error_fraction = (watch_beat_error - 1.) / (10. - 1.)
    watch_reserve_hours_fraction = (watch_reserve_hours - 8.) / (52. - 8.)
    watch_tilt_fraction = (watch_tilt - 0.) / (40. - 0.)
    return watch_amplitude_fraction, watch_beat_error_fraction, watch_reserve_hours_fraction, watch_tilt_fraction


def watch_feature_facts(values):
    watch_normalized = watch_scaled_inputs(values)
    watch_calculated = watch_derive(values)
    return [{'field': name, 'raw': raw, 'position': round(watch_pos, 4), 'derived': round(watch_mix, 5)}
            for name, raw, watch_pos, watch_mix in zip(watch_FEATURE_NAMES[:4], values, watch_normalized, watch_calculated[4:], strict=True)]
