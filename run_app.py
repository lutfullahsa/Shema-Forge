import subprocess
import sys
import time
import urllib.request


def wait_for_api(url: str = "http://localhost:8000/health", timeout: int = 15) -> bool:
    deadline = time.time() + timeout
    while time.time() < deadline:
        try:
            with urllib.request.urlopen(url, timeout=2) as resp:
                if resp.status == 200:
                    return True
        except Exception:
            time.sleep(0.5)
    return False


if __name__ == "__main__":
    print("Starting SchemaForge Backend API...")
    api_proc = subprocess.Popen(
        [sys.executable, "-m", "uvicorn", "app.main:app", "--host", "0.0.0.0", "--port", "8000"],
        stdout=subprocess.DEVNULL,
        stderr=subprocess.STDOUT,
    )

    try:
        if wait_for_api():
            print("Backend API is online. Launching SchemaForge Dashboard...")
            subprocess.run([sys.executable, "-m", "streamlit", "run", "ui/dashboard.py"], check=False)
        else:
            print("Error: Backend API failed to start within timeout.")
    finally:
        api_proc.terminate()
        api_proc.wait()
