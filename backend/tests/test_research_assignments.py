"""New research protocol exercised against disposable PostgreSQL only."""
import asyncio
import os
import unittest
from datetime import datetime, timezone, timedelta
from types import SimpleNamespace
from uuid import UUID, uuid4
from unittest.mock import AsyncMock,patch

from fastapi import HTTPException
from app.api.identity_dependencies import guest_user,guest_write
from app.schemas.research import StageInput
from app.schemas.scan import BarcodeScanResponse
from app.services.research_service import transition
from app.services.research_export import sheets
from app.db.initialize import SCHEMAS,DB_DIR
import test_ocr_ml_update as ocr_fixture

class AssignmentRulesTests(unittest.TestCase):
    def test_barcode_is_after_ocr_and_legacy_stays_unchanged(self):
        now=datetime.now(timezone.utc)
        run=dict(revision=0,stage="app_active",exclusions=[],app_started_at=now-timedelta(seconds=5))
        payload=StageInput(revision=0,action="finish_app")
        self.assertEqual(transition(run,payload,now)["stage"],"labeling")
        self.assertEqual(transition({**run,"barcode_required":True},payload,now)["stage"],"barcode_ready")
        with self.assertRaises(HTTPException):
            transition({**run,"stage":"manual_active","barcode_required":True},StageInput(revision=0,action="start_barcode"),now)
        changes=transition({**run,"stage":"barcode_active","barcode_started_at":now-timedelta(seconds=6)},
                           StageInput(revision=0,action="finish_barcode"),now)
        self.assertEqual(changes["barcode_duration_ms"],6000)
        self.assertEqual(changes["stage"],"labeling")

    def test_export_does_not_multiply_participant_rating_by_labels(self):
        base=dict(id="r1",participant_id="p",participant_number=127,photos=[],attempts=[],audit=[],validation=None,
                  satisfaction=dict(participant_id="p",score=0),barcode_attempts=[dict(id="b",status="composition_missing")])
        result=sheets([base,{**base,"id":"r2"}])
        self.assertEqual(len(result["satisfaction"]),1)
        self.assertEqual(result["satisfaction"][0]["score"],0)
        self.assertEqual(len(result["barcode_attempts"]),2)
        self.assertNotIn("satisfaction",result["runs"][0])

@unittest.skipUnless(os.environ.get("TOXICHECK_BOOTSTRAP_TEST")=="1","Disposable local PostgreSQL")
class AssignmentDatabaseTests(unittest.IsolatedAsyncioTestCase):
    cleanup_database=ocr_fixture.OcrDatabaseTests.cleanup_database

    async def asyncSetUp(self):
        await ocr_fixture.OcrDatabaseTests.asyncSetUp(self)
        admin_id=await self.conn.fetchval("INSERT INTO public.users(role) VALUES('admin') RETURNING id")
        self.actor.user.id=admin_id
        self.users=[await self.conn.fetchval("INSERT INTO public.users DEFAULT VALUES RETURNING id") for _ in range(3)]
        self.guest=SimpleNamespace(user=SimpleNamespace(id=self.users[0]),csrf="test")
        self.app.dependency_overrides[guest_user]=lambda:self.guest
        self.app.dependency_overrides[guest_write]=lambda:self.guest
        for path in ("app.api.routes.research_assignments.throttle","app.api.routes.research_barcode.throttle","app.api.routes.research.throttle"):
            p=patch(path,AsyncMock());p.start();self.addCleanup(p.stop)
        self.study=uuid4()
        await self.conn.execute("""INSERT INTO research.studies(id,title,instruction,scenario,protocol_version,is_open)
            VALUES($1,'Study','Read label','comparison','2',true)""",self.study)
        self.cases=[uuid4(),uuid4()]
        for i,id in enumerate(self.cases):
            await self.conn.execute("INSERT INTO research.cases(id,title) VALUES($1,$2)",id,"Label "+str(i+1))
        self.eid=str(uuid4())
        self.payload=dict(id=self.eid,study_id=str(self.study),case_ids=list(map(str,self.cases)),exclusion_codes=["E216"])
        r=await self.client.post("/api/admin/research/enrollments",json=self.payload)
        self.assertEqual(r.status_code,200,r.text)
        self.pid=r.json()["participant_id"]
        self.invite=(await self.client.post("/api/admin/research/enrollments/"+self.eid+"/invitation",json={})).json()["token"]
        await self.exchange()

    async def exchange(self):
        r=await self.client.post("/api/research/invitations/exchange",json={"token":self.invite})
        self.assertEqual(r.status_code,200,r.text)
        self.detail=(await self.client.get("/api/research/enrollments/"+self.eid)).json()

    async def start(self,index=0):
        return await self.client.post("/api/research/runs",json=dict(id=str(uuid4()),study_id=str(self.study),
            assignment_id=self.detail["tasks"][index]["id"],title="Client cannot change assigned label",consent=True))

    async def test_participant_selects_product_and_codes_before_run(self):
        enrollment_id=str(uuid4())
        payload=dict(id=enrollment_id,study_id=str(self.study))
        response=await self.client.post("/api/admin/research/enrollments",json=payload)
        self.assertEqual(response.status_code,200,response.text)
        participant_id=response.json()["participant_id"]
        token=(await self.client.post("/api/admin/research/enrollments/"+enrollment_id+"/invitation",json={})).json()["token"]
        self.assertEqual((await self.client.post("/api/research/invitations/exchange",json={"token":token})).status_code,200)
        detail=(await self.client.get("/api/research/enrollments/"+enrollment_id)).json()
        self.assertEqual(len(detail["tasks"]),1)
        self.assertIsNone(detail["tasks"][0]["case_id"])
        self.assertEqual(detail["exclusions"],[])
        body=dict(id=str(uuid4()),study_id=str(self.study),assignment_id=detail["tasks"][0]["id"],consent=True)
        url="/api/research/runs"
        self.assertEqual((await self.client.post(url,json={**body,"title":"Bread","exclusion_codes":[]})).status_code,422)
        self.assertEqual((await self.client.post(url,json={**body,"title":"Bread","exclusion_codes":["E999"]})).status_code,422)
        response=await self.client.post(url,json={**body,"title":"Хлеб ржаной","exclusion_codes":["E216"]})
        self.assertEqual(response.status_code,200,response.text)
        run=response.json()
        self.assertEqual(str(run["participant_id"]),str(participant_id))
        self.assertEqual([item["e_code"] for item in run["exclusions"]],["E216"])
        self.assertEqual(await self.conn.fetchval("SELECT title FROM research.cases WHERE id=$1",UUID(run["case_id"])),"Хлеб ржаной")
        retry=await self.client.post(url,json={**body,"title":"Другое","exclusion_codes":[]})
        self.assertEqual(retry.json()["id"],run["id"])
        again=await self.client.post("/api/admin/research/enrollments",json=payload)
        self.assertEqual(again.status_code,200,again.text)

    async def test_multi_device_identity_order_idempotence_and_revocation(self):
        self.assertEqual(len(self.detail["tasks"]),2)
        self.assertIsInstance(self.detail["participant_number"],int)
        self.assertEqual((await self.start(1)).status_code,409)
        r=await self.start();self.assertEqual(r.status_code,200,r.text)
        run=r.json();self.assertEqual(run["case_id"],str(self.cases[0]))
        again=await self.start();self.assertEqual(again.json()["id"],run["id"])
        self.guest.user.id=self.users[1]
        self.assertEqual((await self.client.get("/api/research/runs/"+run["id"])).status_code,404)
        await self.exchange()
        other=(await self.client.get("/api/research/runs/"+run["id"])).json()
        self.assertEqual(other["participant_id"],self.pid)
        self.assertEqual(other["participant_number"],self.detail["participant_number"])
        r=await self.client.post("/api/admin/research/enrollments",json=self.payload)
        self.assertEqual(r.status_code,200,r.text)
        self.assertEqual(await self.conn.fetchval("SELECT count(*) FROM research.participants"),1)
        self.assertEqual(await self.conn.fetchval("SELECT count(*) FROM research.assignments"),2)
        await self.client.delete("/api/admin/research/enrollments/"+self.eid+"/invitation")
        self.assertEqual((await self.client.get("/api/research/runs/"+run["id"])).status_code,404)
        self.assertEqual((await self.client.post("/api/research/invitations/exchange",json={"token":self.invite})).status_code,404)

    async def test_final_timings_follow_csi_and_use_accepted_attempts(self):
        for index in (0,1):
            response=await self.start(index)
            self.assertEqual(response.status_code,200,response.text)
            rid=UUID(response.json()["id"])
            await self.conn.execute("""UPDATE research.runs SET stage='completed',manual_duration_ms=48000,
                app_duration_ms=19000,app_finished_at=now(),barcode_finished_at=now() WHERE id=$1""",rid)
            pid=uuid4()
            await self.conn.execute("""INSERT INTO research.photos(id,run_id,storage_key,mime_type,sha256,size_bytes)
                VALUES($1,$2,$3,'image/png','test',100)""",pid,rid,str(pid))
            old,final=uuid4(),uuid4()
            await self.conn.execute("""INSERT INTO research.attempts(id,run_id,photo_id,status,app_version,pipeline_version,catalog_version,capture_source,
                app_e2e_ms,displayed_at,result,started_at)
                VALUES($1,$3,$4,'success','a','p','c','file',9000,now(),'{"analysis":{"matched":[]}}',now()-interval '2 seconds'),
                ($2,$3,$4,'success','a','p','c','file',11000,now(),'{"analysis":{"matched":[]}}',now())""",old,final,rid,pid)
            bid=uuid4()
            await self.conn.execute("""INSERT INTO research.barcode_attempts(id,run_id,status,app_e2e_ms,displayed_at,result)
                VALUES($1,$2,'product_not_found',500,now(),NULL)""",bid,rid)
            await self.conn.execute("UPDATE research.runs SET selected_attempt_id=$2,selected_barcode_attempt_id=$3 WHERE id=$1",rid,final,bid)
        path="/api/research/enrollments/"+self.eid
        before=(await self.client.get(path)).json()
        self.assertTrue(before["rating_available"])
        self.assertNotIn("timings",before["tasks"][0])
        self.assertEqual((await self.client.post(path+"/rating",json={"score":8})).status_code,200)
        after=(await self.client.get(path)).json()
        for task in after["tasks"]:
            self.assertEqual(task["timings"]["ocr_e2e_ms"],11000)
            self.assertIsNone(task["timings"]["barcode_e2e_ms"])
            self.assertEqual(task["timings"]["manual_duration_ms"],48000)
            self.assertEqual(task["timings"]["app_duration_ms"],19000)

    async def test_satisfaction_after_tasks_once_globally_and_zero_is_a_real_rating(self):
        path="/api/research/enrollments/"+self.eid+"/rating"
        self.assertEqual((await self.client.post(path,json={"score":8})).status_code,409)
        for index in (0,1):
            r=await self.start(index);self.assertEqual(r.status_code,200,r.text)
            await self.conn.execute("UPDATE research.runs SET stage='completed' WHERE id=$1",UUID(r.json()["id"]))
        for score,status in ((0,200),(0,200),(10,409),(-1,422),(11,422),(2.5,422)):
            r=await self.client.post(path,json={"score":score});self.assertEqual(r.status_code,status,r.text)
        self.assertEqual(await self.conn.fetchval("SELECT count(*) FROM research.satisfaction"),1)
        self.assertIsNone(await self.conn.fetchval("SELECT optional_comment FROM research.satisfaction"))
        self.assertEqual((await self.client.post(path,json={"score":0,"optional_comment":"changed"})).status_code,409)
        # The same participant in another study retains the same number and one rating.
        study=uuid4()
        await self.conn.execute("INSERT INTO research.studies(id,title,instruction,scenario,is_open) VALUES($1,'Other','Read','ocr_quality',true)",study)
        r=await self.client.post("/api/admin/research/enrollments",json={**self.payload,"id":str(uuid4()),"study_id":str(study),"participant_id":self.pid})
        self.assertEqual(r.status_code,200,r.text)
        self.assertEqual(await self.conn.fetchval("SELECT count(*) FROM research.participants"),1)

    async def test_restart_archives_old_run_and_rating_and_allows_new_selection(self):
        for index in (0,1):
            r=await self.start(index);self.assertEqual(r.status_code,200,r.text)
            await self.conn.execute("UPDATE research.runs SET stage='completed' WHERE id=$1",UUID(r.json()["id"]))
            if index==0: old=r.json()
        rating="/api/research/enrollments/"+self.eid+"/rating"
        self.assertEqual((await self.client.post(rating,json={"score":8})).status_code,200)
        url="/api/research/runs/"+old["id"]+"/restart"
        self.guest.user.id=self.users[1]
        self.assertEqual((await self.client.post(url,json={})).status_code,404)
        self.guest.user.id=self.users[0]
        response=await self.client.post(url,json={})
        self.assertEqual(response.status_code,200,response.text)
        self.assertEqual((await self.client.post(url,json={})).status_code,404)
        self.assertEqual((await self.client.get("/api/research/runs/"+old["id"])).status_code,404)
        self.assertEqual((await self.client.get("/api/admin/research/runs/"+old["id"])).status_code,404)
        self.assertEqual(await self.conn.fetchval("SELECT count(*) FROM research.superseded_runs"),1)
        self.assertEqual(await self.conn.fetchval("SELECT count(*) FROM research.runs"),2)
        self.assertEqual(await self.conn.fetchval("SELECT count(*) FROM research.satisfaction"),0)
        self.assertEqual((await self.client.post(rating,json={"score":9})).status_code,409)
        detail=(await self.client.get("/api/research/enrollments/"+self.eid)).json()
        self.assertEqual(detail["participant_number"],self.detail["participant_number"])
        self.assertIsNone(detail["tasks"][0]["run_id"])
        self.assertIsNone(detail["tasks"][0]["case_id"])
        self.assertFalse(detail["rating_available"])
        fresh=await self.client.post("/api/research/runs",json=dict(id=str(uuid4()),study_id=str(self.study),
            assignment_id=detail["tasks"][0]["id"],title="New product",exclusion_codes=["E216"],consent=True))
        self.assertEqual(fresh.status_code,200,fresh.text)
        self.assertNotEqual(fresh.json()["id"],old["id"])
        self.assertEqual(fresh.json()["stage"],"manual_ready")
        listing=(await self.client.get("/api/admin/research/runs")).json()
        self.assertEqual(listing["total"],2)
        self.assertNotIn(old["id"],[row["id"] for row in listing["items"]])
        export=await self.client.get("/api/admin/research/export?excel=false")
        self.assertEqual(export.status_code,200,export.text if export.status_code!=200 else "")
        import io,zipfile
        with zipfile.ZipFile(io.BytesIO(export.content)) as z:
            self.assertNotIn(old["id"],z.read("experiment.json").decode())

    async def test_export_exclusion_is_reversible_and_preserves_run_and_photos(self):
        import io, json, zipfile
        from openpyxl import load_workbook
        ids=[]
        for index in (0,1):
            response=await self.start(index)
            self.assertEqual(response.status_code,200,response.text)
            rid=UUID(response.json()["id"])
            ids.append(rid)
            await self.conn.execute("UPDATE research.runs SET stage='completed' WHERE id=$1",rid)
            photo=uuid4()
            await self.conn.execute("""INSERT INTO research.photos(id,run_id,storage_key,mime_type,sha256,size_bytes)
                VALUES($1,$2,$3,'image/png','test',1)""",photo,rid,str(photo))
        rid,other=ids
        url="/api/admin/research/runs/"+str(rid)
        listing=(await self.client.get("/api/admin/research/runs")).json()
        self.assertEqual(listing["excluded"],0)
        revision=await self.conn.fetchval("SELECT revision FROM research.runs WHERE id=$1",rid)
        before=(await self.client.get(url)).json()["validation"]
        response=await self.client.put(url+"/export-exclusion",json={"excluded":True,"reason":"Тестовый прогон"})
        self.assertEqual(response.status_code,200,response.text)
        self.assertTrue(response.json()["export_excluded"])
        listing=(await self.client.get("/api/admin/research/runs")).json()
        self.assertEqual((listing["total"],listing["excluded"]),(2,1))
        self.assertEqual((await self.client.get(url)).json()["validation"],before)
        self.assertEqual(await self.conn.fetchval("SELECT revision FROM research.runs WHERE id=$1",rid),revision)
        self.assertEqual(await self.conn.fetchval("SELECT count(*) FROM research.photos WHERE run_id=$1",rid),1)
        self.assertEqual(await self.conn.fetchval("SELECT count(*) FROM research.audit_events WHERE run_id=$1 AND event='export_exclusion_changed'",rid),1)
        self.assertNotIn("export_exclusion_reason",(await self.client.get("/api/research/runs/"+str(rid))).json())
        export=await self.client.get("/api/admin/research/export?include_photos=true")
        self.assertEqual(export.status_code,200)
        with zipfile.ZipFile(io.BytesIO(export.content)) as archive:
            for name in ("data.json","experiment.json","photos_manifest.json","runs.csv","checks.csv","validations.csv","photos.csv"):
                data=archive.read(name).decode("utf-8-sig")
                self.assertNotIn(str(rid),data,name)
            self.assertEqual([x["id"] for x in json.loads(archive.read("data.json"))],[str(other)])
            self.assertEqual([x["run_id"] for x in json.loads(archive.read("photos_manifest.json"))],[str(other)])
            workbook=load_workbook(io.BytesIO(archive.read("research.xlsx")),read_only=True)
            self.assertFalse(any(str(rid) in str(cell) for sheet in workbook for row in sheet.values for cell in row))
            workbook.close()
        migration=DB_DIR/'migrations/20261219_research_export_exclusion.sql'
        await self.conn.execute(migration.read_text(encoding="utf-8"))
        self.assertTrue(await self.conn.fetchval("SELECT export_excluded FROM research.runs WHERE id=$1",rid))
        response=await self.client.put(url+"/export-exclusion",json={"excluded":False})
        self.assertEqual(response.status_code,200,response.text)
        self.assertFalse(response.json()["export_excluded"])
        self.assertEqual(response.json()["export_exclusion_reason"],"")
        export=await self.client.get("/api/admin/research/export?excel=false")
        self.assertEqual(export.status_code,200)
        with zipfile.ZipFile(io.BytesIO(export.content)) as archive:
            self.assertEqual({x["id"] for x in json.loads(archive.read("data.json"))},{str(rid),str(other)})

    async def test_optional_rating_comment_saved_once(self):
        for index in (0,1):
            r=await self.start(index)
            await self.conn.execute("UPDATE research.runs SET stage='completed' WHERE id=$1",UUID(r.json()["id"]))
        path="/api/research/enrollments/"+self.eid+"/rating"
        for _ in range(2):
            r=await self.client.post(path,json={"score":8,"optional_comment":" Удобно "})
            self.assertEqual(r.status_code,200,r.text)
        self.assertEqual(await self.conn.fetchval("SELECT optional_comment FROM research.satisfaction"),"Удобно")
        self.assertEqual((await self.client.post(path,json={"score":8,"optional_comment":"changed"})).status_code,409)

    async def test_barcode_stages_outcomes_retries_and_explicit_interruption(self):
        run=(await self.start()).json();runid=run["id"]
        path="/api/research/runs/"+runid
        attempt=str(uuid4())
        self.assertEqual((await self.client.post(path+"/barcode/attempts",json={"id":attempt})).status_code,409)
        # Simulate completed Manual/OCR measurements; API transitions still guard the new stage.
        await self.conn.execute("UPDATE research.runs SET stage='barcode_ready' WHERE id=$1",UUID(runid))
        r=await self.client.post(path+"/stage",json={"revision":0,"action":"start_barcode"})
        self.assertEqual(r.status_code,200,r.text)
        self.assertEqual((await self.client.post(path+"/stage",json={"revision":1,"action":"finish_barcode"})).status_code,409)
        for response,outcome in (
            (BarcodeScanResponse(barcode="12345678",productFound=False),"product_not_found"),
            (BarcodeScanResponse(barcode="12345678",productFound=True),"composition_missing"),
            (BarcodeScanResponse(barcode="12345678",productFound=True,ingredientsText="вода"),"service_error"),
        ):
            id=str(uuid4());r=await self.client.post(path+"/barcode/attempts",json={"id":id})
            self.assertEqual(r.status_code,200,r.text)
            url=path+"/barcode/attempts/"+id+"/lookup"
            with patch("app.api.routes.research_barcode.ScanService.scan_barcode",AsyncMock(return_value=response)) as lookup:
                for _ in range(2):
                    r=await self.client.post(url,json={"barcode":"12345678"})
                    self.assertEqual(r.status_code,200,r.text);self.assertEqual(r.json()["status"],outcome)
                self.assertEqual(lookup.await_count,1)
            self.assertIsNotNone(r.json()["lookup_ms"])
            self.assertIs(r.json()["product_found"],response.product_found)
            self.assertIs(r.json()["analysis_success"],False)
            self.assertIs(r.json()["ingredients_available"],bool(response.ingredients_text) if response.product_found else None)
        id=str(uuid4());await self.client.post(path+"/barcode/attempts",json={"id":id})
        await self.client.post(path+"/barcode/attempts/"+id+"/finish",json={"outcome":"interrupted"})
        r=await self.client.post(path+"/stage",json={"revision":1,"action":"finish_barcode"})
        self.assertEqual(r.status_code,200,r.text);self.assertEqual(r.json()["stage"],"labeling")
        self.assertIsNotNone(r.json()["barcode_duration_ms"])
        self.assertEqual(len(r.json()["barcode_attempts"]),4) # internal technical history
        self.assertEqual(r.json()["selected_barcode_attempt_id"],id)
        admin=(await self.client.get("/api/admin/research/runs/"+runid+"?reveal=true")).json()
        self.assertEqual([a["id"] for a in admin["barcode_attempts"]],[id])
        self.assertIsNone(r.json()["manual_duration_ms"]) # Barcode must not fabricate earlier measurements.

    async def test_barcode_timing_excludes_detection_and_keeps_failures_and_legacy_separate(self):
        run=(await self.start()).json();rid=run["id"];path="/api/research/runs/"+rid+"/barcode/attempts"
        await self.conn.execute("UPDATE research.runs SET stage='barcode_active',barcode_started_at=now() WHERE id=$1",UUID(rid))
        async def attempt():
            bid=uuid4()
            self.assertEqual((await self.client.post(path,json={"id":str(bid)})).status_code,200)
            return bid,path+"/"+str(bid)
        bid,url=await attempt()
        self.assertEqual((await self.client.post(url+"/timing",json={"app_e2e_ms":3000})).status_code,409)
        # Controlled server values: 15 s detection and 3 s analysis.
        await self.conn.execute("""UPDATE research.barcode_attempts SET status='success',barcode='12345678',
            detected_at=now(),detection_ms=15000,client_detection_ms=15000,lookup_ms=3000,total_ms=18000,
            finished_at=now(),result='{"analysis":{"verdict":{"title":"Result"}}}'::jsonb WHERE id=$1""",bid)
        self.assertEqual((await self.client.post(url+"/timing",json={"app_e2e_ms":100})).status_code,422)
        self.assertEqual((await self.client.post(url+"/timing",json={"failure_response_ms":18000})).status_code,422)
        for ms,status in ((3000,200),(3000,200),(3001,409)):
            response=await self.client.post(url+"/timing",json={"app_e2e_ms":ms})
            self.assertEqual(response.status_code,status,response.text)
        row=await self.conn.fetchrow("SELECT * FROM research.barcode_attempts WHERE id=$1",bid)
        self.assertEqual(row["app_e2e_ms"],3000);self.assertEqual(row["client_detection_ms"],15000)
        self.assertIsNone(row["client_e2e_ms"]);self.assertIsNone(row["failure_response_ms"])
        self.assertEqual((await self.client.post(url+"/displayed",json={"app_e2e_ms":18000})).status_code,409)
        bid,url=await attempt()
        with patch("app.api.routes.research_barcode.ScanService.scan_barcode",AsyncMock(return_value=BarcodeScanResponse(barcode="12345678",productFound=False))):
            response=await self.client.post(url+"/lookup",json={"barcode":"12345678","client_detection_ms":15000})
        self.assertEqual(response.status_code,200,response.text)
        self.assertEqual(response.json()["client_detection_ms"],15000)
        self.assertEqual((await self.client.post(url+"/timing",json={"app_e2e_ms":3000})).status_code,422)
        self.assertEqual((await self.client.post(url+"/timing",json={"failure_response_ms":18000})).status_code,200)
        row=await self.conn.fetchrow("SELECT * FROM research.barcode_attempts WHERE id=$1",bid)
        self.assertIsNone(row["app_e2e_ms"]);self.assertEqual(row["failure_response_ms"],18000)
        recovered,recovery_url=await attempt()
        self.assertEqual((await self.client.post(recovery_url+"/seen",json={})).status_code,409)
        await self.conn.execute("""UPDATE research.barcode_attempts SET status='success',result='{"analysis":{"verdict":{"title":"Result"}}}'::jsonb WHERE id=$1""",recovered)
        self.assertEqual((await self.client.post(path.rsplit("/barcode/attempts",1)[0]+"/stage",json={"revision":0,"action":"finish_barcode"})).status_code,409)
        self.assertEqual((await self.client.post(recovery_url+"/seen",json={})).status_code,200)
        saved=await self.conn.fetchrow("SELECT * FROM research.barcode_attempts WHERE id=$1",recovered)
        self.assertIsNotNone(saved["displayed_at"]);self.assertIsNone(saved["app_e2e_ms"])
        bid,url=await attempt()
        await self.client.post(url+"/finish",json={"outcome":"no_code"})
        self.assertEqual((await self.client.post(url+"/displayed",json={"app_e2e_ms":18000})).status_code,200)
        self.assertEqual((await self.client.post(url+"/timing",json={"failure_response_ms":18000})).status_code,409)
        row=await self.conn.fetchrow("SELECT * FROM research.barcode_attempts WHERE id=$1",bid)
        self.assertEqual(row["client_e2e_ms"],18000);self.assertIsNone(row["app_e2e_ms"])
        self.assertIsNone(row["failure_response_ms"])

    async def test_personal_validation_preserves_historical_list_and_derives_status(self):
        started=await self.start()
        self.assertEqual(started.status_code,200,started.text)
        rid=UUID(started.json()["id"])
        url="/api/admin/research/runs/"+str(rid)
        photo=uuid4()
        await self.conn.execute("UPDATE research.runs SET stage='completed' WHERE id=$1",rid)
        await self.conn.execute("""INSERT INTO research.photos(id,run_id,storage_key,mime_type,sha256,size_bytes)
            VALUES($1,$2,$3,'image/png','test',100)""",photo,rid,str(photo))
        await self.conn.execute("""UPDATE research.validations SET revision=1,status='confirmed',
            ground_truth_e_codes='["E216","E999"]',verified_label_text='Old reference' WHERE run_id=$1""",rid)
        migration=DB_DIR/'migrations/20261217_research_personal_validation.sql'
        await self.conn.execute(migration.read_text(encoding="utf-8"))
        before=(await self.client.get(url)).json()["validation"]
        self.assertEqual(before["ground_truth_e_codes"],["E216","E999"])
        self.assertIsNone(before["personal_e_answers"])
        self.assertIsNone(before["legacy_ground_truth_e_codes"])
        items=(await self.client.get("/api/admin/research/runs")).json()["items"]
        self.assertTrue(next(x for x in items if x["id"]==str(rid))["legacy_validation"])
        for invalid in ({}, {"E999":"present"}, {"E216":"absent","E999":"present"}):
            rejected=await self.client.put(url+"/validation",json={"revision":1,"personal_e_answers":invalid})
            self.assertEqual(rejected.status_code,422,rejected.text)
        self.assertEqual((await self.client.get(url)).json()["validation"],before)
        for revision, answer, status, codes in ((1,"unknown","clarification",[]),
                                                 (2,"absent","confirmed",[]),
                                                 (3,"present","confirmed",["E216"])):
            request={"revision":revision,"personal_e_answers":{"E216":answer},
                     "status":"confirmed","ground_truth_e_codes":["E999"],"comment":"Independent"}
            saved=await self.client.put(url+"/validation",json=request)
            self.assertEqual(saved.status_code,200,saved.text)
            validation=saved.json()["validation"]
            self.assertEqual(validation["status"],status)
            self.assertEqual(validation["ground_truth_e_codes"],codes)
            self.assertEqual(validation["personal_e_answers"],{"E216":answer})
            self.assertEqual(validation["legacy_ground_truth_e_codes"],["E216","E999"])
            self.assertEqual((await self.client.put(url+"/validation",json=request)).status_code,409)
        await self.conn.execute(migration.read_text(encoding="utf-8"))
        after=(await self.client.get(url)).json()["validation"]
        self.assertEqual(after,validation)
        items=(await self.client.get("/api/admin/research/runs")).json()["items"]
        self.assertFalse(next(x for x in items if x["id"]==str(rid))["legacy_validation"])

    async def test_optional_full_list_clear_does_not_confirm_or_change_personal_truth(self):
        started=await self.start()
        self.assertEqual(started.status_code,200,started.text)
        rid=UUID(started.json()["id"])
        url="/api/admin/research/runs/"+str(rid)
        await self.conn.execute("UPDATE research.runs SET stage='completed' WHERE id=$1",rid)
        await self.conn.execute("""INSERT INTO research.photos(id,run_id,storage_key,mime_type,sha256,size_bytes)
            VALUES($1,$2,$3,'image/png','test',100)""",uuid4(),rid,str(uuid4()))
        await self.conn.execute("""UPDATE research.validations SET revision=1,status='confirmed',
            ground_truth_e_codes='["E216","E999"]',verified_label_text='Old reference' WHERE run_id=$1""",rid)
        cleared=await self.client.put(url+"/validation",json={"revision":1,"full_ground_truth_e_codes":[]})
        self.assertEqual(cleared.status_code,200,cleared.text)
        saved=cleared.json()["validation"]
        self.assertEqual(saved["status"],"unreviewed")
        self.assertEqual(saved["ground_truth_e_codes"],[])
        self.assertEqual(saved["legacy_ground_truth_e_codes"],[])
        self.assertIsNone(saved["personal_e_answers"])
        self.assertEqual(saved["verified_label_text"],"Old reference")
        self.assertEqual((await self.client.put(url+"/validation",json={"revision":1,"full_ground_truth_e_codes":[]})).status_code,409)
        # New personal truth is saved independently of the optional full list.
        reviewed=await self.client.put(url+"/validation",json={"revision":2,
            "personal_e_answers":{"E216":"present"},"full_ground_truth_e_codes":["E999"]})
        self.assertEqual(reviewed.status_code,200,reviewed.text)
        saved=reviewed.json()["validation"]
        self.assertEqual(saved["status"],"confirmed")
        self.assertEqual(saved["ground_truth_e_codes"],["E216"])
        self.assertEqual(saved["legacy_ground_truth_e_codes"],["E999"])
        cleared=await self.client.put(url+"/validation",json={"revision":3,"full_ground_truth_e_codes":[]})
        self.assertEqual(cleared.status_code,200,cleared.text)
        saved=cleared.json()["validation"]
        self.assertEqual(saved["status"],"confirmed")
        self.assertEqual(saved["ground_truth_e_codes"],["E216"])
        self.assertEqual(saved["personal_e_answers"],{"E216":"present"})
        self.assertEqual(saved["legacy_ground_truth_e_codes"],[])
        audit=cleared.json()["audit"]
        self.assertTrue(any(event["event"]=="validation_updated" and
            event["details"].get("before",{}).get("ground_truth_e_codes")==["E216","E999"] for event in audit))

    async def test_migration_repeat_keeps_data_and_rejects_unassigned_creation(self):
        run=(await self.start()).json()
        for name in SCHEMAS:
            await self.conn.execute((DB_DIR/name).read_text(encoding="utf-8"))
        self.assertEqual(await self.conn.fetchval("SELECT count(*) FROM research.assignments"),2)
        self.assertEqual(str(await self.conn.fetchval("SELECT participant_id FROM research.runs WHERE id=$1",UUID(run["id"]))),self.pid)
        self.assertEqual((await self.client.post("/api/research/runs",json=dict(id=str(uuid4()),study_id=str(self.study),title="Unassigned",consent=True))).status_code,422)
        self.assertEqual(await self.conn.fetchval("SELECT count(*) FROM catalog.ingredients"),4)

    async def test_late_barcode_result_cannot_undo_interruption_and_errors_are_distinct(self):
        import httpx
        run=(await self.start()).json();rid=run["id"];path="/api/research/runs/"+rid+"/barcode/attempts"
        await self.conn.execute("UPDATE research.runs SET stage='barcode_active',barcode_started_at=now() WHERE id=$1",UUID(rid))
        bid=str(uuid4());await self.client.post(path,json={"id":bid})
        started,release=asyncio.Event(),asyncio.Event()
        async def delayed(*args,**kwargs):
            started.set();await release.wait()
            return BarcodeScanResponse(barcode="12345678",productFound=True,ingredientsText="вода")
        with patch("app.api.routes.research_barcode.ScanService.scan_barcode",delayed):
            pending=asyncio.create_task(self.client.post(path+"/"+bid+"/lookup",json={"barcode":"12345678"}))
            await asyncio.wait_for(started.wait(),3)
            duplicate=await self.client.post(path+"/"+bid+"/lookup",json={"barcode":"12345678"})
            self.assertEqual(duplicate.json()["status"],"lookup")
            await self.client.post(path+"/"+bid+"/finish",json={"outcome":"interrupted"})
            release.set()
            response=await pending
            self.assertEqual(response.json()["status"],"interrupted")
            self.assertIsNone(response.json()["result"])
        for error,status in ((httpx.ConnectError("private"),"network_error"),(httpx.ReadTimeout("private"),"timeout"),(ValueError("private"),"service_error")):
            bid=str(uuid4());await self.client.post(path,json={"id":bid})
            with patch("app.api.routes.research_barcode.ScanService.scan_barcode",AsyncMock(side_effect=error)):
                response=await self.client.post(path+"/"+bid+"/lookup",json={"barcode":"12345678"})
            self.assertEqual(response.json()["status"],status)
            self.assertNotIn("private",response.text)
