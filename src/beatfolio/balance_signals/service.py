import numpy as np
from .contracts import watch_Scaling, watch_Support
from .derivations import watch_FEATURE_NAMES, watch_feature_facts, watch_signal_row, watch_scaled_inputs
from ..profile import watch_AREA_NAMES


def watch_as_matrix(rows):
    matrix = np.asarray([row.number for row in rows], dtype=np.float64)
    if matrix.ndim != 2 or matrix.shape[1] != len(watch_FEATURE_NAMES):
        raise ValueError('需要非空且列宽一致的特征矩阵')
    if not np.isfinite(matrix).all():
        raise ValueError('报告含非有限特征')
    return matrix


def watch_learn_geometry(rows):
    matrix = watch_as_matrix(rows)
    watch_center = np.median(matrix, axis=0)
    watch_quantiles = np.quantile(matrix, [.15, .85], axis=0)
    watch_width = watch_quantiles[1] - watch_quantiles[0]
    watch_degenerate = watch_width <= 1e-9
    return watch_Scaling(tuple(watch_center), tuple(np.where(watch_degenerate, 1., watch_width)),
                   tuple(name for name, watch_closed in zip(watch_FEATURE_NAMES, watch_degenerate, strict=True) if watch_closed), len(matrix))


def watch_to_standard(matrix, geometry):
    return (np.asarray(matrix, dtype=np.float64) - geometry.centers) / geometry.scales


def watch_support_check(row, geometry, seen_areas):
    watch_standard = watch_to_standard(row.number, geometry)
    watch_raw_positions = watch_scaled_inputs(row.source_values)
    watch_reasons = []
    watch_novel = [watch_FEATURE_NAMES[i] for i, watch_position in enumerate(watch_raw_positions) if not -.18 <= watch_position <= 1.18]
    if watch_novel:
        watch_reasons.append('OUTSIDE_READING_ENVELOPE')
    if row.area not in seen_areas:
        watch_reasons.append('AREA_WITHOUT_HISTORY')
    watch_columns = tuple(watch_FEATURE_NAMES[i] for i in np.argsort(-np.abs(watch_standard), kind='stable')[:3])
    watch_distance = float(np.max(np.abs(watch_standard)))
    if watch_distance > 4.2:
        watch_reasons.append('OUTSIDE_TRAINING_SUPPORT')
    return watch_Support(watch_distance, tuple(watch_reasons), tuple(watch_novel) or watch_columns)


def watch_per_area(rows):
    rows = tuple(rows)
    return {name: sum(row.area == name for row in rows) for name in watch_AREA_NAMES}


def watch_perturbation_paths(ticket, geometry):
    from dataclasses import replace
    from ..profile import watch_FIELDS
    watch_origin = watch_signal_row(ticket)
    raw = watch_origin.source_values
    watch_positive = []
    watch_negative = []
    for watch_position, (field,watch_label,watch_lower,watch_upper) in enumerate(watch_FIELDS):
        watch_span = float(watch_upper)-float(watch_lower)
        watch_step = max(.01, watch_span*.04)
        watch_measure = raw[watch_position]
        watch_upper_perturbation = list(raw)
        watch_lower_perturbation = list(raw)
        watch_upper_perturbation[watch_position] = watch_measure + watch_step
        watch_lower_perturbation[watch_position] = max(0.,watch_measure-watch_step)
        watch_up = watch_signal_row(replace(ticket,readings=tuple(watch_upper_perturbation)))
        watch_down = watch_signal_row(replace(ticket,readings=tuple(watch_lower_perturbation)))
        watch_positive.append((field,watch_label,watch_measure,watch_upper_perturbation[watch_position],watch_up))
        watch_negative.append((field,watch_label,watch_measure,watch_lower_perturbation[watch_position],watch_down))
    watch_findings = []
    baseline = watch_to_standard(watch_origin.number,geometry)
    for watch_up,watch_down in zip(watch_positive,watch_negative,strict=True):
        watch_high_delta = watch_to_standard(watch_up[-1].number,geometry)-baseline
        watch_low_delta = watch_to_standard(watch_down[-1].number,geometry)-baseline
        watch_fields = tuple(watch_FEATURE_NAMES[watch_slot] for watch_slot,value in enumerate(watch_high_delta) if abs(value)>1e-8)
        watch_findings.append({'field':watch_up[0],'label':watch_up[1],'original':watch_up[2],'low':watch_down[3],'high':watch_up[3],
                         'lower_input':watch_down[-1].number,'upper_input':watch_up[-1].number,'affected':watch_fields,
                         'span_movement':float(np.linalg.norm(watch_high_delta-watch_low_delta))})
    return watch_findings


def watch_feature_quality(rows,geometry):
    samples = tuple(rows)
    matrix = watch_to_standard(watch_as_matrix(samples),geometry)
    watch_violations = []
    for watch_slot, name in enumerate(watch_FEATURE_NAMES):
        watch_column = matrix[:,watch_slot]
        watch_center = float(np.median(watch_column))
        watch_deviations = np.abs(watch_column-watch_center)
        watch_violations.append({'feature':name,'max_robust_distance':float(np.max(watch_deviations)),
                           'beyond_training_width':int(np.count_nonzero(watch_deviations>1.)),
                           'same_center':int(np.count_nonzero(watch_deviations<1e-6))})
    return watch_violations
def watch_summarize_feature_flags(rows, geometry, observed_areas):
    items = [watch_support_check(row,geometry,observed_areas) for row in rows]
    watch_counters = {}
    for watch_item in items:
        for watch_column in watch_item.contributing:
            if watch_item.reasons:
                watch_counters[watch_column] = watch_counters.get(watch_column,0) + 1
    return {'review_columns':watch_counters,'observed':len(items),'accepted':sum(watch_item.accepted for watch_item in items),
            'out_of_support':sum(not watch_item.accepted for watch_item in items)}
