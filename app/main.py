import os
import secrets
import sqlite3
from contextlib import asynccontextmanager
from pathlib import Path
from typing import Literal
import httpx
from fastapi import FastAPI, Depends, Header, HTTPException
from fastapi.responses import FileResponse
from pydantic import BaseModel, Field, ConfigDict
from app.db import Database
from app.workflow import can_transition, ready_to_close, prioritized

class Payload(BaseModel):
    model_config = ConfigDict(extra="forbid", str_strip_whitespace=True)

class Task(Payload):
    title: str = Field(min_length=4, max_length=120)
    description: str = Field(min_length=8, max_length=2000)
    assignee: str = Field(min_length=2, max_length=60)
    priority: int = Field(ge=1, le=3, strict=True)

class Case(Payload):
    model_config = ConfigDict(extra="forbid", str_strip_whitespace=False)
    name: str = Field(min_length=3, max_length=100)
    expected: str = Field(min_length=1, max_length=1000)

class Run(Payload):
    model_config = ConfigDict(extra="forbid", str_strip_whitespace=False)
    actual: str = Field(max_length=1000)

class Note(Payload):
    kind: Literal["code","query","update","defect"]
    body: str = Field(min_length=3, max_length=2000)

class Move(Payload):
    status: Literal["todo","coding","testing","done"]
    version: int = Field(ge=1, strict=True)

def create_app(db_path=None, tokens=None, java_url=None, internal_key=None):
    db_path = db_path or os.getenv("DEVTRACK_DB", "data/devtrack.sqlite")
    if tokens is None:
        dev = os.getenv("DEVTRACK_DEVELOPER_TOKEN")
        reviewer = os.getenv("DEVTRACK_REVIEWER_TOKEN")
        tokens = {dev: ("developer", "developer"), reviewer: ("reviewer", "reviewer")} if dev and reviewer and dev != reviewer else {}
    internal_key = internal_key or os.getenv("DEVTRACK_INTERNAL_KEY", "")
    java_url = java_url or os.getenv("DEVTRACK_JAVA_URL", "http://127.0.0.1:8091")

    @asynccontextmanager
    async def lifespan(app):
        if not tokens or not internal_key:
            raise RuntimeError("Configure distinct developer/reviewer tokens and an internal key.")
        app.state.db = Database(db_path)
        yield
    app = FastAPI(title="DevTrack 360", version="1.0.0", lifespan=lifespan)

    def identity(authorization: str = Header(default="")):
        if authorization.startswith("Bearer "):
            token = authorization[7:]
            for key, value in tokens.items():
                if secrets.compare_digest(token.encode(), key.encode()):
                    return value
        raise HTTPException(401, "Valid bearer token required")

    def require(actor, role):
        if actor[1] != role:
            raise HTTPException(403, f"{role} role required")

    def task(conn, tid):
        row = conn.execute("SELECT * FROM tasks WHERE id=?", (tid,)).fetchone()
        if not row:
            raise HTTPException(404, "Task not found")
        return dict(row)

    def event(conn, tid, action, actor):
        conn.execute("INSERT INTO events(task_id,action,actor) VALUES (?,?,?)", (tid,action,actor[0]))

    @app.get("/")
    def home():
        return FileResponse(Path(__file__).with_name("dashboard.html"))

    @app.get("/health")
    def health():
        with app.state.db.connect() as conn:
            conn.execute("SELECT 1")
        try:
            r = httpx.get(java_url + "/health", timeout=2, trust_env=False)
            r.raise_for_status()
        except httpx.HTTPError:
            raise HTTPException(503, "Trial runner unavailable")
        return {"status":"ok","database":"ok","trial_runner":"ok"}

    @app.post("/tasks", status_code=201)
    def add_task(data: Task, actor=Depends(identity)):
        require(actor, "developer")
        with app.state.db.connect(True) as conn:
            tid=conn.execute("INSERT INTO tasks(title,description,assignee,priority) VALUES (?,?,?,?)",
                             (data.title,data.description,data.assignee,data.priority)).lastrowid
            event(conn,tid,"created",actor)
            return task(conn,tid)

    @app.get("/tasks")
    def list_tasks(actor=Depends(identity)):
        with app.state.db.connect() as conn:
            return prioritized([dict(r) for r in conn.execute("SELECT * FROM tasks")])

    @app.get("/tasks/{tid}")
    def detail(tid: int, actor=Depends(identity)):
        with app.state.db.connect() as conn:
            result=task(conn,tid)
            for table in ("cases","notes","events"):
                result[table]=[dict(r) for r in conn.execute(f"SELECT * FROM {table} WHERE task_id=? ORDER BY id",(tid,))]
            result["runs"]=[dict(r) for r in conn.execute(
                "SELECT runs.* FROM runs JOIN cases ON cases.id=runs.case_id WHERE task_id=? ORDER BY runs.id",(tid,))]
            return result

    @app.post("/tasks/{tid}/notes", status_code=201)
    def add_note(tid: int, data: Note, actor=Depends(identity)):
        with app.state.db.connect(True) as conn:
            task(conn,tid)
            nid=conn.execute("INSERT INTO notes(task_id,kind,body,author) VALUES (?,?,?,?)",(tid,data.kind,data.body,actor[0])).lastrowid
            event(conn,tid,"note:"+data.kind,actor)
            return {"id":nid}

    @app.post("/tasks/{tid}/cases", status_code=201)
    def add_case(tid: int, data: Case, actor=Depends(identity)):
        require(actor,"developer")
        with app.state.db.connect(True) as conn:
            if task(conn,tid)["status"] not in {"coding","testing"}:
                raise HTTPException(409,"Cases require coding or testing status")
            try:
                cid=conn.execute("INSERT INTO cases(task_id,name,expected) VALUES (?,?,?)",(tid,data.name,data.expected)).lastrowid
            except sqlite3.IntegrityError:
                raise HTTPException(409,"Case name already exists")
            event(conn,tid,"case_created",actor)
            return {"id":cid}

    @app.post("/cases/{cid}/runs", status_code=201)
    def trial(cid: int, data: Run, actor=Depends(identity)):
        require(actor,"developer")
        with app.state.db.connect() as conn:
            row=conn.execute("SELECT * FROM cases WHERE id=?",(cid,)).fetchone()
            if not row:
                raise HTTPException(404,"Case not found")
            case=dict(row)
            current=task(conn,case["task_id"])
            if current["status"]!="testing":
                raise HTTPException(409,"Task must be in testing")
            trial_version=current["version"]
        try:
            response=httpx.post(java_url+"/compare", data={"expected":case["expected"],"actual":data.actual},
                headers={"X-Internal-Key":internal_key}, timeout=3, trust_env=False)
            response.raise_for_status()
            verdict=response.text.strip()
            if verdict not in {"PASS","FAIL"}:
                raise ValueError("Invalid verdict")
        except (httpx.HTTPError, ValueError):
            raise HTTPException(503,"Trial runner unavailable; no result recorded")
        with app.state.db.connect(True) as conn:
            current=task(conn,case["task_id"])
            if current["status"]!="testing" or current["version"]!=trial_version:
                raise HTTPException(409,"Task changed during trial")
            rid=conn.execute("INSERT INTO runs(case_id,actual,verdict,tester,task_version) VALUES (?,?,?,?,?)",(cid,data.actual,verdict,actor[0],trial_version)).lastrowid
            event(conn,case["task_id"],"trial:"+verdict,actor)
            return {"id":rid,"expected":case["expected"],"actual":data.actual,"verdict":verdict}

    @app.patch("/tasks/{tid}/status")
    def move(tid: int, data: Move, actor=Depends(identity)):
        require(actor,"reviewer" if data.status=="done" else "developer")
        with app.state.db.connect(True) as conn:
            current=task(conn,tid)
            if current["version"]!=data.version or not can_transition(current["status"],data.status):
                raise HTTPException(409,"Stale version or invalid status transition")
            if data.status=="done":
                verdicts=[r[0] for r in conn.execute("""SELECT
                    (SELECT verdict FROM runs WHERE case_id=c.id AND task_version=? ORDER BY id DESC LIMIT 1)
                    FROM cases c WHERE task_id=?""",(current["version"],tid))]
                code=conn.execute("SELECT 1 FROM notes WHERE task_id=? AND kind='code'",(tid,)).fetchone()
                if not ready_to_close(verdicts,bool(code)):
                    raise HTTPException(409,"All cases must pass and coding details must be documented")
            conn.execute("UPDATE tasks SET status=?,version=version+1 WHERE id=?",(data.status,tid))
            event(conn,tid,"status:"+data.status,actor)
            return task(conn,tid)
    return app
