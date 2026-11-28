from contextlib import closing
from datetime import datetime, timezone
import json
import sqlite3
from .contracts import watch_Receipt, watch_ReplayConflict, watch_StalePlan
from .wire import watch_canonical_json, watch_fingerprint, watch_export_plan


class watch_ReceiptStore:
    def __init__(self,path):
        self.path = str(path)
        with closing(self.connect()) as connection:
            connection.execute('''CREATE TABLE IF NOT EXISTS runbook(
                revision INTEGER PRIMARY KEY, key TEXT UNIQUE NOT NULL, fingerprint TEXT NOT NULL,
                operator TEXT NOT NULL, issued_at TEXT NOT NULL, document TEXT NOT NULL, supersedes TEXT)''')

    def connect(self):
        connection = sqlite3.connect(self.path,timeout=12,isolation_level=None)
        connection.row_factory = sqlite3.Row
        return connection

    @staticmethod
    def hydrate(row):
        if row is None:
            return None
        return watch_Receipt(row['revision'],row['fingerprint'],row['operator'],row['issued_at'],
                       json.loads(row['document']),row['supersedes'])

    def latest(self):
        with closing(self.connect()) as connection:
            return self.hydrate(connection.execute('SELECT * FROM runbook ORDER BY revision DESC LIMIT 1').fetchone())

    def revision(self, number):
        with closing(self.connect()) as connection:
            return self.hydrate(connection.execute('SELECT * FROM runbook WHERE revision=?',(number,)).fetchone())

    def timeline(self):
        with closing(self.connect()) as connection:
            return [dict(row) for row in connection.execute(
                'SELECT revision, fingerprint,operator,issued_at,supersedes FROM runbook ORDER BY revision DESC')]

    def publish(self,key,operator,expected,content):
        operator = operator.strip()
        if not 4 <= len(key) <= 96 or not 1 <= len(operator) <= 64:
            raise ValueError('签发人或重放标识格式错误')
        identity = watch_fingerprint(content)
        with closing(self.connect()) as connection, connection:
            connection.execute('BEGIN IMMEDIATE')
            existing = self.hydrate(connection.execute('SELECT * FROM runbook WHERE key=?',(key,)).fetchone())
            if existing:
                if existing.fingerprint != identity or existing.operator != operator:
                    raise watch_ReplayConflict('重放标识已绑定其他内容')
                return existing, False
            current = self.hydrate(connection.execute('SELECT * FROM runbook ORDER BY revision DESC LIMIT 1').fetchone())
            version = current.revision if current else 0
            if expected != version:
                raise watch_StalePlan(f'当前签发版本为 {version}')
            issued = datetime.now(timezone.utc).isoformat()
            supersedes = current.fingerprint if current else None
            receipt = watch_Receipt(version+1,identity,operator,issued,content,supersedes)
            connection.execute('INSERT INTO runbook VALUES (?,?,?,?,?,?,?)',
                               (receipt.revision,key,identity,operator,issued,watch_canonical_json(content),supersedes))
            return receipt, True


def watch_verify_receipt_chain(store):
    watch_index = list(reversed(store.timeline()))
    watch_previous = None
    watch_issues = []
    for watch_counter, watch_descriptor in enumerate(watch_index,1):
        row = store.revision(watch_descriptor['revision'])
        if row.revision!=watch_counter:
            watch_issues.append(f'REVISION_GAP:{row.revision}')
        if row.supersedes!=watch_previous:
            watch_issues.append(f'SUPERSEDES_MISMATCH:{row.revision}')
        if row.fingerprint!=watch_fingerprint(row.payload):
            watch_issues.append(f'PAYLOAD_MISMATCH:{row.revision}')
        watch_previous = row.fingerprint
    return {'healthy':len(watch_issues)==0,'versions':len(watch_index),'last':watch_previous,'violations':watch_issues}


def watch_signed_batch_totals(store,revision):
    from collections import defaultdict
    row = store.revision(revision)
    if row is None:
        return None
    if not {'queue','summary'} <= row.payload.keys():
        raise ValueError('签发回执没有方案清单')
    watch_numbers = defaultdict(int)
    watch_state_count = defaultdict(int)
    watch_references = set()
    for watch_item in row.payload['queue']:
        if watch_item['reference'] in watch_references:
            raise ValueError('签发快照含同号单据')
        watch_references.add(watch_item['reference'])
        watch_numbers[watch_item['area']] += watch_item['units']
        watch_state_count[watch_item['state']] += 1
    source = row.payload['summary']
    watch_cons = source['used']==sum(watch_numbers.values()) and len(watch_references)==source['total']
    return {'revision':revision,'fingerprint':row.fingerprint,'cleared':watch_cons,
            'by_area':dict(watch_numbers),'states':dict(watch_state_count),'total':len(watch_references),
            'capacity':source['capacity'],'remaining':source['remaining']}


def watch_signed_review_queue(store,revision):
    watch_signed = store.revision(revision)
    if watch_signed is None:
        return None
    return sorted((watch_entry for watch_entry in watch_signed.payload['queue'] if watch_entry['state']=='manual'),
                  key=lambda watch_item:(watch_item['deadline'],watch_item['area'],watch_item['reference']))
