from collections import Counter
from .contracts import watch_ShiftReport
from .buckets import watch_column_shift, watch_fit_breaks, watch_hist_counts, watch_psi
from ..balance_signals.service import watch_FEATURE_NAMES, watch_support_check
from ..profile import watch_AREA_NAMES


def watch_watch(reference, present, geometry):
    watch_known = {row.area for row in reference}
    watch_outside = Counter(row.area for row in present if not watch_support_check(row, geometry, watch_known).accepted)
    watch_old_areas = Counter(row.area for row in reference)
    watch_new_areas = Counter(row.area for row in present)
    watch_buckets = [watch_column_shift(name, [r.number[i] for r in reference], [r.number[i] for r in present])
               for i, name in enumerate(watch_FEATURE_NAMES)]
    watch_risk = sum(watch_outside.values())
    watch_areas = tuple({'area': name, 'training': watch_old_areas[name], 'current': watch_new_areas[name], 'outside': watch_outside[name],
                   'share_delta': round(watch_new_areas[name]/max(1,len(present))-watch_old_areas[name]/max(1,len(reference)), 5)}
                  for name in watch_AREA_NAMES)
    watch_maximum = max(watch_entry.divergence for watch_entry in watch_buckets)
    if not present:
        watch_level = 'EMPTY'
    elif watch_risk/len(present) > .25:
        watch_level = 'HIGH_OOD'
    elif watch_maximum >= .25:
        watch_level = 'WATCH_SHIFT'
    else:
        watch_level = 'STABLE'
    return watch_ShiftReport(tuple(sorted(watch_buckets,key=lambda row: (-row.divergence, row.column))), watch_areas, watch_level, len(present), watch_risk)


def watch_largest_contributors(report, take=3):
    if take < 1:
        raise ValueError('至少保留一列漂移证据')
    return tuple(watch_feature.public() for watch_feature in report.features[:take])


def watch_conditional_population(report, reference, present):
    # A global mix change can hide a stable process in each work area.
    watch_evidence = []
    for area in watch_AREA_NAMES:
        watch_previous = tuple(row for row in reference if row.area==area)
        current = tuple(row for row in present if row.area==area)
        if not watch_previous or not current:
            watch_evidence.append({'area':area,'state':'NO_PAIR','source':len(watch_previous),'present':len(current),'variables':[]})
            continue
        watch_components = []
        for watch_column, name in enumerate(watch_FEATURE_NAMES):
            source = [row.number[watch_column] for row in watch_previous]
            watch_delivered = [row.number[watch_column] for row in current]
            watch_candidate = watch_column_shift(name,source,watch_delivered)
            watch_overall = next(watch_item for watch_item in report.features if watch_item.column==watch_candidate.column)
            watch_components.append({'feature':name,'conditional_psi':watch_candidate.divergence,
                               'global_psi':watch_overall.divergence,'excess':watch_candidate.divergence-watch_overall.divergence})
        watch_evidence.append({'area':area,'state':'LOW_COUNTS' if min(len(watch_previous),len(current))<8 else 'COMPARABLE',
                         'source':len(watch_previous),'present':len(current),
                         'variables':sorted(watch_components,key=lambda watch_item:(-watch_item['conditional_psi'],watch_item['feature']))})
    return watch_evidence


def watch_isolate_mix(reference,present):
    watch_source_areas = Counter(watch_item.area for watch_item in reference)
    watch_current_areas = Counter(watch_item.area for watch_item in present)
    if not watch_source_areas or not watch_current_areas:
        return {'balance':0.,'focus':None,'rows':[]}
    watch_n_old,watch_n_new = sum(watch_source_areas.values()),sum(watch_current_areas.values())
    watch_entries = []
    for area in watch_AREA_NAMES:
        watch_previous = watch_source_areas[area]/watch_n_old
        current = watch_current_areas[area]/watch_n_new
        watch_entries.append({'area':area,'before':watch_previous,'now':current,'distance':abs(current-watch_previous)})
    watch_dominant = max(watch_entries,key=lambda watch_item:(watch_item['distance'],watch_item['area']))
    return {'balance':sum(watch_item['distance'] for watch_item in watch_entries)/2,'focus':watch_dominant['area'],'rows':watch_entries}


def watch_window_feedback(area, baseline, current, threshold=.25):
    from math import isfinite
    if threshold<=0 or not isfinite(threshold):
        raise ValueError('漂移报警线须为正有限值')
    baseline = [row for row in baseline if row.area==area]
    current = [row for row in current if row.area==area]
    if not baseline or not current:
        return []
    watch_identified = []
    for watch_column, name in enumerate(watch_FEATURE_NAMES):
        watch_score = watch_column_shift(name,[row.number[watch_column] for row in baseline],[row.number[watch_column] for row in current])
        if watch_score.divergence>=threshold:
            watch_identified.append(watch_score.public())
    return sorted(watch_identified,key=lambda watch_item:(-watch_item['psi'],watch_item['feature']))
def watch_paired_historical_reasons(present,geometry,reference):
    watch_known = {watch_record.area for watch_record in reference}
    watch_suspect = [watch_support_check(watch_record,geometry,watch_known) for watch_record in present]
    counts = Counter(code for watch_finding in watch_suspect for code in watch_finding.reasons)
    return {'items':len(watch_suspect),'review':sum(not watch_finding.accepted for watch_finding in watch_suspect),
            'reasons':dict(counts),'furthest':max((watch_item.novelty for watch_item in watch_suspect),default=0.)}

def watch_observable_shift_alerts(present, reference, geometry):
    current = tuple(present)
    watch_training = tuple(reference)
    watch_changes = watch_watch(watch_training,current,geometry)
    return [{'area':area,'alerts':watch_window_feedback(area,watch_training,current)} for area in watch_AREA_NAMES
            if any(watch_part['area']==area and watch_part['current']>=3 for watch_part in watch_changes.areas)]
