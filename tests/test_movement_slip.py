from io import StringIO
import csv
import pytest
from beatfolio.workflow import watch_DEFAULT_INPUT
from beatfolio.movement_slip.service import watch_reconcile_delivery
from beatfolio.movement_slip.parser import number,watch_timestamp,watch_InvalidRow


def test_delivery_conservation():
    watch_result = watch_reconcile_delivery(watch_DEFAULT_INPUT.read_bytes())
    assert watch_result.reconciles
    assert watch_result.delivery_count > 220
    assert len(watch_result.digest) == 64
    assert len({watch_entry.identity() for watch_entry in watch_result.rows}) == len(watch_result.rows)


def test_revision_collision_quarantines_both():
    # TRAP-14
    watch_batch = watch_reconcile_delivery(watch_DEFAULT_INPUT.read_bytes())
    watch_conflicts = [row for row in watch_batch.rejected if row.reason=='REVISION_CONFLICT']
    assert len(watch_conflicts)==2
    assert watch_conflicts[0].reference==watch_conflicts[1].reference
    assert all(watch_entry.reference!=watch_conflicts[0].reference for watch_entry in watch_batch.rows)


def test_duplicate_is_not_a_conflict():
    watch_batch = watch_reconcile_delivery(watch_DEFAULT_INPUT.read_bytes())
    watch_duplicate = next(row for row in watch_batch.rejected if row.reason=='REDELIVERY')
    watch_winning = [row for row in watch_batch.rows if row.reference==watch_duplicate.reference]
    assert len(watch_winning)==1 and watch_winning[0].row<watch_duplicate.row


def test_flexible_number_with_strict_groups():
    assert number('１,２３０.５','reading')==1230.5
    with pytest.raises(watch_InvalidRow,match='reading'):
        number('1,2','reading')
    with pytest.raises(watch_InvalidRow) as watch_error:
        number('NaN','outcome')
    assert watch_error.value.code=='NONFINITE_READING'


def test_explicit_offset_and_clock_order():
    assert watch_timestamp('2025-04-08T08:00+08:00','received')==watch_timestamp('2025-04-08T00:00Z','received')
    with pytest.raises(watch_InvalidRow) as watch_error:
        watch_timestamp('2025-04-08T08:00','received')
    assert watch_error.value.code=='BAD_TIMESTAMP'


def test_empty_schema_is_a_delivery_error():
    with pytest.raises(ValueError,match='列缺失'):
        watch_reconcile_delivery(b'unknown\n')


def test_reordered_header_preserves_payloads():
    source=list(csv.reader(StringIO(watch_DEFAULT_INPUT.read_text(encoding='utf-8-sig'))))[:9]
    watch_stream=StringIO(newline='')
    csv.writer(watch_stream).writerows([watch_entry[::-1] for watch_entry in source])
    watch_reversed_batch=watch_reconcile_delivery(watch_stream.getvalue().encode())
    watch_compare=StringIO(newline='')
    csv.writer(watch_compare).writerows(source)
    watch_original=watch_reconcile_delivery(watch_compare.getvalue().encode())
    assert [watch_entry.payload() for watch_entry in watch_reversed_batch.rows]==[watch_entry.payload() for watch_entry in watch_original.rows]


def test_utf8_bom_repeated_header_has_own_reason():
    watch_delivery = watch_reconcile_delivery(watch_DEFAULT_INPUT.read_bytes())
    watch_repeated = [watch_entry for watch_entry in watch_delivery.rejected if watch_entry.reason=='REPEATED_HEADER']
    assert len(watch_repeated)==1
    assert watch_repeated[0].row==watch_delivery.delivery_count+1
    assert watch_repeated[0].reference==''


def test_legacy_export_is_readable():
    watch_original = watch_DEFAULT_INPUT.read_text(encoding='utf-8-sig')
    expected = watch_reconcile_delivery(watch_original.encode('utf-8'))
    watch_legacy = watch_reconcile_delivery(watch_original.encode('gb18030'))
    assert watch_legacy.rows==expected.rows
    assert watch_legacy.rejected==expected.rejected
    assert watch_legacy.digest!=expected.digest


def test_event_receipt_protection():
    with watch_DEFAULT_INPUT.open(encoding='utf-8-sig',newline='') as source:
        watch_cols,watch_entry = [next(watch_feed) for watch_feed in [csv.reader(source),csv.reader(source)]]
    watch_entry[3]='2020-04-08T00:00Z'
    watch_output=StringIO(newline='')
    csv.writer(watch_output).writerows([watch_cols,watch_entry])
    watch_result=watch_reconcile_delivery(watch_output.getvalue().encode())
    assert watch_result.rejected[0].reason=='RECEIVED_BEFORE_EVENT'
    assert watch_result.reconciles and not watch_result.rows
