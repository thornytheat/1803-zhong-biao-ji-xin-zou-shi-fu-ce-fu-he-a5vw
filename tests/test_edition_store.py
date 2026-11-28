from concurrent.futures import ThreadPoolExecutor

import pytest
from fastapi.testclient import TestClient

from beatfolio.api import app
from beatfolio.edition_gate.store import watch_EditionStore, watch_EditionStateError, watch_EditionConflict


def test_store_drives_full_rollout_lifecycle(tmp_path, session):
    store = watch_EditionStore(tmp_path / 'editions.db')
    area = session.replay.live[0].area
    rollout = store.act(area, 'begin', 'seal-1', session.candidate_edition.name,
                        session.incumbent_edition.name)
    assert rollout.state == 'switching' and rollout.effective_edition == session.incumbent_edition.name
    interrupted = store.act(area, 'interrupt', 'seal-1', session.candidate_edition.name,
                            session.incumbent_edition.name)
    assert interrupted.effective_edition == session.incumbent_edition.name
    store.act(area, 'resume', 'seal-1', session.candidate_edition.name,
              session.incumbent_edition.name)
    active = store.act(area, 'complete', 'seal-1', session.candidate_edition.name,
                       session.incumbent_edition.name)
    assert active.state == 'active' and active.effective_edition == session.candidate_edition.name
    assert store.get(area) == active
    assert store.states_overview()['active'] == 1


def test_store_rejects_illegal_action_and_keeps_state(tmp_path, session):
    store = watch_EditionStore(tmp_path / 'editions.db')
    area = session.replay.live[0].area
    with pytest.raises(watch_EditionStateError):
        store.act(area, 'complete', 'seal-1', session.candidate_edition.name,
                  session.incumbent_edition.name)
    assert store.get(area) is None


def test_begin_twice_under_different_seal_conflicts(tmp_path, session):
    store = watch_EditionStore(tmp_path / 'editions.db')
    area = session.replay.live[0].area
    store.act(area, 'begin', 'seal-1', session.candidate_edition.name, session.incumbent_edition.name)
    with pytest.raises(watch_EditionConflict):
        store.act(area, 'begin', 'seal-2', session.candidate_edition.name, session.incumbent_edition.name)


def test_seal_persistence_is_idempotent(tmp_path, session):
    store = watch_EditionStore(tmp_path / 'editions.db')
    seal = session.seal_edition_backtest('seal-db')
    assert store.save_seal(seal) is True
    assert store.save_seal(seal) is False
    assert store.seal_record('seal-db')['fingerprint'] == seal.fingerprint


def test_seal_conflict_on_different_content(tmp_path, session):
    store = watch_EditionStore(tmp_path / 'editions.db')
    seal = session.seal_edition_backtest('seal-db')
    store.save_seal(seal)
    other = session.seal_edition_backtest('seal-db', session.clock.fit_end)
    with pytest.raises(watch_EditionConflict):
        store.save_seal(other)


def test_concurrent_begin_only_one_wins(tmp_path, session):
    store = watch_EditionStore(tmp_path / 'editions.db')
    area = session.replay.live[0].area

    def attempt(_):
        try:
            return store.act(area, 'begin', 'seal-1', session.candidate_edition.name,
                             session.incumbent_edition.name).state
        except (watch_EditionConflict, watch_EditionStateError):
            return None

    with ThreadPoolExecutor(max_workers=4) as workers:
        results = list(workers.map(attempt, range(4)))
    assert results.count('switching') == 1


def test_edition_api_end_to_end(monkeypatch, tmp_path):
    monkeypatch.setenv('DECISION_LOG', str(tmp_path / 'decisions.db'))
    monkeypatch.setenv('EDITION_LOG', str(tmp_path / 'editions.db'))
    client = TestClient(app)
    editions = client.get('/api/editions')
    assert editions.status_code == 200
    assert editions.json()['incumbent']['role'] == 'incumbent'

    sealed = client.post('/api/editions/seal', json={'seal_key': 'seal-api', 'min_coverage': 6})
    assert sealed.status_code == 200
    body = sealed.json()
    assert body['seal']['fingerprint'] and body['summary']['panel_size']
    assert len(body['verdicts']) == 3
    assert client.post('/api/editions/seal', json={'seal_key': 'seal-api'}).status_code == 200

    verified = client.get('/api/editions/seal/seal-api/verify')
    assert verified.status_code == 200 and verified.json()['healthy']
    assert client.get('/api/editions/seal/missing/verify').status_code == 404

    switch_areas = body['summary']['switch_areas']
    if switch_areas:
        area = switch_areas[0]
        begun = client.post('/api/editions/rollout',
                            json={'area': area, 'action': 'begin', 'seal_key': 'seal-api'})
        assert begun.status_code == 200 and begun.json()['state'] == 'switching'
        interrupted = client.post('/api/editions/rollout',
                                  json={'area': area, 'action': 'interrupt', 'seal_key': 'seal-api'})
        assert interrupted.json()['effective_edition'] == body['seal']['incumbent']
        client.post('/api/editions/rollout',
                    json={'area': area, 'action': 'resume', 'seal_key': 'seal-api'})
        completed = client.post('/api/editions/rollout',
                                json={'area': area, 'action': 'complete', 'seal_key': 'seal-api'})
        assert completed.json()['state'] == 'active'
        assert completed.json()['effective_edition'] == body['seal']['candidate']

    bad_area = client.post('/api/editions/rollout',
                           json={'area': '不存在台', 'action': 'begin', 'seal_key': 'seal-api'})
    assert bad_area.status_code == 422


def test_edition_forecast_route_reflects_rollout(monkeypatch, tmp_path, session):
    monkeypatch.setenv('DECISION_LOG', str(tmp_path / 'decisions.db'))
    monkeypatch.setenv('EDITION_LOG', str(tmp_path / 'editions.db'))
    client = TestClient(app)
    reference = session.replay.live[0].reference
    before = client.get(f'/api/editions/forecast/{reference}')
    assert before.status_code == 200
    assert before.json()['edition'] == session.incumbent_edition.name
    assert client.get('/api/editions/forecast/NO-SUCH').status_code == 404


def test_edition_rollout_unknown_seal_returns_404(monkeypatch, tmp_path):
    monkeypatch.setenv('EDITION_LOG', str(tmp_path / 'editions.db'))
    client = TestClient(app)
    response = client.post('/api/editions/rollout',
                           json={'area': '冠位台', 'action': 'begin', 'seal_key': 'never-sealed'})
    assert response.status_code == 404
