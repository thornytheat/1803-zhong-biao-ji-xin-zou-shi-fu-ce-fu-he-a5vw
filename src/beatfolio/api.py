from functools import lru_cache
from pathlib import Path
import os
from typing import Annotated

from fastapi import FastAPI, HTTPException, Query
from fastapi.responses import HTMLResponse, Response, JSONResponse
from fastapi.staticfiles import StaticFiles
from pydantic import BaseModel, Field

from .workflow import Session,watch_DEFAULT_INPUT,watch_DEFAULT_CLOCK
from .profile import watch_TITLE,watch_ROLE,watch_DOCUMENT,watch_OUTCOME,watch_UNIT,watch_ACTION,watch_HOLD,watch_BASE_CAPACITY,watch_CAPACITY_LABEL,watch_AREA_NAMES,watch_BRIEF
from .atelier_signoff.service import watch_ReceiptStore, watch_export_plan, watch_verify_receipt_chain, watch_signed_batch_totals, watch_signed_review_queue
from .atelier_signoff.contracts import watch_ReplayConflict, watch_StalePlan
from .edition_gate.store import watch_EditionStore, watch_EditionStateError, watch_EditionConflict
from datetime import datetime

app = FastAPI(title=watch_TITLE,description=watch_BRIEF,version='1.0.0')
watch_WEB = Path(__file__).with_name('web')
app.mount('/assets',StaticFiles(directory=watch_WEB),name='assets')

class watch_Scenario(BaseModel):
    capacity: int = Field(default=watch_BASE_CAPACITY, strict=True, ge=0, le=5000)
    unavailable: list[str] = Field(default_factory=list, max_length=3)

class watch_Issue(watch_Scenario):
    fingerprint: str = Field(min_length=64,max_length=64)
    key: str = Field(min_length=4,max_length=96)
    operator: str = Field(min_length=1,max_length=64)
    expected_revision: int = Field(ge=0)

class watch_SealRequest(BaseModel):
    seal_key: str = Field(min_length=4,max_length=96)
    cutoff: str | None = None
    min_coverage: int = Field(default=6, strict=True, ge=1, le=200)
    tolerance: float = Field(default=0.0, ge=0.0)

class watch_RolloutRequest(BaseModel):
    area: str
    action: str
    seal_key: str = Field(min_length=4,max_length=96)

@lru_cache(maxsize=3)
def watch_from_disk(source,clock,source_mtime,clock_mtime):
    return Session(source,clock)


def current():
    try:
        source = Path(os.environ.get('BATCH_SOURCE',watch_DEFAULT_INPUT))
        clock = Path(os.environ.get('BATCH_CLOCK',watch_DEFAULT_CLOCK))
        return watch_from_disk(source,clock,source.stat().st_mtime_ns,clock.stat().st_mtime_ns)
    except (OSError,ValueError) as watch_error:
        raise HTTPException(status_code=422,detail=str(watch_error)) from watch_error


def watch_storage():
    watch_destination = Path(os.environ.get('DECISION_LOG','state/receipts.db'))
    watch_destination.parent.mkdir(parents=True,exist_ok=True)
    return watch_ReceiptStore(watch_destination)


def watch_edition_storage():
    watch_destination = Path(os.environ.get('EDITION_LOG','state/editions.db'))
    watch_destination.parent.mkdir(parents=True,exist_ok=True)
    return watch_EditionStore(watch_destination)


def watch_preview(session,scenario):
    try:
        return session.document(scenario.capacity,scenario.unavailable)
    except ValueError as watch_error:
        raise HTTPException(status_code=422,detail=str(watch_error)) from watch_error

@app.get('/',response_class=HTMLResponse,include_in_schema=False)
def watch_workbench():
    return (watch_WEB/'index.html').read_text(encoding='utf-8')

@app.get('/health')
def watch_health():
    return {'status':'ok','project':'beatfolio'}

@app.get('/api/catalog')
def watch_catalog():
    return {'title':watch_TITLE,'role':watch_ROLE,'document':watch_DOCUMENT,'outcome':watch_OUTCOME,'unit':watch_UNIT,'action':watch_ACTION,
            'hold':watch_HOLD,'capacity':watch_BASE_CAPACITY,'capacity_label':watch_CAPACITY_LABEL,'areas':watch_AREA_NAMES,'brief':watch_BRIEF}

@app.get('/api/plan')
def watch_active_plan():
    report = current().document()
    watch_latest = watch_storage().latest()
    return {'report':report,'revision':watch_latest.revision if watch_latest else 0}

@app.post('/api/preview')
def scenario(request:watch_Scenario):
    session = current()
    return {'report':watch_preview(session,request),'comparison':session.difference(request.capacity,request.unavailable)}

@app.get('/api/records/{reference}')
def watch_record(reference:str):
    try:
        return current().explain(reference)
    except KeyError as watch_error:
        raise HTTPException(status_code=404,detail='本批没有该单据') from watch_error

@app.get('/api/evidence')
def watch_evidence():
    return current().evidence()

@app.get('/api/diagnostics')
def watch_diagnostics():
    return current().diagnostics()

@app.get('/api/rejections')
def watch_rejections():
    return {'rows':current().rejection_manifest()}

@app.get('/api/export')
def watch_file_export(capacity:Annotated[int,Query(ge=0,le=5000)]=watch_BASE_CAPACITY,
                unavailable:Annotated[list[str] | None,Query()]=None):
    try:
        key,plan,_ = current().preview(capacity,unavailable or ())
    except ValueError as watch_error:
        raise HTTPException(status_code=422,detail=str(watch_error)) from watch_error
    watch_file = watch_export_plan(plan,key)
    return Response(watch_file.contents,media_type='text/csv; charset=utf-8',headers={
        'Content-Disposition':f'attachment; filename="{watch_file.filename}"','X-Content-SHA256':watch_file.sha256})

@app.post('/api/issue')
def watch_issue(request:watch_Issue):
    report = watch_preview(current(),request)
    if report['fingerprint']!=request.fingerprint:
        raise HTTPException(status_code=409,detail='预览已变更，请重算后签发')
    try:
        watch_entry,watch_created = watch_storage().publish(request.key,request.operator,request.expected_revision,report)
    except (watch_StalePlan,watch_ReplayConflict) as watch_error:
        raise HTTPException(status_code=409,detail=str(watch_error)) from watch_error
    except ValueError as watch_error:
        raise HTTPException(status_code=422,detail=str(watch_error)) from watch_error
    return JSONResponse(watch_entry.public(),status_code=201 if watch_created else 200)

@app.get('/api/issued')
def watch_signed_index():
    watch_book = watch_storage()
    return {'history':watch_book.timeline(),'integrity':watch_verify_receipt_chain(watch_book)}

@app.get('/api/issued/{revision}/review')
def watch_signed_review(revision:int):
    watch_tasks=watch_signed_review_queue(watch_storage(),revision)
    if watch_tasks is None:
        raise HTTPException(status_code=404,detail='签发版本不存在')
    return {'review':watch_tasks}

@app.get('/api/issued/{revision}/totals')
def watch_signed_totals(revision:int):
    watch_result=watch_signed_batch_totals(watch_storage(),revision)
    if watch_result is None:
        raise HTTPException(status_code=404,detail='签发版本不存在')
    return watch_result

@app.get('/api/issued/{revision}')
def watch_signed_revision(revision:int):
    watch_result=watch_storage().revision(revision)
    if watch_result is None:
        raise HTTPException(status_code=404,detail='签发版本不存在')
    return watch_result.public()


@app.get('/api/editions')
def watch_editions():
    session = current()
    return {'incumbent': session.incumbent_edition.describe(),
            'candidate': session.candidate_edition.describe(),
            'rollouts': [item.public() for item in watch_edition_storage().all_rollouts().values()],
            'states': watch_edition_storage().states_overview()}


@app.post('/api/editions/seal')
def watch_seal_edition(request:watch_SealRequest):
    session = current()
    try:
        cutoff = session.clock.scored if request.cutoff is None else datetime.fromisoformat(request.cutoff)
        seal = session.seal_edition_backtest(request.seal_key, cutoff)
        verdicts, summary = session.edition_gate(seal, request.min_coverage, request.tolerance)
        created = watch_edition_storage().save_seal(seal)
    except ValueError as watch_error:
        raise HTTPException(status_code=422, detail=str(watch_error)) from watch_error
    except watch_EditionConflict as watch_error:
        raise HTTPException(status_code=409, detail=str(watch_error)) from watch_error
    return {'seal': seal.public(), 'verdicts': [verdict.public() for verdict in verdicts],
            'summary': summary, 'stored': created}


@app.get('/api/editions/seal/{seal_key}/verify')
def watch_verify_edition(seal_key:str):
    session = current()
    stored = watch_edition_storage().seal_record(seal_key)
    if stored is None:
        raise HTTPException(status_code=404, detail='封存回测不存在')
    seal = session.seal_edition_backtest(seal_key, datetime.fromisoformat(stored['cutoff']))
    if seal.fingerprint != stored['fingerprint']:
        raise HTTPException(status_code=409, detail='封存指纹与当前重放不一致')
    return session.verify_edition_seal(seal)


@app.post('/api/editions/rollout')
def watch_edition_rollout(request:watch_RolloutRequest):
    session = current()
    if request.area not in watch_AREA_NAMES:
        raise HTTPException(status_code=422, detail='工位不存在')
    stored = watch_edition_storage().seal_record(request.seal_key)
    if stored is None:
        raise HTTPException(status_code=404, detail='封存回测不存在')
    store = watch_edition_storage()
    try:
        rollout = store.act(request.area, request.action, request.seal_key,
                            session.candidate_edition.name, session.incumbent_edition.name)
    except watch_EditionStateError as watch_error:
        raise HTTPException(status_code=409, detail=str(watch_error)) from watch_error
    except watch_EditionConflict as watch_error:
        raise HTTPException(status_code=409, detail=str(watch_error)) from watch_error
    except ValueError as watch_error:
        raise HTTPException(status_code=422, detail=str(watch_error)) from watch_error
    return rollout.public()


@app.get('/api/editions/forecast/{reference}')
def watch_edition_forecast(reference:str):
    session = current()
    try:
        result = session.edition_forecast(reference, watch_edition_storage().all_rollouts())
    except KeyError as watch_error:
        raise HTTPException(status_code=404, detail='本批没有该单据') from watch_error
    return {'reference': reference, **result}
