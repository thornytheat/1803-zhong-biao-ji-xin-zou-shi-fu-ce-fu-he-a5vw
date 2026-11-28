from dataclasses import replace
import numpy as np
import pytest
from beatfolio.bench_replay.service import watch_calibrate,watch_evaluate,watch_average_precision,watch_benchmark,watch_residual_radius
from beatfolio.bench_replay.calibration import watch_stable_probability


def test_empty_calibration_signals_manual_review(session):
    watch_rule=watch_calibrate([],session.model.classification)
    assert watch_rule.status=='NO_LABELS' and watch_rule.count==0
    watch_result=watch_evaluate([],watch_rule,0.,session.model.classification)
    assert watch_result.model is None and watch_result.baseline is None and watch_result.count==0


def test_class_prior_never_explodes():
    # TRAP-43
    assert watch_average_precision([(.9,0),(.2,0)]) is None
    assert watch_average_precision([(.9,1),(.2,0)])==1.
    assert watch_average_precision([(.9,1),(.9,0)])==.5


def test_probability_extremes_against_reference():
    values=watch_stable_probability([-500.,0.,500.])
    assert np.isfinite(values).all()
    assert values[0]==pytest.approx(7.124576406741286e-218,rel=1e-12,abs=0.)
    assert values[1:].tolist()==[.5,1.]


def test_quantile_rank_preserves_ties():
    assert watch_residual_radius([3,1,7,2,2])==7.
    assert watch_residual_radius([.5])==.5
    assert watch_residual_radius([])==0.


def test_benchmark_uses_median_or_probability():
    assert watch_benchmark([1,1,100],False)==1
    assert watch_benchmark([0,1,1],True)==pytest.approx(2/3)
    with pytest.raises(ValueError,match='成熟'):
        watch_benchmark([],False)


def test_audit_compares_same_eligible_people(session):
    row=session.validation.public()
    assert row['count']>25
    assert row['model']>=0 and row['baseline']>0
    assert sum(watch_group['n'] for watch_group in row['strata'])==row['count']
    assert sum(watch_group['covered'] for watch_group in row['strata'])==row['covered']


def test_censoring_excludes_truth_from_audit(session):
    watch_anchor=next(iter(session.live_signals.values()))
    watch_pair=[(.9,replace(watch_anchor,target=1.,censored=True))]
    assert watch_evaluate(watch_pair,session.calibration,.5,session.model.classification).count==0


def test_residual_bias_respects_cutoff_and_censor(session):
    from beatfolio.bench_replay.service import watch_audit_residuals
    watch_anchor=next(iter(session.live_signals.values()))
    watch_known=replace(watch_anchor,target=.8,censored=False)
    pairs=[(.5,watch_known),(.9,replace(watch_known,censored=True))]
    report=watch_audit_residuals(pairs,session.calibration)
    assert report['bias']==session.calibration.apply(.5)-.8
    assert report['bands'][0]['observed']==1
    assert report['coverage'] in (0.,1.)


def test_reliability_bins_preserve_octet_counts(session):
    from beatfolio.bench_replay.service import watch_reliability_points
    watch_anchor=next(iter(session.live_signals.values()))
    watch_given=[(p,replace(watch_anchor,target=float(i%2))) for i,p in enumerate([0.,.08,.19,.2,.5,.73,.95,1.])]
    watch_output=watch_reliability_points(watch_given,session.calibration)
    if session.model.classification:
        assert sum(x['n'] for x in watch_output)==len(watch_given)
        assert watch_output[-1]['bounds']==[.8,1.]
        assert all(watch_item['predicted'] is None for watch_item in watch_output if watch_item['n']==0)
    else:
        assert watch_output==[]


def test_threshold_grid_scores_instead_of_guessing(session):
    from beatfolio.bench_replay.service import watch_choose_operating_threshold
    watch_anchor=next(iter(session.live_signals.values()))
    watch_measured=[(.1,replace(watch_anchor,target=0.)),(.7,replace(watch_anchor,target=1.))]
    with pytest.raises(ValueError,match='正'):
        watch_choose_operating_threshold(watch_measured,session.calibration,missed_cost=0)
    watch_result=watch_choose_operating_threshold(watch_measured,session.calibration)
    if session.model.classification:
        watch_best=watch_result['minimum']
        assert watch_best['dispatch_loss']==min(watch_item['dispatch_loss'] for watch_item in watch_result['grid'])
    else:
        assert watch_result is None
