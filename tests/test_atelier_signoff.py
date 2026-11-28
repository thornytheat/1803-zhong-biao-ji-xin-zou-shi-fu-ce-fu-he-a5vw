from concurrent.futures import ThreadPoolExecutor
from hashlib import sha256
from csv import DictReader
from io import StringIO
import pytest
from beatfolio.atelier_signoff.service import watch_ReceiptStore,watch_export_plan,watch_fingerprint
from beatfolio.atelier_signoff.contracts import watch_StalePlan,watch_ReplayConflict


def test_delivery_csv_has_exact_count_and_capacity(session):
    key,plan,_=session.preview()
    watch_result=watch_export_plan(plan,key)
    rows=list(DictReader(StringIO(watch_result.contents.decode('utf-8-sig'))))
    assert len(rows)==watch_result.row_count==len(plan.queue)
    assert sum(int(row['units']) for row in rows)==plan.summary()['used']
    assert sha256(watch_result.contents).hexdigest()==watch_result.sha256


def test_issue_is_idempotent_and_versioned(tmp_path):
    store=watch_ReceiptStore(tmp_path/'book.db')
    watch_first,watch_fresh=store.publish('same-key','测试复核员',0,{'slots':9})
    watch_again,watch_replayed=store.publish('same-key','测试复核员',0,{'slots':9})
    assert watch_first==watch_again and watch_fresh and not watch_replayed
    watch_next_row,_=store.publish('different-key','测试复核员',1,{'slots':10})
    assert watch_next_row.revision==2 and watch_next_row.supersedes==watch_first.fingerprint
    assert store.revision(1)==watch_first


def test_changed_input_rejects_old_preview(session):
    # TRAP-54
    before,_,_=session.preview()
    watch_different,_,_=session.preview(0)
    assert before!=watch_different
    assert before==session.preview()[0]
    assert watch_fingerprint({'b':2,'a':1})==watch_fingerprint({'a':1,'b':2})


def test_changed_replay_payload_reports_conflict(tmp_path):
    store=watch_ReceiptStore(tmp_path/'book.db')
    store.publish('same-key','测试复核员',0,{'slots':9})
    with pytest.raises(watch_ReplayConflict):
        store.publish('same-key','测试复核员',1,{'slots':15})
    assert len(store.timeline())==1


def test_concurrent_version_collision_never_double_signs(tmp_path):
    store=watch_ReceiptStore(tmp_path/'book.db')
    def perform(j):
        try:
            return store.publish(f'key-{j}','测试复核员',0,{'candidate':j})[0].revision
        except watch_StalePlan:
            return None
    with ThreadPoolExecutor(max_workers=3) as watch_workers:
        watch_results=list(watch_workers.map(perform,range(3)))
    assert watch_results.count(1)==1
    assert len(store.timeline())==1


def test_sql_parameters_keep_operator_text(tmp_path):
    store=watch_ReceiptStore(tmp_path/'book.db')
    operator="O'Liu / 晚班"
    watch_result,_=store.publish('safe-idempotency',operator,0,{'sheet':'完整'})
    assert watch_result.operator==operator
    assert store.latest().payload=={'sheet':'完整'}


def test_signoff_verification_detects_changed_payload(tmp_path):
    from beatfolio.atelier_signoff.service import watch_verify_receipt_chain
    store=watch_ReceiptStore(tmp_path/'book.db')
    watch_original,_=store.publish('version-one','测试复核员',0,{'slots':9})
    store.publish('version-two','测试复核员',1,{'slots':10})
    assert watch_verify_receipt_chain(store)['healthy']
    from contextlib import closing
    with closing(store.connect()) as watch_conn:
        watch_conn.execute('UPDATE runbook SET document=? WHERE revision=?',('{"slots":11}',watch_original.revision))
    watch_audit=watch_verify_receipt_chain(store)
    assert not watch_audit['healthy']
    assert watch_audit['violations']==['PAYLOAD_MISMATCH:1']


def test_signed_report_totals_can_be_replayed(session,tmp_path):
    from beatfolio.atelier_signoff.service import watch_signed_batch_totals,watch_signed_review_queue
    store=watch_ReceiptStore(tmp_path/'book.db')
    watch_signed=session.document()
    watch_entry,_=store.publish('docket-check','测试复核员',0,watch_signed)
    report=watch_signed_batch_totals(store,watch_entry.revision)
    assert report['cleared'] and report['total']==watch_signed['summary']['total']
    assert sum(report['by_area'].values())==watch_signed['summary']['used']
    watch_jobs=watch_signed_review_queue(store,watch_entry.revision)
    assert all(row['state']=='manual' for row in watch_jobs)
    assert len(watch_jobs)==watch_signed['summary']['states']['manual']
    assert watch_signed_batch_totals(store,77) is None
    assert watch_signed_review_queue(store,77) is None
