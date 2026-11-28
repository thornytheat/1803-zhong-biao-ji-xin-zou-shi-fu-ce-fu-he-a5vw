from datetime import timedelta
from .contracts import watch_Replay
from .timeline import watch_make_window, watch_drop_overlaps, watch_outstanding, watch_visible_versions


def watch_for_decision(records, clock):
    records = tuple(records)
    gap = timedelta(hours=clock.embargo_hours)
    watch_fit = watch_make_window(records, '训练', clock.opened, clock.fit_end, gap)
    if watch_fit.count() < 12:
        raise ValueError('已成熟的训练单据少于 12 条')
    watch_cal = watch_make_window(records, '校准', clock.fit_end, clock.calibration_end, gap)
    watch_cal = watch_drop_overlaps(watch_cal, watch_fit.row_keys())
    watch_audit = watch_make_window(records, '留出', clock.calibration_end, clock.scored, gap)
    watch_observed = watch_fit.row_keys() | watch_cal.row_keys()
    watch_audit = watch_drop_overlaps(watch_audit, watch_observed)
    live, watch_carried = watch_outstanding(records, clock.scored, watch_observed | watch_audit.row_keys())
    return watch_Replay(watch_fit, watch_cal, watch_audit, live, watch_carried)


def watch_revision_chain(records, reference, at):
    watch_relevant = tuple(sorted((row for row in records if row.reference == reference), key=lambda row: row.revision))
    watch_visible = watch_visible_versions(watch_relevant, at)
    watch_winner = watch_visible[0].revision if watch_visible else None
    return tuple({**row.public(), 'state': '未到达' if row.received > at else
                  '使用中' if row.revision == watch_winner else '已替代'}
                 for row in watch_relevant)


def watch_embargo_audit(replay):
    watch_groups = [replay.fit, replay.calibration, replay.audit]
    return {'windows': replay.sections(), 'eligible': sum(watch_group.count() for watch_group in watch_groups),
            'pending_delivery': list(replay.carried),
            'label_not_mature': sum(watch_reason == 'LABEL_NOT_MATURE' for watch_group in watch_groups for _, watch_reason in watch_group.excluded)}


def watch_clock_diagnostics(records, replay, clock):
    from collections import Counter
    from .timeline import watch_visible_versions
    watch_active = watch_visible_versions(records, clock.scored)
    watch_by_key = {ticket.reference: ticket for ticket in watch_active}
    watch_transitions = Counter()
    watch_changes = []
    for watch_record in sorted(records, key=lambda watch_item:(watch_item.reference,watch_item.revision)):
        if watch_record.received > clock.scored or watch_record.happened > clock.scored:
            watch_transitions['FUTURE'] += 1
            watch_visible = watch_by_key.get(watch_record.reference)
            if watch_visible:
                watch_changes.append({'reference':watch_visible.reference,'active_version':watch_visible.revision,
                                'excluded_revision':watch_record.revision,'received':watch_record.received.isoformat()})
        elif watch_by_key[watch_record.reference].revision != watch_record.revision:
            watch_transitions['SUPERSEDED'] += 1
        elif watch_record.resolved and watch_record.resolved <= clock.scored:
            watch_transitions['CLOSED'] += 1
        else:
            watch_transitions['OPEN'] += 1
    return {'by_status':dict(watch_transitions),'changes':watch_changes,'total':sum(watch_transitions.values()),
            'queued':len(replay.live),'oldest_live':min((r.happened.isoformat() for r in replay.live),default=None)}
def watch_cutoff_comparison(records,reference,at,other):
    watch_earlier = watch_revision_chain(records,reference,min(at,other))
    watch_later = watch_revision_chain(records,reference,max(at,other))
    watch_selected = lambda values: next((row for row in values if row['state']=='使用中'),None)
    return {'before':watch_selected(watch_earlier),'after':watch_selected(watch_later),'changed':watch_selected(watch_earlier)!=watch_selected(watch_later)}
