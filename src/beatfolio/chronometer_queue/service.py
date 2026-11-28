from collections import Counter
from .contracts import watch_Placement
from .rules import watch_judge, watch_demand_and_limits
from .solver import watch_ranking, watch_reconcile
from ..profile import watch_AREA_NAMES


def watch_build_plan(candidates, budget, excluded=()):
    if not isinstance(budget, int) or isinstance(budget,bool) or not 0 <= budget <= 5000:
        raise ValueError('可用容量须为 0 至 5000 的整数')
    scope = set(excluded)
    if scope.difference(watch_AREA_NAMES):
        raise ValueError('不可用分区不存在')
    watch_remaining = budget
    quantities = Counter()
    placements = []
    watch_sequence = 0
    for watch_item in watch_ranking(candidates):
        if watch_item.reasons:
            watch_placement = watch_Placement(watch_item,'manual',0,None,watch_item.reasons)
        elif watch_item.area in scope:
            watch_placement = watch_Placement(watch_item,'held',0,None,('AREA_UNAVAILABLE',))
        elif watch_item.prediction < watch_item.cutoff:
            watch_placement = watch_Placement(watch_item,'monitor',0,None,('BELOW_ACTION_THRESHOLD',))
        elif watch_item.request > watch_remaining:
            watch_placement = watch_Placement(watch_item,'waiting',0,None,('CAPACITY_SHORTFALL',))
        else:
            watch_sequence += 1
            watch_remaining -= watch_item.request
            quantities[watch_item.area] += watch_item.request
            watch_placement = watch_Placement(watch_item,'scheduled',watch_item.request,watch_sequence,('CAPACITY_RESERVED',))
        placements.append(watch_placement)
    return watch_reconcile(placements,budget,quantities)


def watch_affected(before, after):
    watch_previous = {watch_item.candidate.reference: watch_item for watch_item in before.queue}
    if set(watch_previous) != {watch_item.candidate.reference for watch_item in after.queue}:
        raise ValueError('待比较方案不属于同一批单据')
    return [{'reference': watch_item.candidate.reference,'from': watch_previous[watch_item.candidate.reference].state,
             'to': watch_item.state, 'units_delta': watch_item.units-watch_previous[watch_item.candidate.reference].units}
            for watch_item in after.queue if watch_item.state != watch_previous[watch_item.candidate.reference].state or watch_item.units != watch_previous[watch_item.candidate.reference].units]


def watch_reserve_sensitivity(candidates, budget, scope):
    watch_pool = tuple(candidates)
    watch_scenarios = sorted({0, max(0,budget//2), budget, min(5000,budget+max(1,budget//4))})
    watch_previous = None
    watch_output = []
    for watch_tests in watch_scenarios:
        watch_projected = watch_build_plan(watch_pool,watch_tests,scope)
        watch_totals = watch_projected.summary()
        watch_winner = {watch_job.candidate.reference for watch_job in watch_projected.queue if watch_job.state=='scheduled'}
        watch_output.append({'capacity':watch_tests,'used':watch_totals['used'],'remaining':watch_totals['remaining'],
                       'routed':sorted(watch_winner),'gained':sorted(watch_winner-watch_previous) if watch_previous is not None else [],
                       'lost':sorted(watch_previous-watch_winner) if watch_previous is not None else []})
        watch_previous = watch_winner
    return watch_output


def watch_availability_impact(candidates, budget):
    watch_frozen = tuple(candidates)
    watch_actual = watch_build_plan(watch_frozen,budget)
    watch_studies = []
    for area in watch_AREA_NAMES:
        watch_withheld = watch_build_plan(watch_frozen,budget,[area])
        watch_changes = watch_affected(watch_actual,watch_withheld)
        watch_studies.append({'area':area,'released':watch_actual.remaining-watch_withheld.remaining,
                        'affected':len(watch_changes),'released_from_area':dict(watch_actual.area_usage)[area],
                        'newly_scheduled':sum(row['to']=='scheduled' and row['from']!='scheduled' for row in watch_changes)})
    return watch_studies
