import csv
import io
import math
import unicodedata
from datetime import datetime, timezone
from .contracts import watch_Record
from ..profile import watch_FIELDS, watch_AREA_NAMES, watch_CLASSIFICATION

watch_BASE_COLUMNS = ('reference', 'area', 'happened', 'received', 'revision', 'resolved', 'outcome', 'censored')
watch_SCHEMA = watch_BASE_COLUMNS + tuple(field[0] for field in watch_FIELDS)

class watch_InvalidRow(ValueError):
    def __init__(self, code, message):
        self.code = code
        super().__init__(message)


def watch_timestamp(value, field):
    try:
        watch_result = datetime.fromisoformat(value.strip().replace('Z', '+00:00'))
        if watch_result.utcoffset() is None:
            raise ValueError('offset missing')
    except ValueError as watch_error:
        raise watch_InvalidRow('BAD_TIMESTAMP', field) from watch_error
    return watch_result.astimezone(timezone.utc)


def number(value, field):
    watch_normalized = unicodedata.normalize('NFKC', value).strip()
    if ',' in watch_normalized:
        watch_groups = watch_normalized.partition('.')[0].split(',')
        if not (1 <= len(watch_groups[0].lstrip('-+')) <= 3 and all(len(g) == 3 for g in watch_groups[1:])):
            raise watch_InvalidRow('BAD_NUMBER', field)
    try:
        watch_result = float(watch_normalized.replace(',', ''))
    except ValueError as watch_error:
        raise watch_InvalidRow('BAD_NUMBER', field) from watch_error
    if not math.isfinite(watch_result):
        raise watch_InvalidRow('NONFINITE_READING', field)
    return watch_result


def watch_decode(payload):
    for watch_encoding in ('utf-8-sig', 'gb18030'):
        try:
            return payload.decode(watch_encoding)
        except UnicodeDecodeError:
            pass
    raise ValueError('无法读取交付文件编码')


def watch_parse_rows(payload):
    rows = csv.reader(io.StringIO(watch_decode(payload), newline=''), strict=True)
    try:
        header = tuple(next(rows, ()))
        if len(set(header)) != len(header) or set(header) != set(watch_SCHEMA):
            raise ValueError('交付文件列缺失、重复或未知')
        for row, values in enumerate(rows, 2):
            yield row, header, values
    except csv.Error as watch_error:
        raise ValueError(f'CSV 格式错误，物理行 {rows.line_num}') from watch_error


def watch_parse_ticket(row, header, values):
    if len(values) != len(header):
        raise watch_InvalidRow('COLUMN_COUNT', str(len(values)))
    raw = dict(zip(header, values, strict=True))
    reference = raw['reference'].strip()
    if not reference or len(reference) > 48 or not all(c.isascii() and (c.isalnum() or c in '_-') for c in reference):
        raise watch_InvalidRow('BAD_REFERENCE', reference[:48])
    area = raw['area'].strip()
    if area not in watch_AREA_NAMES:
        raise watch_InvalidRow('UNKNOWN_AREA', area)
    watch_happened = watch_timestamp(raw['happened'], 'happened')
    watch_received = watch_timestamp(raw['received'], 'received')
    if watch_received < watch_happened:
        raise watch_InvalidRow('RECEIVED_BEFORE_EVENT', reference)
    watch_rev = raw['revision'].strip()
    if not watch_rev.isascii() or not watch_rev.isdecimal() or not 1 <= int(watch_rev) <= 9999:
        raise watch_InvalidRow('BAD_REVISION', reference)
    watch_resolved = watch_timestamp(raw['resolved'], 'resolved') if raw['resolved'].strip() else None
    watch_outcome = number(raw['outcome'], 'outcome') if raw['outcome'].strip() else None
    if watch_resolved is not None and watch_resolved < watch_happened:
        raise watch_InvalidRow('OUTCOME_BEFORE_EVENT', reference)
    if (watch_resolved is None) != (watch_outcome is None):
        raise watch_InvalidRow('UNPAIRED_OUTCOME', reference)
    if raw['censored'] not in ('0', '1') or (raw['censored'] == '1' and (watch_CLASSIFICATION or watch_outcome is None)):
        raise watch_InvalidRow('BAD_CENSORING', reference)
    if watch_outcome is not None and (watch_outcome < 0 or (watch_CLASSIFICATION and watch_outcome not in (0., 1.))):
        raise watch_InvalidRow('OUTCOME_RANGE', reference)
    readings = watch_parse_readings(raw)
    return watch_Record(reference, area, watch_happened, watch_received, int(watch_rev), watch_resolved, watch_outcome, readings, row, raw['censored']=='1')


def watch_parse_readings(raw):
    watch_amplitude = number(raw['amplitude'], 'amplitude')
    if not 0 <= watch_amplitude <= 192:
        raise watch_InvalidRow("READING_RANGE", '摆幅偏差')
    watch_beat_error = number(raw['beat_error'], 'beat_error')
    if not 0 <= watch_beat_error <= 130:
        raise watch_InvalidRow("READING_RANGE", '偏摆刻度')
    watch_reserve_hours = number(raw['reserve_hours'], 'reserve_hours')
    if not 0 <= watch_reserve_hours <= 416:
        raise watch_InvalidRow("READING_RANGE", '剩余发条小时')
    watch_tilt = number(raw['tilt'], 'tilt')
    if not 0 <= watch_tilt <= 320:
        raise watch_InvalidRow("READING_RANGE", '姿态夹角')
    return watch_amplitude, watch_beat_error, watch_reserve_hours, watch_tilt
