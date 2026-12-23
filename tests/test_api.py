import os, secrets, socket, subprocess, tempfile, time, unittest
from pathlib import Path
import httpx
from fastapi.testclient import TestClient
from app.main import create_app

DEV={"Authorization":"Bearer developer-test-token"}
REV={"Authorization":"Bearer reviewer-test-token"}

class ApiTests(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        with socket.socket() as s:
            s.bind(("127.0.0.1",0))
            port=s.getsockname()[1]
        cls.url=f"http://127.0.0.1:{port}"
        cls.key=secrets.token_urlsafe(24)
        cls.java=subprocess.Popen(["java",str(Path(__file__).resolve().parents[1]/"java/TrialRunner.java")],
            env={**os.environ,"DEVTRACK_JAVA_PORT":str(port),"DEVTRACK_INTERNAL_KEY":cls.key},
            stdout=subprocess.DEVNULL,stderr=subprocess.DEVNULL)
        cls.addClassCleanup(cls.stop_java)
        for _ in range(80):
            try:
                httpx.get(cls.url+"/health",timeout=.3,trust_env=False).raise_for_status()
                return
            except httpx.HTTPError: time.sleep(.15)
        raise RuntimeError("Java runner did not become healthy")

    @classmethod
    def stop_java(cls):
        cls.java.terminate()
        cls.java.wait(timeout=10)

    def setUp(self):
        tmp=tempfile.TemporaryDirectory()
        self.addCleanup(tmp.cleanup)
        self.app=create_app(Path(tmp.name)/"test.sqlite",{"developer-test-token":("dev","developer"),"reviewer-test-token":("qa","reviewer")},self.url,self.key)
        self.client=TestClient(self.app)
        self.client.__enter__()
        self.addCleanup(self.client.__exit__,None,None,None)

    def create(self):
        r=self.client.post("/tasks",headers=DEV,json={"title":"Validate order total","description":"Implement tax calculation","assignee":"Dev One","priority":1})
        self.assertEqual(r.status_code,201)
        return r.json()["id"]

    def move(self,tid,status,version,headers=DEV):
        return self.client.patch(f"/tasks/{tid}/status",headers=headers,json={"status":status,"version":version})

    def case(self,tid):
        r=self.client.post(f"/tasks/{tid}/cases",headers=DEV,json={"name":"Tax total","expected":"110"})
        self.assertEqual(r.status_code,201)
        return r.json()["id"]

    def trial(self,cid,actual):
        return self.client.post(f"/cases/{cid}/runs",headers=DEV,json={"actual":actual})

    def test_health(self): self.assertEqual(self.client.get("/health").status_code,200)
    def test_auth(self): self.assertEqual(self.client.get("/tasks").status_code,401)
    def test_reviewer_cannot_create(self):
        self.assertEqual(self.client.post("/tasks",headers=REV,json={"title":"Valid title","description":"Valid description","assignee":"Dev","priority":1}).status_code,403)
    def test_validation(self):
        self.assertEqual(self.client.post("/tasks",headers=DEV,json={"title":"x","description":"Too short","assignee":"D","priority":10}).status_code,422)
    def test_not_found(self): self.assertEqual(self.client.get("/tasks/99",headers=DEV).status_code,404)
    def test_stale_version(self):
        tid=self.create()
        self.assertEqual(self.move(tid,"coding",1).status_code,200)
        self.assertEqual(self.move(tid,"testing",1).status_code,409)
    def test_cannot_skip(self): self.assertEqual(self.move(self.create(),"testing",1).status_code,409)
    def test_unauthorized_java(self):
        self.assertEqual(httpx.post(self.url+"/compare",data={"expected":"1","actual":"1"},trust_env=False).status_code,403)
    def test_duplicate_case(self):
        tid=self.create();self.move(tid,"coding",1);self.case(tid)
        self.assertEqual(self.client.post(f"/tasks/{tid}/cases",headers=DEV,json={"name":"Tax total","expected":"110"}).status_code,409)
    def test_persistence_and_full_workflow(self):
        tid=self.create()
        self.assertEqual(self.move(tid,"coding",1).status_code,200)
        cid=self.case(tid)
        self.assertEqual(self.client.post(f"/tasks/{tid}/notes",headers=DEV,json={"kind":"code","body":"Implemented calculation and unit tests."}).status_code,201)
        self.assertEqual(self.move(tid,"testing",2).status_code,200)
        self.assertEqual(self.move(tid,"done",3,REV).status_code,409)
        fail=self.trial(cid,"109");self.assertEqual(fail.json()["verdict"],"FAIL")
        self.assertEqual(self.move(tid,"done",3,REV).status_code,409)
        passed=self.trial(cid,"110");self.assertEqual(passed.json()["verdict"],"PASS")
        self.assertEqual(self.move(tid,"done",3).status_code,403)
        self.assertEqual(self.move(tid,"done",3,REV).status_code,200)
        detail=self.client.get(f"/tasks/{tid}",headers=REV).json()
        self.assertEqual(detail["status"],"done")
        self.assertEqual([r["verdict"] for r in detail["runs"]],["FAIL","PASS"])
        self.assertEqual(detail["events"][-1]["actor"],"qa")

    def test_runner_failure_no_record(self):
        tid=self.create();self.move(tid,"coding",1);cid=self.case(tid);self.move(tid,"testing",2)
        broken=create_app(self.app.state.db.path,{"developer-test-token":("dev","developer")},"http://127.0.0.1:1",self.key)
        with TestClient(broken) as client:
            self.assertEqual(client.post(f"/cases/{cid}/runs",headers=DEV,json={"actual":"110"}).status_code,503)
        self.assertEqual(self.client.get(f"/tasks/{tid}",headers=DEV).json()["runs"],[])

    def test_rework_requires_fresh_trial(self):
        tid=self.create();self.move(tid,"coding",1);cid=self.case(tid)
        self.client.post(f"/tasks/{tid}/notes",headers=DEV,json={"kind":"code","body":"Documented implementation"})
        self.move(tid,"testing",2);self.trial(cid,"110")
        self.move(tid,"coding",3);self.move(tid,"testing",4)
        self.assertEqual(self.move(tid,"done",5,REV).status_code,409)
        self.assertEqual(self.trial(cid,"110").status_code,201)
        self.assertEqual(self.move(tid,"done",5,REV).status_code,200)

    def test_exact_comparison_preserves_whitespace(self):
        tid=self.create();self.move(tid,"coding",1);cid=self.case(tid);self.move(tid,"testing",2)
        self.assertEqual(self.trial(cid,"110 ").json()["verdict"],"FAIL")
