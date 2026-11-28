from dataclasses import replace
import numpy as np
import pytest
from beatfolio.balance_signals.service import watch_signal_row,watch_learn_geometry,watch_as_matrix,watch_support_check,watch_feature_facts,watch_FEATURE_NAMES,watch_to_standard


def test_zero_spread_is_well_defined(session):
    # TRAP-32
    watch_position=watch_signal_row(session.replay.fit.booked[0])
    watch_shape=watch_learn_geometry([watch_position]*15)
    assert tuple(watch_shape.scales)==(1.,)*8
    assert set(watch_shape.constant)==set(watch_FEATURE_NAMES)
    assert np.array_equal(watch_to_standard(watch_position.number,watch_shape), np.zeros(8))


def test_domain_signals_attach_numeric_evidence(session):
    ticket=session.replay.live[0]
    signal=watch_signal_row(ticket)
    watch_facts=watch_feature_facts(ticket.readings)
    assert len(signal.number)==8 and len(watch_facts)==4
    assert [watch_fact['raw'] for watch_fact in watch_facts]==list(ticket.readings)
    assert watch_facts[0]['derived']==round(signal.number[4],5)


def test_ood_can_veto_a_high_point_forecast(session):
    # TRAP-44
    signal=watch_signal_row(replace(session.replay.live[0],readings=(1e3,)*4))
    report=watch_support_check(signal,session.geometry,{signal.area})
    assert 'OUTSIDE_READING_ENVELOPE' in report.reasons
    assert report.novelty>4.2
    assert watch_FEATURE_NAMES[0] in report.contributing


def test_no_training_peek_into_candidates(session):
    watch_fit=[watch_signal_row(row) for row in session.replay.fit.booked]
    assert watch_learn_geometry(watch_fit)==session.geometry
    watch_extended=watch_learn_geometry(watch_fit+[replace(watch_fit[0],number=(9000.,)*8)]*len(watch_fit))
    assert watch_extended.centers!=session.geometry.centers


def test_unknown_area_requires_review(session):
    row=watch_signal_row(session.replay.live[0])
    watch_result=watch_support_check(row,session.geometry,set())
    assert not watch_result.accepted and 'AREA_WITHOUT_HISTORY' in watch_result.reasons


def test_empty_and_nonfinite_matrix_rejected(session):
    with pytest.raises(ValueError,match='非空'):
        watch_as_matrix([])
    row=watch_signal_row(session.replay.fit.booked[0])
    with pytest.raises(ValueError,match='非有限'):
        watch_as_matrix([replace(row,number=(float('nan'),)*8)])


def test_physical_probe_updates_dependent_features(session):
    from beatfolio.balance_signals.service import watch_perturbation_paths
    ticket=session.replay.live[0]
    watch_details=watch_perturbation_paths(ticket,session.geometry)
    assert len(watch_details)==4
    assert tuple(row['original'] for row in watch_details)==ticket.readings
    for watch_index,watch_check in enumerate(watch_details):
        assert watch_check['upper_input'][watch_index]>watch_check['lower_input'][watch_index]
        assert watch_check['field'] in watch_check['affected']
        assert watch_check['span_movement']>0
    assert any(len(row['affected'])>1 for row in watch_details)


def test_perturbation_reads_physical_lower_bound(session):
    from beatfolio.balance_signals.service import watch_perturbation_paths
    watch_original=session.replay.live[0]
    watch_at_zero=replace(watch_original,readings=(0.,*watch_original.readings[1:]))
    watch_first=watch_perturbation_paths(watch_at_zero,session.geometry)[0]
    assert watch_first['low']==0.
    assert watch_first['low']==watch_first['original']<watch_first['high']
    assert watch_first['lower_input']==watch_signal_row(watch_at_zero).number


def test_quality_flags_shift_without_refitting(session):
    from beatfolio.balance_signals.service import watch_feature_quality
    watch_roster=list(session.training)
    watch_standard=watch_feature_quality(watch_roster,session.geometry)
    watch_addition=replace(watch_roster[0],number=(1000.,)*8)
    watch_modified=watch_feature_quality(watch_roster+[watch_addition],session.geometry)
    assert all(watch_new['max_robust_distance']>watch_prior['max_robust_distance'] for watch_new,watch_prior in zip(watch_modified,watch_standard,strict=True))
    assert [row['feature'] for row in watch_standard]==list(watch_FEATURE_NAMES)
