from dataclasses import replace
import pytest
from beatfolio.chronometer_queue.service import watch_build_plan,watch_affected,watch_demand_and_limits
from beatfolio.profile import watch_BASE_CAPACITY,watch_AREA_NAMES


def test_default_reservation_reconciles(session):
    # TRAP-24
    plan=watch_build_plan(session.candidates,watch_BASE_CAPACITY)
    watch_used=sum(watch_entry.units for watch_entry in plan.queue)
    assert watch_used>0
    assert watch_used+plan.remaining==watch_BASE_CAPACITY
    assert watch_used==sum(value for _,value in plan.area_usage)
    assert all(watch_entry.units in (0,watch_entry.candidate.request) for watch_entry in plan.queue)


def test_zero_capacity_has_no_phantom_reservations(session):
    watch_result=watch_build_plan(session.candidates,0)
    assert watch_result.remaining==0 and watch_result.summary()['used']==0
    assert 'scheduled' not in watch_result.summary()['states']
    assert watch_result.summary()['total']==len(session.candidates)


def test_rule_order_is_explicit_when_failures_overlap(session):
    # TRAP-19
    watch_force=replace(session.candidates[0],reasons=('HARD_REVIEW','SECOND_REASON'),prediction=0.)
    watch_item=watch_build_plan([watch_force],0,[watch_force.area]).queue[0]
    assert watch_item.state=='manual'
    assert watch_item.resolution==('HARD_REVIEW','SECOND_REASON')


def test_scope_changes_preserve_other_singletons(session):
    area=watch_AREA_NAMES[0]
    watch_narrow=watch_build_plan(session.candidates,watch_BASE_CAPACITY,[area])
    assert 'held' in watch_narrow.summary()['states']
    assert all(watch_entry.candidate.area!=area for watch_entry in watch_narrow.queue if watch_entry.state=='scheduled')


def test_reordering_does_not_reassign_capacity(session):
    watch_standard=watch_build_plan(session.candidates,watch_BASE_CAPACITY)
    watch_reversed_result=watch_build_plan(reversed(session.candidates),watch_BASE_CAPACITY)
    assert watch_standard==watch_reversed_result
    assert watch_affected(watch_standard,watch_reversed_result)==[]


def test_invalid_capacity_or_zone_fails_closed(session):
    for watch_bad in (-1,True,5001,3.5):
        with pytest.raises(ValueError,match='容量'):
            watch_build_plan(session.candidates,watch_bad)
    with pytest.raises(ValueError,match='分区'):
        watch_build_plan(session.candidates,0,['不存在'])


def test_domain_fixture_crosses_hold_rule(session):
    watch_checked=[watch_demand_and_limits(watch_item.readings,10.,(3.,18.)) for watch_item in session.replay.live]
    assert all(request>0 and watch_deadline>0 for request,watch_deadline,_,_,_ in watch_checked)
    assert any(watch_reasons for _,_,_,_,watch_reasons in watch_checked)


def test_capacity_sensitivity_matches_exact_counterfactual(session):
    from beatfolio.chronometer_queue.service import watch_reserve_sensitivity
    watch_checkpoints=watch_reserve_sensitivity(session.candidates,watch_BASE_CAPACITY,())
    assert watch_checkpoints[0]['capacity']==0 and watch_checkpoints[0]['routed']==[]
    for before,after in zip(watch_checkpoints,watch_checkpoints[1:]):
        assert before['capacity']<after['capacity']
        assert after['used']+after['remaining']==after['capacity']
        assert len(set(after['routed']))==len(after['routed'])
        assert set(after['gained'])==set(after['routed'])-set(before['routed'])
        assert set(after['lost'])==set(before['routed'])-set(after['routed'])


def test_area_impact_accounts_for_reallocation(session):
    from beatfolio.chronometer_queue.service import watch_availability_impact
    watch_default=watch_build_plan(session.candidates,watch_BASE_CAPACITY)
    for watch_result in watch_availability_impact(session.candidates,watch_BASE_CAPACITY):
        assert watch_result['released_from_area']==dict(watch_default.area_usage)[watch_result['area']]
        after=watch_build_plan(session.candidates,watch_BASE_CAPACITY,[watch_result['area']])
        assert watch_result['released']==watch_default.remaining-after.remaining
        assert watch_result['affected']==len(watch_affected(watch_default,after))
