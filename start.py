import os
import shutil
import signal
import subprocess
import sys
import time
import urllib.request
import webbrowser
from pathlib import Path

ROOT = Path(__file__).resolve().parent
WEB = ROOT / "web"


def wait_for(url: str, timeout: float = 20.0) -> bool:
    deadline = time.monotonic() + timeout
    while time.monotonic() < deadline:
        try:
            with urllib.request.urlopen(url, timeout=1.5) as r:
                if r.status == 200:
                    return True
        except Exception:
            time.sleep(0.3)
    return False


def ensure_frontend() -> None:
    if (WEB / "dist" / "index.html").exists():
        return
    npm = shutil.which("npm")
    if not npm:
        print("Warning: web/dist missing and npm not found; API will run without UI.", file=sys.stderr)
        return
    if not (WEB / "node_modules").exists():
        print("Installing frontend dependencies...")
        subprocess.run([npm, "install"], cwd=WEB, check=True)
    print("Building frontend...")
    subprocess.run([npm, "run", "build"], cwd=WEB, check=True)


def main() -> None:
    ensure_frontend()
    print("Starting DocIntel AI on http://localhost:8000 ...")
    proc = subprocess.Popen(
        [sys.executable, "-m", "uvicorn", "backend.app.main:app", "--host", "127.0.0.1", "--port", "8000"],
        cwd=ROOT,
    )

    def shutdown(*_):
        if proc.poll() is None:
            proc.terminate()
            try:
                proc.wait(timeout=5)
            except subprocess.TimeoutExpired:
                proc.kill()
        sys.exit(0)

    signal.signal(signal.SIGINT, shutdown)
    signal.signal(signal.SIGTERM, shutdown)

    if wait_for("http://127.0.0.1:8000/api/health", timeout=15.0):
        print("Ready -> http://localhost:8000")
        if not os.environ.get("NO_BROWSER"):
            webbrowser.open("http://localhost:8000")

    try:
        while proc.poll() is None:
            time.sleep(0.5)
    finally:
        shutdown()


if __name__ == "__main__":
    main()
