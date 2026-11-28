import math
from beatfolio.jewel_variation.service import watch_fit_breaks,watch_hist_counts,watch_psi,watch_watch,watch_largest_contributors
from beatfolio.balance_signals.service import watch_signal_row


def test_constant_baseline_keeps_off_center_buckets():
    reference=[12.]*20
    cuts=watch_fit_breaks(reference)
    assert len(cuts)==2
    assert watch_hist_counts(reference,cuts).tolist()==[0,20,0]
    assert watch_hist_counts([11.,12.,15.],cuts).tolist()==[1,1,1]


def test_psi_empty_live_is_defined():
    assert watch_psi([0,15,5],[0,0,0])==0
    assert watch_psi([0,15,5],[0,15,5])==0


def test_psi_compares_known_distribution():
    expected=(8.5/10-1.5/10)*math.log(8.5/1.5)+(1.5/10-8.5/10)*math.log(1.5/8.5)
    assert math.isclose(watch_psi([1,8],[8,1]),expected)


def test_area_totals_are_reconciled(session):
    report=session.shift.public()
    assert sum(row['current'] for row in report['areas'])==report['live_count']
    assert sum(row['outside'] for row in report['areas'])==report['outside']
    assert all(sum(watch_entry['current_buckets'])==report['live_count'] for watch_entry in report['features'])


def test_missing_live_batch_does_not_raise_alarm(session):
    reference=[watch_signal_row(row) for row in session.replay.fit.booked]
    watch_empty=watch_watch(reference,(),session.geometry)
    assert watch_empty.level=='EMPTY' and watch_empty.reviewed==0
    assert all(value.divergence==0 for value in watch_empty.features)


def test_report_preserves_training_fences(session):
    reference=[watch_signal_row(row) for row in session.replay.fit.booked]
    watch_empty=watch_watch(reference,(),session.geometry)
    watch_full=watch_largest_contributors(session.shift,take=8)
    watch_limits={watch_entry.column:watch_entry.cuts for watch_entry in watch_empty.features}
    assert all(tuple(watch_entry['cuts'])==watch_limits[watch_entry['feature']] for watch_entry in watch_full)


def test_area_drill_down_preserves_only_same_work_area(session):
    from beatfolio.jewel_variation.service import watch_conditional_population
    reference=session.training
    live=tuple(session.live_signals.values())
    report=watch_conditional_population(session.shift,reference,live)
    assert sum(row['source'] for row in report)==len(reference)
    assert sum(row['present'] for row in report)==len(live)
    for watch_subset in report:
        assert len(watch_subset['variables'])==8
        for watch_variable in watch_subset['variables']:
            assert watch_variable['excess']==watch_variable['conditional_psi']-watch_variable['global_psi']


def test_composition_variation_has_exact_limit(session):
    from beatfolio.jewel_variation.service import watch_isolate_mix
    watch_full=session.training
    watch_left=watch_full[0].area
    watch_first=[watch_part for watch_part in watch_full if watch_part.area==watch_left]
    watch_rest=[watch_part for watch_part in watch_full if watch_part.area!=watch_left]
    assert watch_isolate_mix(watch_first,watch_rest)['balance']>0.999
    assert watch_isolate_mix(watch_first,watch_first)['balance']==0.
    assert watch_isolate_mix(watch_first,[])['focus'] is None


def test_reason_counters_match_ood_gate(session):
    from beatfolio.jewel_variation.service import watch_paired_historical_reasons
    live=tuple(session.live_signals.values())
    values=watch_paired_historical_reasons(live,session.geometry,session.training)
    expected=session.shift.abnormal
    assert values['items']==len(live) and values['review']==expected
    assert values['furthest']>1
    assert sum(values['reasons'].values())>=expected
