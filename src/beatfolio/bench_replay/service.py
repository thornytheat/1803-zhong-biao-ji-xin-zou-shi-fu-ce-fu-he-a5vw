from collections import defaultdict
from statistics import mean, median
from .calibration import watch_calibrate, watch_residual_radius
from .contracts import watch_Validation


def watch_benchmark(labels, classification):
    watch_settled = [watch_label for watch_label in labels if watch_label is not None]
    if not watch_settled:
        raise ValueError('参考线缺少成熟结果')
    return mean(watch_settled) if classification else median(watch_settled)


def watch_average_precision(points):
    watch_total = sum(watch_actual == 1 for _, watch_actual in points)
    if not watch_total:
        return None
    watch_buckets = defaultdict(list)
    for watch_estimate, watch_actual in points:
        watch_buckets[watch_estimate].append(watch_actual)
    watch_considered = watch_retrieved = 0
    watch_result = 0.0
    for watch_score in sorted(watch_buckets, reverse=True):
        watch_group = watch_buckets[watch_score]
        watch_hits = int(sum(watch_group))
        watch_retrieved += watch_hits
        watch_considered += len(watch_group)
        watch_result += watch_hits / watch_total * watch_retrieved / watch_considered
    return watch_result


def watch_evaluate(pairs, mapping, baseline, classification):
    watch_by_area = defaultdict(list)
    for raw, row in pairs:
        if row.target is None or row.censored:
            continue
        watch_estimate = mapping.apply(raw)
        low, high = mapping.band(raw)
        watch_by_area[row.area].append((watch_estimate, row.target, low <= row.target <= high))
    rows = [watch_record for watch_group in watch_by_area.values() for watch_record in watch_group]
    watch_loss = lambda guess, watch_actual: (guess-watch_actual)**2 if classification else abs(guess-watch_actual)
    watch_strata = tuple({'area': area, 'n': len(records), 'loss': round(mean(watch_loss(e, y) for e, y, _ in records), 6),
                    'covered': sum(watch_covered for _, _, watch_covered in records)} for area, records in sorted(watch_by_area.items()))
    return watch_Validation('Brier' if classification else 'MAE',
                      mean(watch_loss(watch_estimate, watch_actual) for watch_estimate, watch_actual, _ in rows) if rows else None,
                      mean(watch_loss(baseline, watch_actual) for _, watch_actual, _ in rows) if rows else None,
                      len(rows), sum(y == 1 for _, y, _ in rows) if classification else 0,
                      sum(watch_overlap for _, _, watch_overlap in rows),
                      watch_average_precision([(e,y) for e,y,_ in rows]) if classification else None, watch_strata)


def watch_audit_residuals(pairs,calibration):
    from statistics import median
    residuals = [(calibration.apply(watch_score)-row.target,row.area) for watch_score,row in pairs
                 if row.target is not None and not row.censored]
    if not residuals:
        return {'median':None,'bias':None,'coverage':None,'bands':[]}
    watch_buckets = []
    for area in sorted({name for _,name in residuals}):
        watch_signed = [watch_error for watch_error,name in residuals if name==area]
        watch_inside = sum(abs(watch_error)<=calibration.radius+1e-12 for watch_error in watch_signed)
        watch_buckets.append({'area':area,'observed':len(watch_signed),'bias':mean(watch_signed),
                        'covered':watch_inside,'overestimate':sum(watch_error>0 for watch_error in watch_signed),
                        'underestimate':sum(watch_error<0 for watch_error in watch_signed)})
    watch_global_error = [watch_error for watch_error,_ in residuals]
    return {'median':median(watch_global_error),'bias':mean(watch_global_error),'bands':watch_buckets,
            'coverage':sum(row['covered'] for row in watch_buckets)/len(watch_global_error)}


def watch_reliability_points(pairs,mapping):
    watch_effective = [(mapping.apply(watch_score),row.target) for watch_score,row in pairs if row.target is not None and not row.censored]
    if not mapping.classification:
        return []
    watch_bins = [[] for _ in range(5)]
    for watch_projection,watch_actual in watch_effective:
        watch_bins[min(4,int(watch_projection*5))].append((watch_projection,watch_actual))
    watch_reliability = []
    for watch_index,points in enumerate(watch_bins):
        if points:
            watch_avg_pred = mean(prediction for prediction,_ in points)
            watch_rate = mean(watch_actual for _,watch_actual in points)
        else:
            watch_avg_pred = watch_rate = None
        watch_reliability.append({'bin':watch_index,'bounds':[watch_index/5,(watch_index+1)/5],'n':len(points),
                            'predicted':watch_avg_pred,'observed':watch_rate,
                            'gap':abs(watch_avg_pred-watch_rate) if points else None})
    return watch_reliability
def watch_choose_operating_threshold(pairs,mapping,missed_cost=3.,false_cost=1.):
    if min(missed_cost,false_cost)<=0:
        raise ValueError('复核成本须为正')
    if not mapping.classification:
        return None
    labels = [(mapping.apply(watch_score),watch_point.target) for watch_score,watch_point in pairs if not watch_point.censored and watch_point.target is not None]
    if len({watch_label for _,watch_label in labels})<2:
        return None
    watch_cases = []
    for watch_level in (.15,.25,.35,.45,.55,.65,.75,.85):
        watch_missed = sum(watch_score<watch_level and watch_observed==1 for watch_score,watch_observed in labels)
        watch_unnecessary = sum(watch_score>=watch_level and watch_observed==0 for watch_score,watch_observed in labels)
        watch_cases.append({'threshold':watch_level,'missed':watch_missed,'unnecessary':watch_unnecessary,
                      'dispatch_loss':missed_cost*watch_missed+false_cost*watch_unnecessary})
    return {'minimum':min(watch_cases,key=lambda watch_item:(watch_item['dispatch_loss'],watch_item['missed'],watch_item['threshold'])),'grid':watch_cases}
