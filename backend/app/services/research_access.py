"""Assignment access is invitation-scoped; browser users are transport identities."""
import hashlib
from uuid import uuid4
from fastapi import HTTPException
from sqlalchemy import text
from app.services.research_service import encoded, normalize_codes

ACCESS_SQL = """EXISTS (
 SELECT 1 FROM research.invitations inv JOIN research.access_grants g ON g.invitation_id=inv.id
 WHERE inv.enrollment_id=e.id AND g.user_id=:user AND inv.revoked_at IS NULL AND inv.expires_at>now()
)"""

def digest(token):
    return hashlib.sha256(token.encode()).hexdigest()

async def enrollment(db, enrollment_id, user_id, lock=False):
    row = (await db.execute(text("""SELECT e.*,p.participant_number,s.title AS study_title,s.scenario
        FROM research.enrollments e JOIN research.participants p ON p.id=e.participant_id
        JOIN research.studies s ON s.id=e.study_id WHERE e.id=:id AND """ + ACCESS_SQL +
        (" FOR UPDATE OF e" if lock else "")), dict(id=enrollment_id,user=user_id))).mappings().first()
    if not row:
        raise HTTPException(404,"Назначение недоступно. Откройте действующую персональную ссылку.")
    return dict(row)

async def assignment_run(db, user_id, payload):
    assignment = (await db.execute(text("SELECT * FROM research.assignments WHERE id=:id"),
                                   dict(id=payload.assignment_id))).mappings().first()
    if not assignment:
        raise HTTPException(404,"Задание не найдено.")
    e = await enrollment(db,assignment["enrollment_id"],user_id,lock=True)
    if e["study_id"] != payload.study_id:
        raise HTTPException(409,"Задание относится к другому исследованию.")
    # Re-read after the enrollment lock to make double clicks and concurrent devices idempotent.
    assignment = (await db.execute(text("SELECT * FROM research.assignments WHERE id=:id"),
                                   dict(id=payload.assignment_id))).mappings().one()
    if assignment["run_id"]:
        return assignment["run_id"]
    if await db.scalar(text("""SELECT EXISTS(SELECT 1 FROM research.assignments a
        LEFT JOIN research.runs r ON r.id=a.run_id
        WHERE a.enrollment_id=:id AND a.position<:position
          AND (r.id IS NULL OR r.stage NOT IN ('completed','aborted')))"""),
        dict(id=e["id"],position=assignment["position"])):
        raise HTTPException(409,"Сначала завершите предыдущее задание.")
    study = (await db.execute(text("SELECT * FROM research.studies WHERE id=:id FOR SHARE"),
                              dict(id=e["study_id"]))).mappings().one()
    if not study["is_open"]:
        raise HTTPException(409,"Исследование закрыто для новых заданий.")
    if assignment["case_id"] is None:
        # Bind participant-selected conditions atomically before the timed run.
        title=payload.title.strip()
        if not title: raise HTTPException(422,"Введите название товара.")
        codes=normalize_codes(payload.exclusion_codes)
        if study["scenario"]=="comparison" and not codes:
            raise HTTPException(422,"Выберите хотя бы одну E-добавку.")
        selected=[dict(row) for row in (await db.execute(text("""
            SELECT id::text AS ingredient_id,upper(e_code) AS e_code FROM catalog.ingredients
            WHERE is_active AND upper(e_code)=ANY(CAST(:codes AS text[])) ORDER BY e_code
        """),dict(codes=codes))).mappings()]
        if len(selected)!=len(codes): raise HTTPException(422,"Неизвестная E-добавка.")
        case_id=uuid4()
        await db.execute(text("INSERT INTO research.cases(id,title) VALUES(:id,:title)"),dict(id=case_id,title=title))
        await db.execute(text("UPDATE research.assignments SET case_id=:case WHERE id=:id"),dict(case=case_id,id=assignment["id"]))
        await db.execute(text("UPDATE research.enrollments SET exclusions=CAST(:items AS jsonb) WHERE id=:id"),
                         dict(items=encoded(selected),id=e["id"]))
        assignment=dict(assignment,case_id=case_id)
        e["exclusions"]=selected
    run_id = uuid4()  # Server-owned identity; assignment guarantees retry idempotence.
    await db.execute(text("""INSERT INTO research.runs
        (id,study_id,participant_id,case_id,scenario,protocol_version,instruction,consent_version,exclusions,stage,barcode_required)
        VALUES(:id,:study,:participant,:case,:scenario,:version,:instruction,'research-consent-v2',
        CAST(:exclusions AS jsonb),:stage,:barcode)"""),dict(id=run_id,study=e["study_id"],
        participant=e["participant_id"],case=assignment["case_id"],scenario=study["scenario"],
        version=study["protocol_version"],instruction=study["instruction"],exclusions=encoded(e["exclusions"]),
        stage="manual_ready" if study["scenario"]=="comparison" else "app_ready",
        barcode=study["scenario"]=="comparison"))
    await db.execute(text("INSERT INTO research.validations(run_id) VALUES(:id)"),dict(id=run_id))
    await db.execute(text("UPDATE research.assignments SET run_id=:run WHERE id=:id"),
                     dict(run=run_id,id=assignment["id"]))
    return run_id

async def restart_assignment(db, user_id, run_id):
    """Atomically detach a finished pilot run, keeping all old rows and photos archived."""
    assignment=(await db.execute(text("SELECT * FROM research.assignments WHERE run_id=:id"),dict(id=run_id))).mappings().first()
    if not assignment:
        raise HTTPException(404,"Задание недоступно.")
    e=await enrollment(db,assignment["enrollment_id"],user_id,lock=True)
    await db.execute(text("SELECT id FROM research.participants WHERE id=:id FOR UPDATE"),dict(id=e["participant_id"]))
    assignment=(await db.execute(text("SELECT * FROM research.assignments WHERE id=:id FOR UPDATE"),dict(id=assignment["id"]))).mappings().one()
    if assignment["run_id"]!=run_id:
        raise HTTPException(409,"Задание уже перезапущено. Обновите список заданий.")
    run=(await db.execute(text("SELECT * FROM research.runs WHERE id=:id FOR UPDATE"),dict(id=run_id))).mappings().one()
    if run["stage"] not in ("completed","aborted"):
        raise HTTPException(409,"Сначала завершите или прервите проверку.")
    if not await db.scalar(text("SELECT is_open FROM research.studies WHERE id=:id FOR SHARE"),dict(id=e["study_id"])):
        raise HTTPException(409,"Исследование закрыто.")
    # The old CSI belongs to the previous series of checks, not the new one.
    rating=await db.scalar(text("SELECT to_jsonb(s) FROM research.satisfaction s WHERE enrollment_id=:id"),dict(id=e["id"]))
    await db.execute(text("""INSERT INTO research.superseded_runs(run_id,assignment_id,satisfaction)
        VALUES(:run,:assignment,CAST(:rating AS jsonb))"""),
        dict(run=run_id,assignment=assignment["id"],rating=encoded(rating) if rating is not None else None))
    await db.execute(text("DELETE FROM research.satisfaction WHERE enrollment_id=:id"),dict(id=e["id"]))
    await db.execute(text("UPDATE research.assignments SET run_id=NULL,case_id=NULL WHERE id=:id"),dict(id=assignment["id"]))
    if await db.scalar(text("SELECT count(*) FROM research.assignments WHERE enrollment_id=:id"),dict(id=e["id"]))==1:
        await db.execute(text("UPDATE research.enrollments SET exclusions='[]'::jsonb WHERE id=:id"),dict(id=e["id"]))
    return {"enrollment_id":e["id"]}
