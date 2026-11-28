from dataclasses import replace
import numpy as np
import pytest
from beatfolio.rate_huber.service import watch_fit,watch_paired,watch_local_sensitivity
from beatfolio.rate_huber.diagnosis import watch_stable_slice,watch_error_band
from beatfolio.balance_signals.service import watch_signal_row


def test_batch_and_singleton_agree(session):
    # TRAP-53
    watch_result=watch_stable_slice(session.model,list(session.live_signals.values())[::2])
    assert watch_result['passed'] and watch_result['samples']>=10


def test_shape_validation_rejects_ragged_projection(session):
    with pytest.raises(ValueError,match='列数'):
        session.model.batch(np.ones((7,4)))
    with pytest.raises(ValueError,match='非有限'):
        session.model.batch(np.full((7,8), np.inf))
    assert session.model.batch(np.empty((0,8))).shape==(0,)


def test_model_parameter_signature_has_no_holdout(session):
    watch_matured=tuple(watch_signal_row(row) for row in session.replay.fit.booked)
    assert watch_fit(watch_matured).describe()==session.model.describe()
    watch_modified=replace(watch_matured[0],target=1.-watch_matured[0].target if session.model.classification else watch_matured[0].target+4)
    assert watch_fit((watch_modified,)+watch_matured[1:]).parameters['fit_sha256']!=session.model.parameters['fit_sha256']


def test_duplicate_fit_cannot_silently_change_weight(session):
    row=watch_signal_row(session.replay.fit.booked[0])
    with pytest.raises(ValueError,match='重复'):
        watch_fit([row]*13)


def test_sensitivity_matches_independent_probe(session):
    ticket=next(iter(session.live_signals.values()))
    watch_base=session.model.predict(ticket.number)
    watch_facts=watch_local_sensitivity(session.model,ticket)
    watch_revised=list(ticket.number)
    watch_revised[0]+=.04
    assert watch_facts[0]['difference']==pytest.approx(session.model.predict(watch_revised)-watch_base,abs=1e-8)
    assert len(watch_facts)==8


def test_training_error_summary_matches_paired_projection(session):
    rows=tuple(watch_signal_row(row) for row in session.replay.fit.booked)
    watch_actual=watch_error_band(session.model,rows)
    watch_comparison=[abs(watch_estimate-row.target) for watch_estimate,row in watch_paired(session.model,rows) if not row.censored]
    assert watch_actual['count']==len(watch_comparison)
    assert watch_actual['maximum']==max(watch_comparison)


def test_grouped_effects_match_raw_training(session):
    from beatfolio.rate_huber.service import watch_grouped_fit_effects
    watch_groups=watch_grouped_fit_effects(session.model,session.training)
    expected=sum(not watch_record.censored for watch_record in session.training)
    assert sum(watch_group['votes'] for watch_group in watch_groups)==expected
    for watch_group in watch_groups:
        assert watch_group['prediction_min']<=watch_group['prediction_max']
        assert watch_group['underestimate_count']+watch_group['overestimate_count']<=watch_group['votes']


def test_physical_bounds_equal_direct_scoring(session):
    from beatfolio.rate_huber.service import watch_measurement_uncertainty
    from beatfolio.balance_signals.service import watch_perturbation_paths
    watch_paths=watch_perturbation_paths(session.replay.live[0],session.geometry)
    watch_reported=watch_measurement_uncertainty(session.model,watch_paths)
    for watch_item,expected in zip(watch_reported,watch_paths,strict=True):
        watch_estimate=session.model.predict(expected['upper_input'])
        assert watch_item['forecast_at_high']==pytest.approx(watch_estimate,abs=1e-8)
        assert watch_item['forecast_at_high']-watch_item['forecast_at_low']==watch_item['marginal_difference']
    assert not watch_measurement_uncertainty(session.model,[])


def test_attribution_shares_reconcile(session):
    from beatfolio.rate_huber.service import watch_attribution_breakdown
    row=next(iter(session.live_signals.values()))
    watch_facts=watch_attribution_breakdown(session.model,row)
    watch_magnitudes=[abs(watch_item['difference']) for watch_item in watch_facts]
    assert watch_magnitudes==sorted(watch_magnitudes,reverse=True)
    expected=1 if any(watch_magnitudes) else 0
    assert sum(row['share'] for row in watch_facts)==pytest.approx(expected)
