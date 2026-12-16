from datetime import datetime
from pathlib import Path
from tempfile import NamedTemporaryFile
from uuid import UUID, uuid4

from fastapi import APIRouter, Depends, HTTPException, Query
from fastapi.responses import FileResponse
from sqlalchemy import text
from sqlalchemy.ext.asyncio import AsyncSession
from starlette.background import BackgroundTask
from starlette.concurrency import run_in_threadpool

from app.api.identity_dependencies import require_admin, admin_write
from app.db.session import get_annotation_session
from app.schemas.research import StudyInput, StudyState, StudyEdit, StudyArchive, ValidationInput, LinkCaseInput
from app.services.identity import Principal
from app.services.research_service import ResearchService
from app.services.research_storage import photo_path
from app.services.research_export import write_export
from app.services.research_final import FINAL_OCR, FINAL_BARCODE, FINAL_PHOTO

router = APIRouter(dependencies=[Depends(require_admin)])


def filters(study_id=None, participant_id=None, case_id=None, stage=None, validation=None, since=None, until=None, errors=False):
    clauses, params = ['NOT EXISTS (SELECT 1 FROM research.superseded_runs x WHERE x.run_id=r.id)', 'EXISTS (SELECT 1 FROM research.studies active_study WHERE active_study.id=r.study_id AND active_study.archived_at IS NULL)'], {}
    for column, value in [('study_id', study_id), ('participant_id', participant_id), ('case_id', case_id), ('stage', stage)]:
        if value is not None:
            clauses.append(f'r.{column}=:{column}')
            params[column] = value
    if validation:
        clauses.append('v.status=:validation')
        params['validation'] = validation
    if since:
        clauses.append('r.created_at>=:since')
        params['since'] = since
    if until:
        clauses.append('r.created_at<=:until')
        params['until'] = until
    if errors:
        clauses.append(f"(r.stage='aborted' OR EXISTS(SELECT 1 FROM research.attempts WHERE id=({FINAL_OCR}) AND status IN ('error','needs_retake','interrupted')) OR EXISTS(SELECT 1 FROM research.barcode_attempts WHERE id=({FINAL_BARCODE}) AND status NOT IN ('success','scanning','lookup')))")
    return ' AND '.join(clauses), params


def query_filters(study_id: UUID | None = None, participant_id: UUID | None = None, case_id: UUID | None = None,
                  stage: str | None = None, validation: str | None = None,
                  since: datetime | None = None, until: datetime | None = None, errors: bool = False,
                  participant_number: int | None = Query(None,ge=1)):
    where, params = filters(study_id, participant_id, case_id, stage, validation, since, until, errors)
    if participant_number is not None:
        where += ' AND r.participant_id IN (SELECT id FROM research.participants WHERE participant_number=:number)'
        params['number'] = participant_number
    return where,params


@router.get('/studies')
async def studies(archived: bool = False, db: AsyncSession = Depends(get_annotation_session)):
    async with db.begin():
        return [dict(row) for row in (await db.execute(text("""SELECT s.*,
            (SELECT count(*) FROM research.enrollments e WHERE e.study_id=s.id) AS enrollment_count,
            (SELECT count(*) FROM research.runs r WHERE r.study_id=s.id) AS run_count,
            (SELECT count(*) FROM research.photos p JOIN research.runs r ON r.id=p.run_id WHERE r.study_id=s.id) AS photo_count,
            (SELECT count(*) FROM research.runs r WHERE r.study_id=s.id AND r.stage NOT IN ('completed','aborted')
                AND NOT EXISTS (SELECT 1 FROM research.superseded_runs x WHERE x.run_id=r.id)) AS unfinished_count
            FROM research.studies s WHERE (s.archived_at IS NOT NULL)=:archived
            ORDER BY s.created_at DESC,s.id"""), dict(archived=archived))).mappings()]


@router.post('/studies')
async def create_study(payload: StudyInput, admin: Principal = Depends(admin_write), db: AsyncSession = Depends(get_annotation_session)):
    async with db.begin():
        study_id = uuid4()
        await db.execute(text('''INSERT INTO research.studies(id,title,instruction,scenario,protocol_version)
            VALUES(:id,:title,:instruction,:scenario,:protocol_version)'''), {'id': study_id, **payload.model_dump()})
        await ResearchService(db).audit(admin.user.id, 'study_created', details={'study_id': str(study_id), **payload.model_dump()})
        return {'id': study_id}


@router.put('/studies/{study_id}')
async def edit_study(study_id: UUID, payload: StudyEdit, admin: Principal = Depends(admin_write), db: AsyncSession = Depends(get_annotation_session)):
    title, instruction = payload.title.strip(), payload.instruction.strip()
    if not title or not instruction:
        raise HTTPException(422, 'Введите название и инструкцию.')
    async with db.begin():
        previous = (await db.execute(text('SELECT * FROM research.studies WHERE id=:id AND archived_at IS NULL FOR UPDATE'), dict(id=study_id))).mappings().first()
        if not previous:
            raise HTTPException(404, 'Активное исследование не найдено.')
        await db.execute(text('UPDATE research.studies SET title=:title,instruction=:instruction WHERE id=:id'),
                         dict(id=study_id,title=title,instruction=instruction))
        await ResearchService(db).audit(admin.user.id, 'study_edited', details={'study_id': str(study_id),
            'before': {'title': previous['title'], 'instruction': previous['instruction']},
            'after': {'title': title, 'instruction': instruction}})
        return {'saved': True}


@router.post('/studies/{study_id}/archive')
async def archive_study(study_id: UUID, payload: StudyArchive, admin: Principal = Depends(admin_write), db: AsyncSession = Depends(get_annotation_session)):
    async with db.begin():
        study = (await db.execute(text('SELECT archived_at FROM research.studies WHERE id=:id FOR UPDATE'), dict(id=study_id))).mappings().first()
        if not study:
            raise HTTPException(404, 'Исследование не найдено.')
        if study['archived_at'] is not None:
            return {'saved': True}
        # Do not interrupt an expensive analysis already in progress.
        active = await db.scalar(text("""SELECT EXISTS(
            SELECT 1 FROM research.attempts a JOIN research.runs r ON r.id=a.run_id
                WHERE r.study_id=:id AND a.status='processing'
            UNION ALL
            SELECT 1 FROM research.barcode_attempts b JOIN research.runs r ON r.id=b.run_id
                WHERE r.study_id=:id AND b.status IN ('scanning','lookup')
        )"""), dict(id=study_id))
        if active:
            raise HTTPException(409, 'Сначала завершите или прервите активное распознавание OCR/Barcode.')
        await db.execute(text('UPDATE research.studies SET archived_at=now() WHERE id=:id'), dict(id=study_id))
        await ResearchService(db).audit(admin.user.id, 'study_archived', details={'study_id': str(study_id)})
        return {'saved': True}


@router.post('/studies/{study_id}/restore')
async def restore_study(study_id: UUID, admin: Principal = Depends(admin_write), db: AsyncSession = Depends(get_annotation_session)):
    async with db.begin():
        study = (await db.execute(text('SELECT archived_at FROM research.studies WHERE id=:id FOR UPDATE'), dict(id=study_id))).mappings().first()
        if not study:
            raise HTTPException(404, 'Исследование не найдено.')
        if study['archived_at'] is not None:
            await db.execute(text('UPDATE research.studies SET archived_at=NULL WHERE id=:id'), dict(id=study_id))
            await ResearchService(db).audit(admin.user.id, 'study_restored', details={'study_id': str(study_id)})
        return {'saved': True}


@router.put('/studies/{study_id}/state')
async def study_state(study_id: UUID, payload: StudyState, admin: Principal = Depends(admin_write), db: AsyncSession = Depends(get_annotation_session)):
    async with db.begin():
        updated = await db.scalar(text('UPDATE research.studies SET is_open=:open WHERE id=:id AND archived_at IS NULL RETURNING id'), dict(id=study_id, open=payload.is_open))
        if not updated:
            raise HTTPException(404, 'Исследование не найдено.')
        await ResearchService(db).audit(admin.user.id, 'study_state_changed', details={'study_id': str(study_id), **payload.model_dump()})
        return {'saved': True}


@router.get('/runs')
async def runs(query=Depends(query_filters), offset: int = Query(0, ge=0), limit: int = Query(30, ge=1, le=100),
               db: AsyncSession = Depends(get_annotation_session)):
    where, params = query
    async with db.begin():
        total = await db.scalar(text('SELECT count(*) FROM research.runs r JOIN research.validations v ON v.run_id=r.id WHERE ' + where), params)
        rows = (await db.execute(text('''SELECT r.id,r.study_id,r.participant_id,r.case_id,r.scenario,r.stage,r.created_at,
            r.manual_duration_ms,r.app_duration_ms,r.labeling_status,c.title AS case_title,s.title AS study_title,v.status AS validation_status,
            (SELECT participant_number FROM research.participants WHERE id=r.participant_id) AS participant_number,
            CASE WHEN (''' + FINAL_PHOTO + ''') IS NULL THEN 0 ELSE 1 END AS photo_count
            FROM research.runs r JOIN research.validations v ON v.run_id=r.id
            JOIN research.cases c ON c.id=r.case_id JOIN research.studies s ON s.id=r.study_id
            WHERE ''' + where + ' ORDER BY r.created_at DESC,r.id LIMIT :limit OFFSET :offset'),
            {**params, 'limit': limit, 'offset': offset})).mappings()
        return {'items': [dict(row) for row in rows], 'total': total, 'offset': offset, 'limit': limit}


@router.get('/runs/{run_id}')
async def detail(run_id: UUID, reveal: bool = False, admin: Principal = Depends(require_admin), db: AsyncSession = Depends(get_annotation_session)):
    async with db.begin():
        if reveal:
            # A read-access audit, not a modification of the experiment's data.
            if not await db.scalar(text('SELECT id FROM research.runs r WHERE id=:id AND NOT EXISTS (SELECT 1 FROM research.superseded_runs x WHERE x.run_id=r.id)'), dict(id=run_id)):
                raise HTTPException(404, 'Проверка не найдена.')
            await ResearchService(db).audit(admin.user.id, 'analysis_revealed', run_id)
        return await ResearchService(db).detail(run_id, admin=True, reveal=reveal)


@router.put('/runs/{run_id}/validation')
async def validate(run_id: UUID, payload: ValidationInput, admin: Principal = Depends(admin_write), db: AsyncSession = Depends(get_annotation_session)):
    async with db.begin():
        return await ResearchService(db).validate(admin.user.id, run_id, payload)


@router.put('/runs/{run_id}/case')
async def link_case(run_id: UUID, payload: LinkCaseInput, admin: Principal = Depends(admin_write), db: AsyncSession = Depends(get_annotation_session)):
    async with db.begin():
        if not await db.scalar(text('SELECT id FROM research.cases WHERE id=:id'), dict(id=payload.case_id)):
            raise HTTPException(404, 'Этикетка не найдена. Используйте case_id существующей проверки.')
        old = await db.scalar(text('SELECT case_id FROM research.runs r WHERE id=:id AND NOT EXISTS (SELECT 1 FROM research.superseded_runs x WHERE x.run_id=r.id) FOR UPDATE'), dict(id=run_id))
        if not old:
            raise HTTPException(404, 'Проверка не найдена.')
        await db.execute(text('UPDATE research.runs SET case_id=:case,revision=revision+1,updated_at=now() WHERE id=:id'), dict(id=run_id, case=payload.case_id))
        await ResearchService(db).audit(admin.user.id, 'case_linked', run_id, {'before': str(old), 'after': str(payload.case_id)})
        return {'saved': True}


@router.get('/runs/{run_id}/photos/{photo_id}')
async def photo(run_id: UUID, photo_id: UUID, db: AsyncSession = Depends(get_annotation_session)):
    async with db.begin():
        row = (await db.execute(text(f'SELECT p.* FROM research.photos p JOIN research.runs r ON r.id=p.run_id WHERE p.id=:id AND r.id=:run AND NOT EXISTS (SELECT 1 FROM research.superseded_runs x WHERE x.run_id=r.id) AND p.id=({FINAL_PHOTO})'), dict(id=photo_id, run=run_id))).mappings().first()
        if not row or not photo_path(row['storage_key']).is_file():
            raise HTTPException(404, 'Фото недоступно.')
        return FileResponse(photo_path(row['storage_key']), media_type=row['mime_type'], headers={'X-Content-Type-Options': 'nosniff'})


@router.get('/export')
async def export(query=Depends(query_filters), include_photos: bool = False, excel: bool = True,
                 admin: Principal = Depends(require_admin), db: AsyncSession = Depends(get_annotation_session)):
    where, params = query
    async with db.begin():
        await db.execute(text('SET TRANSACTION ISOLATION LEVEL REPEATABLE READ'))
        ids = list((await db.scalars(text('SELECT r.id FROM research.runs r JOIN research.validations v ON v.run_id=r.id WHERE ' + where + ' ORDER BY r.created_at,r.id LIMIT 2001'), params)).all())
        if len(ids) > 2000:
            raise HTTPException(422, 'Выгрузка ограничена 2000 проверок. Уточните фильтры; данные не обрезаются автоматически.')
        service = ResearchService(db)
        details = [await service.detail(id, admin=True, reveal=True) for id in ids]
        photo_ids = [p['id'] for run in details for p in run['photos']]
        photos = [dict(row) for row in (await db.execute(text('SELECT * FROM research.photos WHERE id=ANY(CAST(:ids AS uuid[]))'), dict(ids=photo_ids))).mappings()]
        if include_photos and sum(p['size_bytes'] for p in photos) > 512 * 1024 * 1024:
            raise HTTPException(422, 'Фото занимают более 512 МБ. Уточните фильтры или выгрузите без фотографий.')
        await service.audit(admin.user.id, 'research_export', details={'count': len(ids), 'include_photos': include_photos, 'filters': params})
    with NamedTemporaryFile(suffix='.zip', delete=False) as file:
        target = Path(file.name)
    try:
        await run_in_threadpool(write_export, target, details, photos, include_photos, excel)
    except Exception:
        target.unlink(missing_ok=True)
        raise
    return FileResponse(target, media_type='application/zip', filename='toxicheck-research.zip',
                        background=BackgroundTask(target.unlink, missing_ok=True))
