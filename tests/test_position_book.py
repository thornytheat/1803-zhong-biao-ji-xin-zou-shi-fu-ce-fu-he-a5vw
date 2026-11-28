from dataclasses import replace
from datetime import timedelta
from beatfolio.position_book.service import watch_for_decision, watch_revision_chain,watch_embargo_audit
from beatfolio.position_book.timeline import watch_visible_versions


def test_future_correction_cannot_reach_training(session):
    # TRAP-42
    watch_original=session.replay.fit.booked[0]
    watch_future=replace(watch_original,revision=99,received=session.clock.scored+timedelta(days=1),outcome=999.)
    watch_second=watch_for_decision(session.source.rows+(watch_future,),session.clock)
    assert watch_second.fit.booked==session.replay.fit.booked
    assert watch_second.calibration.booked==session.replay.calibration.booked
    assert watch_second.audit.booked==session.replay.audit.booked


def test_windows_never_share_an_identity(session):
    watch_groups=[session.replay.fit.row_keys(),session.replay.calibration.row_keys(),session.replay.audit.row_keys()]
    assert all(watch_groups[i].isdisjoint(watch_groups[j]) for i in range(len(watch_groups)) for j in range(i+1,len(watch_groups)))
    assert sum(map(len,watch_groups))==watch_embargo_audit(session.replay)['eligible']


def test_late_delivery_retained_in_report(session):
    watch_delays=[watch_reason for window in (session.replay.fit,session.replay.calibration,session.replay.audit) for _,watch_reason in window.excluded]
    assert 'LATE_DELIVERY' in watch_delays
    assert 'EMBARGO' in watch_delays
    assert 'LABEL_NOT_MATURE' in watch_delays


def test_revision_chain_marks_future_unavailable(session):
    watch_original=next(row for row in session.replay.live if row.revision>1)
    watch_history=watch_revision_chain(session.source.rows,watch_original.reference,session.clock.scored)
    assert [row['state'] for row in watch_history]==['已替代','使用中','未到达']
    assert watch_history[1]['revision']==watch_original.revision


def test_order_of_delivery_does_not_change_replay(session):
    watch_reversed_replay=watch_for_decision(reversed(session.source.rows),session.clock)
    assert watch_reversed_replay.fit.booked==session.replay.fit.booked
    assert watch_reversed_replay.live==session.replay.live


def test_event_and_receipt_must_both_be_visible(session):
    # TRAP-23
    watch_record=session.replay.live[0]
    watch_later=replace(watch_record,received=session.clock.scored+timedelta(minutes=1))
    assert not watch_visible_versions([watch_later],session.clock.scored)
    assert watch_visible_versions([watch_record],session.clock.scored)==(watch_record,)


def test_clock_reconciles_every_stored_revision(session):
    from beatfolio.position_book.service import watch_clock_diagnostics
    watch_total=watch_clock_diagnostics(session.source.rows,session.replay,session.clock)
    assert watch_total['total']==len(session.source.rows)
    assert watch_total['by_status']['FUTURE']>=1
    assert watch_total['by_status']['SUPERSEDED']>=1
    assert watch_total['queued']==len(session.replay.live)
    assert watch_total['changes'][0]['excluded_revision']==3


def test_comparison_replays_selected_document(session):
    from beatfolio.position_book.service import watch_cutoff_comparison
    ticket=next(watch_item for watch_item in session.replay.live if watch_item.revision==2)
    watch_result=watch_cutoff_comparison(session.source.rows,ticket.reference,session.clock.fit_end,session.clock.scored)
    assert watch_result['before'] is None
    assert watch_result['after']['revision']==2
    assert watch_result['changed']
    watch_same=watch_cutoff_comparison(session.source.rows,ticket.reference,session.clock.scored,session.clock.scored)
    assert watch_same['before']==watch_same['after']
    assert not watch_same['changed']


def test_overlapping_identity_removed_even_when_event_is_revised(session):
    from beatfolio.position_book.contracts import watch_Window
    from beatfolio.position_book.timeline import watch_drop_overlaps
    watch_record=session.replay.calibration.booked[0]
    window=watch_Window('later',(session.clock.fit_end,session.clock.calibration_end),(watch_record,),())
    after=watch_drop_overlaps(window,{watch_record.reference})
    assert after.count()==0
    assert after.excluded==((watch_record.reference,'ALREADY_SEEN'),)
