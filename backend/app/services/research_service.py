"""Research sessions: server-owned snapshots and explicit stage transitions."""
import hashlib
import json
import re
from datetime import datetime, timezone
from uuid import UUID, uuid4

from fastapi import HTTPException
from sqlalchemy import text
from sqlalchemy.ext.asyncio import AsyncSession

from app.schemas.research import RunInput, StageInput, ValidationInput
from app.services.research_final import FINAL_PHOTO, final_projection
from app.services.research_validation import personal_review


def utcnow():
    return datetime.now(timezone.utc)


def encoded(value):
    return json.dumps(value, ensure_ascii=False, default=str)


def normalize_codes(codes: list[str]) -> list[str]:
    result = set()
    for code in codes:
        code = re.sub(r'[\s-]', '', code).upper().replace('Е', 'E')
        if not re.fullmatch(r'E\d{3,4}[A-Z]?(?:\([IVX]+\))?', code):
            raise HTTPException(422, f'Некорректный E-код: {code[:40]}')
        result.add(code)
    return sorted(result)


def transition(run: dict, payload: StageInput, now: datetime) -> dict:
    """Pure transition rules; timings are server wall-clock durations, never client claims."""
    if run['revision'] != payload.revision:
        raise HTTPException(409, 'Этап изменился. Обновите проверку перед сохранением.')
    stage, action = run['stage'], payload.action
    valid = {
        'start_manual': 'manual_ready', 'save_manual': 'manual_active', 'finish_manual': 'manual_active',
        'save_external_search': 'app_ready',
        'start_app': 'app_ready', 'save_app': 'app_active', 'finish_app': 'app_active', 'annotate': 'labeling',
    }
    if action == 'abort':
        if stage in ('completed', 'aborted'):
            raise HTTPException(409, 'Проверка уже завершена.')
        changes={'stage': 'aborted', 'error_reason': payload.reason or 'Прервано участником', 'aborted_stage':stage}
        method={'manual_active':'manual','app_active':'app','barcode_active':'barcode'}.get(stage)
        if method and run.get(f'{method}_started_at') is not None:
            changes[f'{method}_finished_at']=now
            changes[f'{method}_duration_ms']=max(0,round((now-run[f'{method}_started_at']).total_seconds()*1000))
        return changes
    # Skipped means never started; a started task must be finished or interrupted.
    if action == 'skip_manual' and stage == 'manual_ready':
        return {'manual_skipped': True, 'stage': 'app_ready'}
    if action == 'skip_app' and stage == 'app_ready' and (run.get('manual_skipped') or run.get('scenario') != 'comparison' or run.get('external_search_used') is not None):
        return {'app_skipped': True, 'stage': 'barcode_ready' if run.get('barcode_required') else 'labeling'}
    if action == 'skip_barcode' and stage == 'barcode_ready' and run.get('barcode_required'):
        return {'barcode_skipped': True, 'stage': 'labeling'}
    if action == 'start_barcode' and stage == 'barcode_ready' and run.get('barcode_required'):
        return {'stage': 'barcode_active', 'barcode_started_at': now}
    if action == 'finish_barcode' and stage == 'barcode_active':
        return {'stage': 'labeling', 'barcode_finished_at': now,
                'barcode_duration_ms': max(0,round((now-run['barcode_started_at']).total_seconds()*1000))}
    if valid.get(action) != stage:
        raise HTTPException(409, 'Этот шаг сейчас недоступен.')
    if action == 'save_app':
        # Compatibility with older clients: acknowledge the legacy draft action
        # without collecting or overwriting historical OCR answers.
        return {}
    if action == 'finish_app':
        # OCR detection is stored on the attempt, not in participant answers.
        return {'app_finished_at': now,
                'app_duration_ms': max(0, round((now - run['app_started_at']).total_seconds() * 1000)),
                'stage': 'barcode_ready' if run.get('barcode_required') else 'labeling',
                'selected_attempt_id': payload.selected_attempt_id}
    if action in ('save_manual', 'finish_manual'):
        keys = {item['e_code'] for item in run['exclusions']}
        if not set(payload.answers).issubset(keys):
            raise HTTPException(422, 'Ответы содержат добавки вне условий проверки.')
        if action == 'finish_manual' and set(payload.answers) != keys:
            raise HTTPException(422, 'Выберите ответ для каждой добавки, включая «Не удалось определить».')
        changes = {'manual_answers': payload.answers}
        if action == 'save_manual' and payload.external_search_used is not None:
            # Older clients may still send this field in a draft.
            changes['external_search_used'] = payload.external_search_used
        if action == 'finish_manual':
            # New clients omit the search response; legacy clients may send it
            # inline. Never delay stopping UTCT to collect the response.
            changes['external_search_used'] = payload.external_search_used
            changes.update({'manual_finished_at': now,
                            'manual_duration_ms': max(0, round((now - run['manual_started_at']).total_seconds() * 1000)),
                            'stage': 'app_ready'})
        return changes
    if action == 'start_manual':
        return {'stage': 'manual_active', 'manual_started_at': now}
    if action == 'save_external_search':
        if run.get('scenario') != 'comparison' or run.get('manual_finished_at') is None:
            raise HTTPException(409, 'Сначала завершите ручную проверку.')
        if payload.external_search_used is None:
            raise HTTPException(422, 'Укажите, использовали ли поиск в интернете.')
        return {'external_search_used': payload.external_search_used}
    if action == 'start_app':
        if run.get('scenario') == 'comparison' and not run.get('manual_skipped') and run.get('external_search_used') is None:
            raise HTTPException(422, 'Сначала ответьте на вопрос об интернет-поиске.')
        return {'stage': 'app_active', 'app_started_at': now}
    if not payload.skip_label and not payload.user_label_text.strip():
        raise HTTPException(422, 'Введите состав или выберите пропуск разметки.')
    return {'stage': 'completed', 'labeling_status': 'skipped' if payload.skip_label else 'done',
            'user_label_text': None if payload.skip_label else payload.user_label_text.strip()}


class ResearchService:
    def __init__(self, db: AsyncSession):
        self.db = db

    async def audit(self, actor, event, run_id=None, details=None):
        await self.db.execute(text('''INSERT INTO research.audit_events(actor_id,event,run_id,details)
            VALUES(:actor,:event,:run,CAST(:details AS jsonb))'''),
            dict(actor=actor, event=event, run=run_id, details=encoded(details or {})))

    async def owned(self, run_id, user_id, lock=False):
        row = (await self.db.execute(text('''SELECT r.* FROM research.runs r
            JOIN research.participants p ON p.id=r.participant_id
            WHERE r.id=:id AND NOT EXISTS (SELECT 1 FROM research.superseded_runs x WHERE x.run_id=r.id) AND ((p.user_id=:user AND NOT EXISTS (SELECT 1 FROM research.assignments legacy_check WHERE legacy_check.run_id=r.id)) OR EXISTS (
             SELECT 1 FROM research.assignments a JOIN research.invitations i ON i.enrollment_id=a.enrollment_id
             JOIN research.access_grants g ON g.invitation_id=i.id
             WHERE a.run_id=r.id AND g.user_id=:user AND i.revoked_at IS NULL AND i.expires_at>now()))''' + (' FOR UPDATE OF r' if lock else '')),
            dict(id=run_id, user=user_id))).mappings().first()
        if not row:
            raise HTTPException(404, 'Проверка не найдена.')
        return dict(row)

    async def detail(self, run_id, user_id=None, admin=False, reveal=False):
        if not admin:
            row = await self.owned(run_id, user_id)
            row.pop('export_excluded', None)
            row.pop('export_exclusion_reason', None)
        else:
            record = (await self.db.execute(text('''SELECT r.*, c.title AS case_title, s.title AS study_title
                FROM research.runs r JOIN research.cases c ON c.id=r.case_id
                JOIN research.studies s ON s.id=r.study_id WHERE r.id=:id AND NOT EXISTS (SELECT 1 FROM research.superseded_runs x WHERE x.run_id=r.id)'''), dict(id=run_id))).mappings().first()
            if not record:
                raise HTTPException(404, 'Проверка не найдена.')
            row = dict(record)
        row['photos'] = [dict(item) for item in (await self.db.execute(text('''
            SELECT id,mime_type,sha256,size_bytes,uploaded_at FROM research.photos WHERE run_id=:id ORDER BY uploaded_at,id
        '''), dict(id=run_id))).mappings()]
        attempts = [dict(item) for item in (await self.db.execute(text('''
            SELECT * FROM research.attempts WHERE run_id=:id ORDER BY started_at,id
        '''), dict(id=run_id))).mappings()]
        if admin and not reveal:
            for attempt in attempts:
                attempt.pop('result', None)
            row.pop('manual_answers', None)
            row.pop('app_answers', None)
        row['attempts'] = attempts
        row['participant_number'] = await self.db.scalar(text('SELECT participant_number FROM research.participants WHERE id=:id'),dict(id=row['participant_id']))
        row['enrollment_id'] = await self.db.scalar(text('SELECT enrollment_id FROM research.assignments WHERE run_id=:id'),dict(id=run_id))
        row['barcode_attempts'] = [dict(item) for item in (await self.db.execute(text(
            'SELECT * FROM research.barcode_attempts WHERE run_id=:id ORDER BY started_at,id'),dict(id=run_id))).mappings()]
        if admin and not reveal:
            for item in row['barcode_attempts']:
                item.pop('result',None)
        if admin:
            rating=(await self.db.execute(text('SELECT s.*,e.study_id FROM research.satisfaction s JOIN research.enrollments e ON e.id=s.enrollment_id WHERE s.participant_id=:id AND e.study_id=:study'),dict(id=row['participant_id'],study=row['study_id']))).mappings().first()
            row['satisfaction']=dict(rating) if rating else None
        if admin:
            validation = (await self.db.execute(text('SELECT * FROM research.validations WHERE run_id=:id'), dict(id=run_id))).mappings().first()
            row['validation'] = dict(validation) if validation else None
            row['audit'] = [dict(item) for item in (await self.db.execute(text('''
                SELECT * FROM research.audit_events WHERE run_id=:id ORDER BY created_at,id
            '''), dict(id=run_id))).mappings()]
        if admin:
            row = final_projection(row)
        return row

    async def create(self, user_id, payload: RunInput):
        if payload.assignment_id:
            from app.services.research_access import assignment_run
            run_id = await assignment_run(self.db,user_id,payload)
            await self.audit(user_id,'assignment_opened',run_id)
            return await self.detail(run_id,user_id)
        # Legacy runs remain readable, but new runs require a study assignment.
        previous=await self.db.scalar(text('SELECT id FROM research.runs WHERE id=:id'),dict(id=payload.id))
        if previous:
            row=await self.owned(payload.id,user_id)
            if row['study_id']!=payload.study_id:
                raise HTTPException(409,'Идентификатор проверки уже использован.')
            return await self.detail(payload.id,user_id)
        raise HTTPException(422,'Для нового задания откройте персональную ссылку организатора.')

    async def change_stage(self, user_id, run_id, payload: StageInput):
        row = await self.owned(run_id, user_id, lock=True)
        changes = transition(row, payload, utcnow())
        if payload.action == 'finish_barcode':
            attempts=list((await self.db.execute(text('SELECT id,status,displayed_at FROM research.barcode_attempts WHERE run_id=:id ORDER BY started_at,id'),dict(id=run_id))).mappings())
            if not attempts or any(a['status'] in ('scanning','lookup') for a in attempts) or (attempts[-1]['status']=='success' and attempts[-1]['displayed_at'] is None):
                raise HTTPException(409,'Завершите попытку проверки штрихкода или отметьте её прерывание.')
            if payload.selected_barcode_attempt_id and payload.selected_barcode_attempt_id != attempts[-1]['id']:
                raise HTTPException(409, 'Появился новый результат штрихкода. Обновите проверку.')
            changes['selected_barcode_attempt_id'] = attempts[-1]['id']
        if payload.action == 'finish_app':
            if await self.db.scalar(text("SELECT EXISTS(SELECT 1 FROM research.attempts WHERE run_id=:id AND status='processing')"),dict(id=run_id)):
                raise HTTPException(409,'Дождитесь завершения активной попытки.')
            attempt = (await self.db.execute(text('SELECT * FROM research.attempts WHERE run_id=:run ORDER BY started_at DESC,id DESC LIMIT 1'),
                                            dict(run=run_id))).mappings().first()
            if not attempt or attempt['status'] == 'processing' or not attempt['displayed_at']:
                raise HTTPException(422, 'Сначала дождитесь отображения результата анализа.')
            if payload.selected_attempt_id and payload.selected_attempt_id != attempt['id']:
                raise HTTPException(409, 'Появился новый результат. Обновите проверку.')
            changes['selected_attempt_id'] = attempt['id']
        if payload.action == 'abort':
            await self.db.execute(text("UPDATE research.barcode_attempts SET status='interrupted',finished_at=now(),analysis_success=false,total_ms=GREATEST(0,round(extract(epoch FROM (now()-started_at))*1000)) WHERE run_id=:id AND status IN ('scanning','lookup')"),dict(id=run_id))
            await self.db.execute(text("UPDATE research.attempts SET status='interrupted',error='Проверка прервана',finished_at=now() WHERE run_id=:id AND status='processing'"), dict(id=run_id))
        params = {'id': run_id}
        setters = []
        for field, value in changes.items():
            is_json = field.endswith('_answers')
            params[field] = encoded(value) if is_json else value
            setters.append(f'{field}=CAST(:{field} AS jsonb)' if is_json else f'{field}=:{field}')
        setters.extend(['revision=revision+1', 'updated_at=now()'])
        await self.db.execute(text('UPDATE research.runs SET ' + ','.join(setters) + ' WHERE id=:id'), params)
        details = {'search_question': 'after_timer' if payload.external_search_used is None else 'legacy_inline'} if payload.action == 'finish_manual' else None
        await self.audit(user_id, payload.action, run_id, details)
        return await self.detail(run_id, user_id)

    async def validate(self, actor, run_id, payload: ValidationInput):
        run = (await self.db.execute(text('SELECT * FROM research.runs r WHERE id=:id AND NOT EXISTS (SELECT 1 FROM research.superseded_runs x WHERE x.run_id=r.id) FOR UPDATE'), dict(id=run_id))).mappings().first()
        if not run:
            raise HTTPException(404, 'Проверка не найдена.')
        current = (await self.db.execute(text('SELECT * FROM research.validations WHERE run_id=:id FOR UPDATE'), dict(id=run_id))).mappings().one()
        if current['revision'] != payload.revision:
            raise HTTPException(409, 'Эталон изменён другим проверяющим. Обновите страницу.')
        personal = run['scenario'] == 'comparison'
        answers = payload.personal_e_answers
        full_codes = (normalize_codes(payload.full_ground_truth_e_codes)
                      if payload.full_ground_truth_e_codes is not None else None)
        if not personal and full_codes is not None:
            raise HTTPException(422, 'Используйте полный эталонный список E-кодов исследования OCR.')
        if personal and answers is None and full_codes is not None:
            # The auxiliary full list can be corrected/cleared independently of a personal review.
            previous_full = current['legacy_ground_truth_e_codes']
            if previous_full is None:
                previous_full = current['ground_truth_e_codes'] if current['personal_e_answers'] is None else []
            status, codes = current['status'], current['ground_truth_e_codes']
            if current['personal_e_answers'] is None and sorted(previous_full) != full_codes:
                # A changed historical reference is not a confirmed negative observation.
                status, codes = 'unreviewed', []
            await self.db.execute(text('''UPDATE research.validations
                SET revision=revision+1,status=:status,ground_truth_e_codes=CAST(:codes AS jsonb),
                legacy_ground_truth_e_codes=CAST(:full AS jsonb),updated_at=now()
                WHERE run_id=:id'''), dict(id=run_id, status=status, codes=encoded(codes), full=encoded(full_codes)))
            await self.audit(actor, 'validation_updated', run_id, {'before': dict(current),
                'after': {'status': status, 'ground_truth_e_codes': codes,
                          'legacy_ground_truth_e_codes': full_codes}, 'action': 'full_list_updated'})
            return await self.detail(run_id, admin=True)
        if personal:
            status, codes = personal_review(run['exclusions'], answers)
            if run['stage'] not in ('completed', 'aborted'):
                raise HTTPException(409, 'Проверка эталона доступна после завершения участником задания.')
            # An independently determined pair requires the original photo of the accepted attempt.
            if status == 'confirmed' or any(a != 'unknown' for a in answers.values()):
                if not await self.db.scalar(text(f'SELECT ({FINAL_PHOTO}) FROM research.runs r WHERE r.id=:id'), dict(id=run_id)):
                    raise HTTPException(422, 'Для подтверждения присутствия или отсутствия нужна исходная фотография.')
        else:
            # The separate full-OCR research retains its original validation interface and rules.
            if answers is not None or payload.status is None:
                raise HTTPException(422, 'Укажите статус и полный эталонный список E-кодов.')
            status, codes = payload.status, normalize_codes(payload.ground_truth_e_codes)
            if status == 'confirmed':
                if run['stage'] not in ('completed', 'aborted'):
                    raise HTTPException(409, 'Подтверждение доступно после завершения участником проверки.')
                if not payload.verified_label_text.strip() or not await self.db.scalar(text('SELECT count(*) FROM research.photos WHERE run_id=:id'), dict(id=run_id)):
                    raise HTTPException(422, 'Для подтверждения нужны фотография и проверенный текст состава.')
        await self.db.execute(text('''UPDATE research.validations SET revision=revision+1,status=:status,
            verified_label_text=:label,ground_truth_e_codes=CAST(:codes AS jsonb),comment=:comment,
            legacy_ground_truth_e_codes=CASE
                WHEN :personal AND CAST(:full AS jsonb) IS NOT NULL THEN CAST(:full AS jsonb)
                WHEN :personal AND personal_e_answers IS NULL AND legacy_ground_truth_e_codes IS NULL
                    AND (revision>0 OR status<>'unreviewed' OR ground_truth_e_codes<>'[]'::jsonb)
                THEN ground_truth_e_codes ELSE legacy_ground_truth_e_codes END,
            personal_e_answers=CAST(:answers AS jsonb),
            reviewer_id=:actor,updated_at=now() WHERE run_id=:id'''),
            dict(id=run_id, status=status, label=payload.verified_label_text.strip(), codes=encoded(codes),
                 comment=payload.comment, actor=actor, personal=personal,
                 full=encoded(full_codes) if full_codes is not None else None,
                 answers=encoded(answers) if answers is not None else None))
        await self.audit(actor, 'validation_updated', run_id, {'before': dict(current),
            'after': {**payload.model_dump(), 'status': status, 'ground_truth_e_codes': codes}})
        return await self.detail(run_id, admin=True)


async def catalog_fingerprint(db: AsyncSession) -> str:
    # Catalog schema version alone is not a content revision. Hash the actual input tables.
    tables = ('ingredients', 'ingredient_aliases', 'ingredient_alias_review', 'ingredient_matches',
              'ingredient_rules', 'regulatory_sources', 'rule_evidence', 'rule_transitions')
    digests = []
    for table in tables:
        digest = await db.scalar(text(f'''SELECT md5(COALESCE(string_agg(h, '' ORDER BY h), ''))
            FROM (SELECT md5(row_to_json(t)::text) AS h FROM catalog.{table} t) rows'''))
        digests.append(digest)
    return 'sha256:' + hashlib.sha256('|'.join(digests).encode()).hexdigest()
