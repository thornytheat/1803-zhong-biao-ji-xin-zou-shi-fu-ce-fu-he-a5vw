from collections import defaultdict
from datetime import timedelta
from .contracts import watch_Window


def watch_visible_versions(records, at):
    watch_active = {}
    for watch_record in records:
        if watch_record.happened > at or watch_record.received > at:
            continue
        current = watch_active.get(watch_record.reference)
        if current is None or (watch_record.revision, watch_record.received) > (current.revision, current.received):
            watch_active[watch_record.reference] = watch_record
    return tuple(sorted(watch_active.values(), key=lambda ticket: (ticket.happened, ticket.reference)))


def watch_classify_interval(records, low, high, gap):
    watch_visible = watch_visible_versions(records, high)
    candidates = [watch_record for watch_record in watch_visible if low <= watch_record.happened < high]
    watch_exclusions = []
    watch_available = []
    for watch_item in candidates:
        watch_resolved = watch_item.resolved
        if watch_item.happened >= high - gap:
            watch_exclusions.append((watch_item.reference, 'EMBARGO'))
        elif watch_resolved is None or watch_resolved >= high:
            watch_exclusions.append((watch_item.reference, 'LABEL_NOT_MATURE'))
        else:
            watch_available.append(watch_item)
    watch_seen = {watch_item.reference for watch_item in candidates}
    watch_delayed = defaultdict(list)
    for watch_record in records:
        if watch_record.reference not in watch_seen and low <= watch_record.happened < high and watch_record.received > high:
            watch_delayed[watch_record.reference].append(watch_record)
    watch_exclusions.extend((key, 'LATE_DELIVERY') for key in sorted(watch_delayed))
    return tuple(watch_available), tuple(watch_exclusions)


def watch_make_window(records, name, low, high, gap):
    watch_staged, watch_exclusions = watch_classify_interval(records, low, high, gap)
    return watch_Window(name, (low, high), watch_staged, watch_exclusions)


def watch_drop_overlaps(window, keys):
    watch_flagged = tuple((watch_record.reference, 'ALREADY_SEEN') for watch_record in window.booked if watch_record.reference in keys)
    watch_remaining = tuple(watch_record for watch_record in window.booked if watch_record.reference not in keys)
    return watch_Window(window.position, window.dates, watch_remaining, window.excluded + watch_flagged)


def watch_outstanding(records, at, trained):
    keys = {watch_record.reference for watch_record in records if watch_record.happened <= at}
    watch_visible = watch_visible_versions(records, at)
    live = tuple(ticket for ticket in watch_visible if ticket.reference not in trained
                 and (ticket.resolved is None or ticket.resolved > at))
    watch_carried = tuple(sorted(keys.difference(ticket.reference for ticket in watch_visible)))
    return live, watch_carried
