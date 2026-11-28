import csv
from io import StringIO
from fastapi.testclient import TestClient
from beatfolio.api import app
from beatfolio.profile import watch_BASE_CAPACITY


def test_api_runs_full_business_document(monkeypatch,tmp_path):
    monkeypatch.setenv('DECISION_LOG',str(tmp_path/'decisions.db'))
    watch_client=TestClient(app)
    assert watch_client.get('/health').json()['status']=='ok'
    before=watch_client.get('/api/plan').json()['report']
    assert before['summary']['used']>0
    assert before['evidence']['validation']['count']>25
    watch_response=watch_client.post('/api/preview',json={'capacity':0})
    assert watch_response.status_code==200
    after=watch_response.json()['report']
    assert after['summary']['used']==0
    assert watch_response.json()['comparison']['changed']
    watch_first=before['queue'][0]['reference']
    assert watch_client.get('/api/records/'+watch_first).json()['reference']==watch_first
    assert watch_client.get('/api/records/not-found').status_code==404
    watch_rejected=watch_client.get('/api/rejections').json()['rows']
    assert len(watch_rejected)==before['evidence']['source']['rejected']
    watch_csv_result=watch_client.get('/api/export?capacity=0')
    rows=list(csv.DictReader(StringIO(watch_csv_result.content.decode('utf-8-sig'))))
    assert len(rows)==after['summary']['total'] and sum(int(row['units']) for row in rows)==0
    payload={'capacity':0,'unavailable':[],'fingerprint':after['fingerprint'],'operator':'验收复核员',
             'key':'check-end-to-end','expected_revision':0}
    watch_issue=watch_client.post('/api/issue',json=payload)
    assert watch_issue.status_code==201 and watch_issue.json()['revision']==1
    assert watch_client.post('/api/issue',json=payload).status_code==200
    assert watch_client.post('/api/issue',json={**payload,'capacity':watch_BASE_CAPACITY}).status_code==409
    assert watch_client.get('/api/issued/1').json()==watch_issue.json()


def test_diagnostics_and_records_cite_same_training_window(monkeypatch,tmp_path):
    monkeypatch.setenv('DECISION_LOG',str(tmp_path/'decisions.db'))
    watch_client=TestClient(app)
    reference=watch_client.get('/api/plan').json()['report']['queue'][0]['reference']
    watch_detail=watch_client.get('/api/records/'+reference).json()
    assert {row['field'] for row in watch_detail['measurement_bounds']}=={row['field'] for row in watch_detail['signals']}
    watch_horizon=watch_client.get('/api/diagnostics').json()
    assert sum(row['observed'] for row in watch_horizon['residuals']['bands'])>25
    assert len(watch_horizon['area_impact'])==3
    assert watch_horizon['capacity_sensitivity'][0]['capacity']==0
    assert watch_horizon['timeline']['queued']==watch_horizon['outlier_reasons']['items']
