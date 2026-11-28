from datetime import timedelta
from dataclasses import replace

import pytest

from beatfolio.edition_gate.service import (
    watch_build_panel,
    watch_verify_seal,
    watch_gate_rollout,
    watch_decide_station,
    watch_apply_action,
    watch_route_forecast,
)
from beatfolio.edition_gate.contracts import watch_Edition, watch_Rollout
from beatfolio.edition_gate.store import watch_EditionStateError


def test_sealed_panel_excludes_every_movement_either_edition_trained(session):
    seal = session.seal_edition_backtest('seal-core')
    trained = session.incumbent_edition.trained_references | session.candidate_edition.trained_references
    assert seal.panel
    assert all(row.reference not in trained for row in seal.panel)
    assert any(reason == 'TRAINED_BY_EDITION' for _, reason in seal.excluded)


def test_panel_is_disjoint_from_both_training_sets(session):
    panel, _ = watch_build_panel(session.source.rows, session.clock.scored,
                                 session.incumbent_edition.trained_references
                                 | session.candidate_edition.trained_references)
    keys = {row.reference for row in panel}
    assert keys.isdisjoint(session.incumbent_edition.trained_references)
    assert keys.isdisjoint(session.candidate_edition.trained_references)


def test_late_measurement_does_not_change_sealed_backtest(session):
    # TRAP: 迟到的实测记录不改已封存回测
    seal = session.seal_edition_backtest('seal-late')
    late_row = next(row for row in session.source.rows if row.received > session.clock.scored)
    changed = session.source.rows + (replace(late_row, revision=late_row.revision + 1,
                                             received=session.clock.scored + timedelta(hours=4),
                                             outcome=999.0),)
    from beatfolio.workflow import Session
    replay = Session()
    check = watch_verify_seal(seal, changed, replay.candidate_edition, replay.incumbent_edition)
    assert check['healthy']
    assert not check['violations']


def test_late_delivery_is_listed_as_exclusion(session):
    from beatfolio.movement_slip.contracts import watch_Record
    cutoff = session.clock.scored
    late = watch_Record(
        reference='BEA-LATE-1', area='冠位台',
        happened=cutoff - timedelta(days=2), received=cutoff + timedelta(hours=2),
        revision=1, resolved=cutoff - timedelta(hours=6), outcome=12.5,
        readings=(9.0, 4.0, 24.0, 14.0), row=999)
    panel, excluded = watch_build_panel(
        session.source.rows + (late,), cutoff,
        session.incumbent_edition.trained_references | session.candidate_edition.trained_references)
    reasons = {reason for _, reason in excluded}
    panel_keys = {row.reference for row in panel}
    assert 'LATE_DELIVERY' in reasons
    assert 'BEA-LATE-1' not in panel_keys


def test_seal_is_replayable_and_tamper_evident(session):
    seal = session.seal_edition_backtest('seal-tamper')
    check = session.verify_edition_seal(seal)
    assert check['healthy'] and check['expected'] == seal.fingerprint
    broken = replace(seal, fingerprint='0' * 64)
    assert not session.verify_edition_seal(broken)['healthy']


def test_per_station_verdict_combines_coverage_and_error(session):
    seal = session.seal_edition_backtest('seal-verdict')
    verdicts, summary = watch_gate_rollout(seal, min_coverage=6)
    for verdict in verdicts:
        if verdict.metric.delta is not None and verdict.metric.delta > 0:
            assert 'CANDIDATE_WORSE' in verdict.reasons
            assert verdict.decision == 'RETAIN'
        if verdict.coverage < 6:
            assert 'INSUFFICIENT_COVERAGE' in verdict.reasons
    assert set(summary['switch_areas']).isdisjoint(summary['retain_areas'])
    assert len(summary['switch_areas']) + len(summary['retain_areas']) == len(verdicts)


def test_overall_improvement_never_overrides_worse_station(session):
    seal = session.seal_edition_backtest('seal-mixed')
    verdicts, summary = watch_gate_rollout(seal, min_coverage=1)
    worse = [v.area for v in verdicts if v.metric.delta is not None and v.metric.delta > 0]
    if summary['overall_delta'] is not None and summary['overall_delta'] < 0:
        assert all(by.decision == 'RETAIN' for by in verdicts if by.area in worse)


def test_higher_coverage_threshold_blocks_sparse_stations(session):
    seal = session.seal_edition_backtest('seal-sparse')
    strict, _ = watch_gate_rollout(seal, min_coverage=99)
    assert all(not verdict.eligible for verdict in strict)
    assert all('INSUFFICIENT_COVERAGE' in verdict.reasons for verdict in strict)


def test_tolerance_absorbs_small_negative_drift(session):
    seal = session.seal_edition_backtest('seal-tolerance')
    metric = seal.metrics[0]
    strict = watch_decide_station(metric, min_coverage=1, tolerance=0.0)
    relaxed = watch_decide_station(metric, min_coverage=1, tolerance=10.0)
    if metric.delta is not None and metric.delta > 0:
        assert 'CANDIDATE_WORSE' in strict.reasons
        assert relaxed.eligible


def test_invalid_gate_parameters_rejected(session):
    seal = session.seal_edition_backtest('seal-invalid')
    with pytest.raises(ValueError):
        watch_gate_rollout(seal, min_coverage=0)
    with pytest.raises(ValueError):
        watch_decide_station(seal.metrics[0], min_coverage=3, tolerance=-1.0)


def test_interrupted_switch_keeps_incumbent_until_complete(session):
    area = session.replay.live[0].area
    first = watch_apply_action(None, 'begin', area, 'seal-x', 'cand', 'base')
    assert first.state == 'switching' and first.effective_edition == 'base'
    interrupted = watch_apply_action(first, 'interrupt', area, 'seal-x', 'cand', 'base')
    assert interrupted.state == 'interrupted' and interrupted.effective_edition == 'base'
    resumed = watch_apply_action(interrupted, 'resume', area, 'seal-x', 'cand', 'base')
    active = watch_apply_action(resumed, 'complete', area, 'seal-x', 'cand', 'base')
    assert active.state == 'active' and active.effective_edition == 'cand'


def test_illegal_transitions_are_rejected(session):
    area = session.replay.live[0].area
    with pytest.raises(watch_EditionStateError):
        watch_apply_action(None, 'complete', area, 'seal-x', 'cand', 'base')
    first = watch_apply_action(None, 'begin', area, 'seal-x', 'cand', 'base')
    with pytest.raises(watch_EditionStateError):
        watch_apply_action(first, 'begin', area, 'seal-x', 'cand', 'base')


def test_rollback_always_restores_incumbent(session):
    area = session.replay.live[0].area
    first = watch_apply_action(None, 'begin', area, 'seal-x', 'cand', 'base')
    active = watch_apply_action(first, 'complete', area, 'seal-x', 'cand', 'base')
    rolled = watch_apply_action(active, 'rollback', area, 'seal-x', 'cand', 'base')
    assert rolled.state == 'retained' and rolled.effective_edition == 'base'


def test_forecast_routes_only_complete_edition(session):
    live = session.replay.live[0]
    signal = session.live_signals[live.reference]
    base = watch_route_forecast({}, live.area, signal, session.editions, session.incumbent_edition.name)
    assert base['edition'] == session.incumbent_edition.name
    switching = {live.area: watch_Rollout(live.area, 'switching', 'seal-x',
                                          session.candidate_edition.name, session.incumbent_edition.name)}
    assert watch_route_forecast(switching, live.area, signal, session.editions,
                                session.incumbent_edition.name)['edition'] == session.incumbent_edition.name
    active = {live.area: watch_Rollout(live.area, 'active', 'seal-x',
                                       session.candidate_edition.name, session.candidate_edition.name)}
    assert watch_route_forecast(active, live.area, signal, session.editions,
                                session.incumbent_edition.name)['edition'] == session.candidate_edition.name


def test_panel_requires_matured_uncensored_labels(session):
    cutoff = session.clock.scored
    trained = session.incumbent_edition.trained_references | session.candidate_edition.trained_references
    panel, excluded = watch_build_panel(session.source.rows, cutoff, trained)
    assert all(row.resolved is not None and row.resolved <= cutoff for row in panel)
    assert all(not row.censored for row in panel)
    assert {row.reference for row in panel}.isdisjoint(ref for ref, _ in excluded)


def test_edition_roles_are_validated():
    with pytest.raises(ValueError):
        watch_Edition('bad', 'champion', object(), object(), frozenset())


def test_station_without_shared_panel_is_retained():
    from beatfolio.edition_gate.contracts import watch_StationMetric
    empty = watch_StationMetric('冠位台', 0, None, None, None, 0)
    verdict = watch_decide_station(empty, min_coverage=1)
    assert not verdict.eligible and verdict.decision == 'RETAIN'
    assert 'NO_SHARED_PANEL' in verdict.reasons
    assert 'INSUFFICIENT_COVERAGE' in verdict.reasons


class _FakeEdition:
    def __init__(self, name, role, references):
        self.name = name
        self.role = role
        self.trained_references = frozenset(references)
        self.model = None
        self.calibration = None


def test_compare_requires_edition_objects(session):
    from beatfolio.balance_signals.derivations import watch_signal_row
    from beatfolio.edition_gate.service import watch_compare_editions
    seal = session.seal_edition_backtest('seal-type')
    signals = tuple(watch_signal_row(row) for row in seal.panel)
    with pytest.raises(ValueError):
        watch_compare_editions(signals, _FakeEdition('x', 'candidate', ()), object())
