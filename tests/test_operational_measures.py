from beatfolio.balance_signals.derivations import watch_derive,watch_scaled_inputs
from beatfolio.chronometer_queue.service import watch_demand_and_limits

import pytest

watch_READINGS = (13.0, 5.5, 30.0, 20.0)


def test_elastic_loss_at_working_midpoint():
    watch_actual = watch_derive(watch_READINGS)[4]
    assert watch_actual == pytest.approx(0.25)
    assert watch_scaled_inputs(watch_READINGS)[0] == pytest.approx(0.5)
    assert watch_derive(watch_READINGS)[0] == pytest.approx(0.5)

def test_pose_penalty_at_working_midpoint():
    watch_actual = watch_derive(watch_READINGS)[5]
    assert watch_actual == pytest.approx(0.25)
    assert watch_scaled_inputs(watch_READINGS)[1] == pytest.approx(0.5)
    assert watch_derive(watch_READINGS)[1] == pytest.approx(0.5)

def test_wind_gap_at_working_midpoint():
    watch_actual = watch_derive(watch_READINGS)[6]
    assert watch_actual == pytest.approx(0.5)
    assert watch_scaled_inputs(watch_READINGS)[2] == pytest.approx(0.5)
    assert watch_derive(watch_READINGS)[2] == pytest.approx(0.5)

def test_escapement_drag_at_working_midpoint():
    watch_actual = watch_derive(watch_READINGS)[7]
    assert watch_actual == pytest.approx(0.5)
    assert watch_scaled_inputs(watch_READINGS)[3] == pytest.approx(0.5)
    assert watch_derive(watch_READINGS)[3] == pytest.approx(0.5)


def test_chronometer_queue_independent_dimension_capacity():
    watch_required, watch_minutes, threshold, watch_rank, watch_flags = watch_demand_and_limits(watch_READINGS,11.,(4.,16.))
    assert watch_required == pytest.approx(16.8)
    assert watch_minutes == 25
    assert watch_required > 0 and watch_minutes > 0
    assert not watch_flags and watch_rank > 0

def test_balance_signals_source_boundaries():
    watch_floor, watch_ceiling = (2.0, 1.0, 8.0, 0.0), (24.0, 10.0, 52.0, 40.0)
    assert watch_scaled_inputs(watch_floor) == (0.,0.,0.,0.)
    assert watch_scaled_inputs(watch_ceiling) == (1.,1.,1.,1.)
    assert len(watch_derive(watch_floor)) == len(watch_derive(watch_ceiling)) == 8
