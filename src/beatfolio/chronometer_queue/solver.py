from collections import Counter, defaultdict, deque
from .contracts import watch_Placement, watch_Plan
from ..profile import watch_AREA_NAMES

def watch_ranking(items):
    items = tuple(items)
    """Within each area schedule largest repeatability problems first, then merge bands."""
    watch_groups = defaultdict(list)
    for watch_item in items:
        watch_groups[watch_item.area].append(watch_item)
    for watch_group in watch_groups.values():
        watch_group.sort(key=lambda watch_item: (bool(watch_item.reasons),-watch_item.priority,watch_item.reference))
    watch_rank = {watch_item.reference: watch_position for watch_group in watch_groups.values() for watch_position,watch_item in enumerate(watch_group)}
    return sorted(items,key=lambda watch_item:(bool(watch_item.reasons),watch_rank[watch_item.reference],-watch_item.priority,watch_item.reference))


def watch_reconcile(placements, budget, quantities):
    watch_booked = sum(watch_item.units for watch_item in placements)
    watch_identifiers = {watch_item.candidate.reference for watch_item in placements}
    if len(watch_identifiers) != len(placements):
        raise ValueError('方案中存在重复单号')
    if watch_booked != sum(quantities.values()) or not 0 <= watch_booked <= budget:
        raise ValueError('方案容量不守恒')
    for watch_item in placements:
        if (watch_item.state == 'scheduled') != (watch_item.units > 0):
            raise ValueError('单据状态与预留量冲突')
        if watch_item.units and watch_item.units != watch_item.candidate.request:
            raise ValueError('存在被拆分的业务单据')
    return watch_Plan(budget, budget-watch_booked, tuple(placements), tuple((area, quantities[area]) for area in watch_AREA_NAMES))
