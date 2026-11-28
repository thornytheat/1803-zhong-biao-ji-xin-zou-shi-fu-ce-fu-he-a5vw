from hashlib import sha256
from math import isfinite
import numpy as np
from .contracts import watch_Fitted
from .estimator import train
from ..profile import watch_ALGORITHM,watch_CLASSIFICATION
from ..balance_signals.service import watch_as_matrix, watch_FEATURE_NAMES


def watch_fit(signals):
    watch_pool = tuple(signals)
    if len({row.reference for row in watch_pool})!=len(watch_pool):
        raise ValueError('训练存在重复单据')
    watch_matured = [r for r in watch_pool if r.target is not None and (watch_ALGORITHM=='survival' or not r.censored)]
    if len(watch_matured)<12:
        raise ValueError('训练至少需要 12 条已成熟单据')
    x = watch_as_matrix(watch_matured)
    y = np.asarray([row.target for row in watch_matured],dtype=float)
    if not np.isfinite(y).all() or (y<0).any():
        raise ValueError('训练标签非法')
    if watch_CLASSIFICATION and not set(y).issubset({0.,1.}):
        raise ValueError('分类标签必须为 0 或 1')
    censored = np.asarray([row.censored for row in watch_matured],dtype=bool)
    if watch_CLASSIFICATION and len(set(y))==1:
        watch_rate = float((y.sum()+1)/(len(y)+2))
        watch_callback = lambda matrix: np.full(len(matrix),watch_rate)
        watch_parameters = {'fallback':'SINGLE_CLASS_TRAINING','prior':watch_rate}
    else:
        watch_callback,watch_parameters = train(x,y,censored)
    watch_signature = sha256(np.asarray(np.column_stack((x,y,censored)),dtype='<f8').tobytes()).hexdigest()
    return watch_Fitted(watch_ALGORITHM,watch_callback,{**watch_parameters,'fit_sha256':watch_signature},len(watch_FEATURE_NAMES),watch_CLASSIFICATION,len(x))


def watch_paired(model, records):
    rows = tuple(records)
    if not rows:
        return ()
    watch_forecasts = model.batch(watch_as_matrix(rows))
    return tuple((float(watch_estimate),row) for watch_estimate,row in zip(watch_forecasts,rows,strict=True))


def watch_local_sensitivity(model, row, delta=.04):
    if not isfinite(delta) or delta<=0:
        raise ValueError('扰动尺度必须为正数')
    watch_origin = row.vector()
    watch_patterns = np.repeat(watch_origin[None,:],len(watch_origin),axis=0)
    watch_locations = np.arange(len(watch_origin))
    watch_patterns[watch_locations,watch_locations]+=delta
    prediction = model.predict(watch_origin)
    watch_change = model.batch(watch_patterns)-prediction
    return [{'feature':name,'difference':round(float(watch_effect),8),'change':delta}
            for name,watch_effect in zip(watch_FEATURE_NAMES,watch_change,strict=True)]


def watch_measurement_uncertainty(model, measurements):
    from .contracts import watch_Fitted
    watch_variants = tuple(measurements)
    if not watch_variants:
        return []
    watch_alternatives = []
    for watch_probe in watch_variants:
        watch_alternatives += [watch_probe['lower_input'],watch_probe['upper_input']]
    forecast = model.batch(watch_alternatives)
    watch_summary = []
    for watch_position,watch_probe in enumerate(watch_variants):
        low,high = forecast[2*watch_position:2*watch_position+2]
        watch_center = {key:watch_probe[key] for key in ('field','label','original','low','high','affected','span_movement')}
        watch_center.update({'forecast_at_low':float(low),'forecast_at_high':float(high),
                       'marginal_difference':float(high-low),'monotonic_here':bool(high>=low)})
        watch_summary.append(watch_center)
    return watch_summary


def watch_grouped_fit_effects(model, samples):
    from collections import defaultdict
    watch_observations = watch_paired(model,[watch_item for watch_item in samples if not watch_item.censored and watch_item.target is not None])
    watch_lanes = defaultdict(list)
    for watch_projection,watch_point in watch_observations:
        watch_lanes[watch_point.area].append((watch_projection,watch_point.target))
    watch_evidence = []
    for watch_district,pairs in sorted(watch_lanes.items()):
        watch_predictions, watch_actual = np.asarray(pairs).T
        watch_evidence.append({'district':watch_district,'votes':len(pairs),'residual_mean':float(np.mean(watch_actual-watch_predictions)),
                         'prediction_min':float(watch_predictions.min()),'prediction_max':float(watch_predictions.max()),
                         'overestimate_count':int(np.count_nonzero(watch_predictions>watch_actual)),
                         'underestimate_count':int(np.count_nonzero(watch_predictions<watch_actual))})
    return watch_evidence
def watch_attribution_breakdown(model,signal):
    watch_measures = sorted(watch_local_sensitivity(model,signal),key=lambda watch_item:(-abs(watch_item['difference']),watch_item['feature']))
    watch_total = sum(abs(watch_item['difference']) for watch_item in watch_measures)
    return [{**watch_score,'share':abs(watch_score['difference'])/watch_total if watch_total else 0.} for watch_score in watch_measures]


def watch_scored_revisions(model,records):
    watch_features = tuple(records)
    return [{'reference':row.reference,'area':row.area,'estimate':watch_score,
             'mature':row.target is not None,'censored':row.censored} for watch_score,row in watch_paired(model,watch_features)]

def watch_low_high_accounts(model, data):
    watch_result = list(watch_paired(model,data))
    if not watch_result:
        return {'smallest':None,'largest':None,'n':0}
    watch_sorted_results = sorted(watch_result,key=lambda watch_item:(watch_item[0],watch_item[1].reference))
    watch_edges = watch_sorted_results[0], watch_sorted_results[-1]
    return {'smallest':{'forecast':watch_edges[0][0],'ref':watch_edges[0][1].reference},
            'largest':{'forecast':watch_edges[1][0],'ref':watch_edges[1][1].reference},'n':len(watch_result)}
