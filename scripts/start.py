"""Local launcher: generate per-run credentials; start both services."""
import os, secrets, subprocess, sys, time
from pathlib import Path
import httpx

ROOT = Path(__file__).resolve().parents[1]
os.chdir(ROOT)
for name in ("DEVTRACK_DEVELOPER_TOKEN","DEVTRACK_REVIEWER_TOKEN","DEVTRACK_INTERNAL_KEY"):
    os.environ.setdefault(name,secrets.token_urlsafe(32))
port=os.environ.get("DEVTRACK_JAVA_PORT","8091")
os.environ.setdefault("DEVTRACK_JAVA_URL","http://127.0.0.1:"+port)
java=subprocess.Popen(["java","java/TrialRunner.java"])
try:
    for _ in range(50):
        if java.poll() is not None:
            raise RuntimeError("Java service exited")
        try:
            httpx.get(os.environ["DEVTRACK_JAVA_URL"]+"/health",timeout=.3,trust_env=False).raise_for_status()
            break
        except httpx.HTTPError:
            time.sleep(.2)
    else:
        raise RuntimeError("Java service failed to start")
    print("Open http://127.0.0.1:8000",flush=True)
    print("Developer token:",os.environ["DEVTRACK_DEVELOPER_TOKEN"],flush=True)
    print("Reviewer token:",os.environ["DEVTRACK_REVIEWER_TOKEN"],flush=True)
    subprocess.run([sys.executable,"-m","uvicorn","app.main:create_app","--factory","--host","127.0.0.1","--port","8000"],check=True)
finally:
    java.terminate()
    java.wait(timeout=10)
