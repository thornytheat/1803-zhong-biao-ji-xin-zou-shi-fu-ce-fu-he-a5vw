from collections import defaultdict
from math import isfinite

from ..balance_signals.derivations import watch_signal_row
from ..atelier_signoff.wire import watch_canonical_json, watch_fingerprint
from ..position_book.timeline import watch_visible_versions
from ..profile import watch_AREA_NAMES
from .contracts import (
    watch_Edition,
    watch_Rollout,
    watch_SealedBacktest,
    watch_StationMetric,
    watch_StationVerdict,
)


def watch_build_panel(records, cutoff, trained_union):
    """按封存时点构造对照面板。

    可见性复用时间窗规则：事件与收件都不晚于 cutoff 的最新修订才可见；
    标签须在 cutoff 前成熟且未截尾；任一版本训练用过的机芯整体剔除。
    """
    trained = frozenset(trained_union)
    visible = watch_visible_versions(records, cutoff)
    visible_keys = {row.reference for row in visible}
    panel, excluded = [], []
    for row in visible:
        if row.reference in trained:
            excluded.append((row.reference, 'TRAINED_BY_EDITION'))
        elif row.resolved is None or row.resolved > cutoff:
            excluded.append((row.reference, 'LABEL_NOT_MATURE'))
        elif row.censored:
            excluded.append((row.reference, 'CENSORED'))
        else:
            panel.append(row)
    late_seen = set()
    for row in records:
        if row.reference in visible_keys or row.reference in late_seen:
            continue
        if row.received > cutoff:
            excluded.append((row.reference, 'LATE_DELIVERY'))
            late_seen.add(row.reference)
    return tuple(panel), tuple(sorted(set(excluded)))


def _station_mae(signals, edition):
    grouped = defaultdict(list)
    covered = defaultdict(int)
    for signal in signals:
        raw = edition.model.predict(signal.vector())
        forecast = edition.calibration.apply(raw)
        grouped[signal.area].append(abs(forecast - signal.target))
        low, high = edition.calibration.band(raw)
        if low <= signal.target <= high:
            covered[signal.area] += 1
    metrics = []
    for area in watch_AREA_NAMES:
        errors = grouped.get(area, ())
        metrics.append((area, sum(errors) / len(errors) if errors else None, len(errors), covered.get(area, 0)))
    return metrics


def watch_compare_editions(signals, candidate, incumbent):
    """同一面板上逐工位比较两个版本，指标只来自双方都未训练过的机芯。"""
    if not isinstance(candidate, watch_Edition) or not isinstance(incumbent, watch_Edition):
        raise ValueError('对照需要两个已封存版本对象')
    candidate_view = {area: (mae, count, covered) for area, mae, count, covered in _station_mae(signals, candidate)}
    incumbent_view = {area: mae for area, mae, _, _ in _station_mae(signals, incumbent)}
    result = []
    for area in watch_AREA_NAMES:
        candidate_mae, count, covered = candidate_view[area]
        incumbent_mae = incumbent_view[area]
        if candidate_mae is None or incumbent_mae is None:
            delta = None
        else:
            delta = candidate_mae - incumbent_mae
        result.append(watch_StationMetric(area, count, candidate_mae, incumbent_mae, delta, covered))
    return tuple(result)


def watch_sealed_fingerprint(seal_key, cutoff, candidate, incumbent, panel, excluded, metrics, targets):
    payload = {
        'seal_key': seal_key,
        'cutoff': cutoff.isoformat(),
        'candidate': candidate.name,
        'incumbent': incumbent.name,
        'panel': sorted((row.reference, row.revision, row.area, round(float(target), 8))
                        for row, target in zip(panel, targets, strict=True)),
        'excluded': sorted(set(excluded)),
        'metrics': sorted(
            (metric.area, metric.count, metric.covered,
             None if metric.candidate_mae is None else round(metric.candidate_mae, 8),
             None if metric.incumbent_mae is None else round(metric.incumbent_mae, 8))
            for metric in metrics),
    }
    return watch_fingerprint(payload), watch_canonical_json(payload)


def watch_seal_backtest(records, cutoff, candidate, incumbent, seal_key):
    """封存一次对照回测。迟到数据在 cutoff 不可见，封存结果不可变。"""
    if not 4 <= len(seal_key) <= 96:
        raise ValueError('封存标识长度须在 4 至 96 之间')
    trained_union = candidate.trained_references | incumbent.trained_references
    panel, excluded = watch_build_panel(records, cutoff, trained_union)
    signals = tuple(watch_signal_row(row) for row in panel)
    metrics = watch_compare_editions(signals, candidate, incumbent)
    digest, _ = watch_sealed_fingerprint(seal_key, cutoff, candidate, incumbent, panel, excluded,
                                         metrics, tuple(signal.target for signal in signals))
    return watch_SealedBacktest(seal_key, cutoff.isoformat(), panel, metrics, excluded,
                                candidate.name, incumbent.name, digest)


def watch_verify_seal(seal, records, candidate, incumbent):
    """用当前数据按原 cutoff 重新封存，核对指纹，证明迟到实测未改写封存。"""
    from datetime import datetime
    cutoff = datetime.fromisoformat(seal.cutoff)
    replayed = watch_seal_backtest(records, cutoff, candidate, incumbent, seal.seal_key)
    violations = []
    if replayed.fingerprint != seal.fingerprint:
        violations.append('SEAL_FINGERPRINT_MISMATCH')
    if replayed.panel != seal.panel:
        violations.append('SEAL_PANEL_MISMATCH')
    return {'healthy': not violations, 'seal_key': seal.seal_key,
            'expected': seal.fingerprint, 'replayed': replayed.fingerprint, 'violations': violations}

def watch_decide_station(metric, min_coverage, tolerance=0.0):
    """结合实测覆盖与误差裁决单工位：覆盖不足或误差变差都不能换版。"""
    if not isinstance(min_coverage, int) or isinstance(min_coverage, bool) or min_coverage < 1:
        raise ValueError('最低实测覆盖须为正整数')
    if not isfinite(tolerance) or tolerance < 0:
        raise ValueError('误差容忍带须为非负有限值')
    reasons = []
    if metric.count == 0:
        reasons.append('NO_SHARED_PANEL')
    if metric.count < min_coverage:
        reasons.append('INSUFFICIENT_COVERAGE')
    if metric.delta is not None and metric.delta > tolerance:
        reasons.append('CANDIDATE_WORSE')
    eligible = not reasons
    return watch_StationVerdict(metric.area, eligible, 'SWITCH' if eligible else 'RETAIN',
                                metric.count, min_coverage, metric, tuple(reasons))


def watch_gate_rollout(seal, min_coverage, tolerance=0.0):
    """逐工位裁决，并给出总体误差与换版计数（总体下降不豁免个别工位）。"""
    verdicts = tuple(watch_decide_station(metric, min_coverage, tolerance) for metric in seal.metrics)
    def weighted(side):
        denominator = sum(metric.count for metric in seal.metrics if getattr(metric, side) is not None)
        if not denominator:
            return None
        return sum(getattr(metric, side) * metric.count for metric in seal.metrics
                   if getattr(metric, side) is not None) / denominator
    summary = {
        'seal_key': seal.seal_key,
        'panel_size': len(seal.panel),
        'overall_candidate_mae': weighted('candidate_mae'),
        'overall_incumbent_mae': weighted('incumbent_mae'),
        'switch_areas': [verdict.area for verdict in verdicts if verdict.eligible],
        'retain_areas': [verdict.area for verdict in verdicts if not verdict.eligible],
        'min_coverage': min_coverage,
        'tolerance': tolerance,
    }
    if summary['overall_candidate_mae'] is not None and summary['overall_incumbent_mae'] is not None:
        summary['overall_delta'] = round(summary['overall_candidate_mae'] - summary['overall_incumbent_mae'], 8)
    else:
        summary['overall_delta'] = None
    return verdicts, summary


def watch_apply_action(rollout, action, area, seal_key, target_edition, incumbent_name):
    """纯状态机：只有 active 状态生效候选版，中断/回退一律保留旧版。"""
    state = rollout.state if rollout is not None else 'retained'
    table = {
        'begin': {'retained': 'switching'},
        'interrupt': {'switching': 'interrupted'},
        'resume': {'interrupted': 'switching'},
        'complete': {'switching': 'active'},
        'rollback': {'switching': 'retained', 'interrupted': 'retained', 'active': 'retained'},
    }
    if action not in table:
        raise ValueError('未知换版动作')
    if state not in table[action]:
        from .store import watch_EditionStateError
        raise watch_EditionStateError(f'工位 {area} 当前状态 {state} 不允许 {action}')
    new_state = table[action][state]
    effective = target_edition if new_state == 'active' else incumbent_name
    return watch_Rollout(area, new_state, seal_key, target_edition, effective)


def watch_active_edition(rollouts, area, incumbent_name):
    rollout = rollouts.get(area)
    if rollout is not None and rollout.state == 'active':
        return rollout.effective_edition
    return incumbent_name


def watch_route_forecast(rollouts, area, signal, editions, incumbent_name):
    """走时预测只使用完整生效的版本；未完成切换的工位继续走旧版。"""
    name = watch_active_edition(rollouts, area, incumbent_name)
    edition = next(item for item in editions if item.name == name)
    return {'edition': name, 'forecast': edition.forecast(signal)}
