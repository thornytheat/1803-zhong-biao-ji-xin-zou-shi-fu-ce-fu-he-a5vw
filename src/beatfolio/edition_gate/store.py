from contextlib import closing
from datetime import datetime, timezone
import json
import sqlite3

from .contracts import watch_Rollout, watch_ROLLOUT_STATES
from .service import watch_apply_action


class watch_EditionStateError(ValueError):
    pass


class watch_EditionConflict(ValueError):
    pass


class watch_EditionStore:
    """换版流程的持久状态机。中断时保留旧版，且每工位只有一条当前记录。"""

    def __init__(self, path):
        self.path = str(path)
        with closing(self.connect()) as connection:
            connection.execute('''CREATE TABLE IF NOT EXISTS edition_rollout(
                area TEXT PRIMARY KEY,
                state TEXT NOT NULL,
                seal_key TEXT NOT NULL,
                target_edition TEXT NOT NULL,
                effective_edition TEXT NOT NULL,
                reasons TEXT NOT NULL,
                updated_at TEXT NOT NULL)''')
            connection.execute('''CREATE TABLE IF NOT EXISTS edition_seal(
                seal_key TEXT PRIMARY KEY,
                fingerprint TEXT NOT NULL,
                cutoff TEXT NOT NULL,
                candidate TEXT NOT NULL,
                incumbent TEXT NOT NULL,
                sealed_at TEXT NOT NULL,
                document TEXT NOT NULL)''')

    def connect(self):
        connection = sqlite3.connect(self.path, timeout=12, isolation_level=None)
        connection.row_factory = sqlite3.Row
        return connection

    @staticmethod
    def _hydrate(row):
        if row is None:
            return None
        return watch_Rollout(row['area'], row['state'], row['seal_key'], row['target_edition'],
                             row['effective_edition'], tuple(json.loads(row['reasons'])))

    def get(self, area):
        with closing(self.connect()) as connection:
            return self._hydrate(connection.execute(
                'SELECT * FROM edition_rollout WHERE area=?', (area,)).fetchone())

    def all_rollouts(self):
        with closing(self.connect()) as connection:
            rows = connection.execute('SELECT * FROM edition_rollout ORDER BY area').fetchall()
        return {row['area']: self._hydrate(row) for row in rows}

    def _persist(self, connection, rollout, reasons):
        connection.execute('''INSERT INTO edition_rollout VALUES (?,?,?,?,?,?,?)
            ON CONFLICT(area) DO UPDATE SET state=excluded.state, seal_key=excluded.seal_key,
            target_edition=excluded.target_edition, effective_edition=excluded.effective_edition,
            reasons=excluded.reasons, updated_at=excluded.updated_at''',
                           (rollout.area, rollout.state, rollout.seal_key, rollout.target_edition,
                            rollout.effective_edition, json.dumps(list(reasons), ensure_ascii=False),
                            datetime.now(timezone.utc).isoformat()))

    def act(self, area, action, seal_key, target_edition, incumbent_name, reasons=()):
        with closing(self.connect()) as connection, connection:
            connection.execute('BEGIN IMMEDIATE')
            current = self._hydrate(connection.execute(
                'SELECT * FROM edition_rollout WHERE area=?', (area,)).fetchone())
            if current is not None and current.seal_key != seal_key and action == 'begin':
                raise watch_EditionConflict(f'工位 {area} 已绑定封存回测 {current.seal_key}')
            rollout = watch_apply_action(current, action, area, seal_key, target_edition, incumbent_name)
            self._persist(connection, rollout, reasons)
            return rollout

    def save_seal(self, seal):
        issued = datetime.now(timezone.utc).isoformat()
        with closing(self.connect()) as connection, connection:
            connection.execute('BEGIN IMMEDIATE')
            existing = connection.execute(
                'SELECT fingerprint FROM edition_seal WHERE seal_key=?', (seal.seal_key,)).fetchone()
            if existing is not None:
                if existing['fingerprint'] != seal.fingerprint:
                    raise watch_EditionConflict('封存标识已绑定其他回测')
                return False
            connection.execute('INSERT INTO edition_seal VALUES (?,?,?,?,?,?,?)',
                               (seal.seal_key, seal.fingerprint, seal.cutoff, seal.candidate,
                                seal.incumbent, issued,
                                json.dumps(seal.public(), ensure_ascii=False, allow_nan=False)))
            return True

    def seal_record(self, seal_key):
        with closing(self.connect()) as connection:
            row = connection.execute('SELECT * FROM edition_seal WHERE seal_key=?', (seal_key,)).fetchone()
        return None if row is None else dict(row)

    def states_overview(self):
        with closing(self.connect()) as connection:
            rows = connection.execute(
                'SELECT state, COUNT(*) AS n FROM edition_rollout GROUP BY state ORDER BY state').fetchall()
        counts = {state: 0 for state in watch_ROLLOUT_STATES}
        counts.update({row['state']: row['n'] for row in rows})
        return counts
