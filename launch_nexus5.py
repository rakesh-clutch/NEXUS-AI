"""Start one local NEXUS dashboard on port 8503, opening Chrome when ready."""
import sys
import os
import subprocess
import time
import socket
from pathlib import Path
from urllib.request import urlopen

ROOT=Path(__file__).resolve().parent
PORT=8503
URL=f"http://127.0.0.1:{PORT}"
os.chdir(ROOT)

def healthy():
    try:
        with urlopen(URL+"/_stcore/health",timeout=1) as r:
            return r.read(32).strip()==b"ok"
    except OSError:
        return False

def browser():
    print("NEXUS V5  |  "+URL,flush=True)
    if "--no-browser" in sys.argv: return
    for key in ("ProgramFiles", "ProgramFiles(x86)", "LOCALAPPDATA"):
        if not os.environ.get(key): continue
        chrome=Path(os.environ[key])/"Google"/"Chrome"/"Application"/"chrome.exe"
        if chrome.is_file():
            try:
                subprocess.Popen([str(chrome),URL])
                return
            except OSError:
                continue
    print("Chrome could not be started. The dashboard is running at "+URL,flush=True)

def main():
    if "--check" in sys.argv:
        import streamlit, nexus5_core
        print("Streamlit",streamlit.__version__)
        print(nexus5_core.docker_ready() or "Docker ready")
        print("Port 8503 health:",healthy())
        return 0
    if healthy():
        browser()
        return 0
    with socket.socket() as sock:
        try: sock.bind(("127.0.0.1",PORT))
        except OSError:
            print("Port 8503 is in use. No other application was stopped.")
            return 1
    cmd=[sys.executable,"-B","-m","streamlit","run","nexus_team_v5.py",
         "--server.address=127.0.0.1","--server.port=8503","--server.headless=true",
         "--server.fileWatcherType=none","--browser.gatherUsageStats=false",
         "--theme.base=dark","--theme.primaryColor=#61eec4","--theme.backgroundColor=#090e17",
         "--theme.secondaryBackgroundColor=#131e2e","--theme.textColor=#e5efff"]
    p=subprocess.Popen(cmd)
    try:
        for _ in range(75):
            if p.poll() is not None: return p.returncode
            if healthy():
                browser()
                break
            time.sleep(.4)
        else:
            print("Startup is taking longer than expected. Open "+URL+" when ready.")
        return p.wait()
    except KeyboardInterrupt:
        if p.poll() is None: p.terminate()
        return 0

if __name__=="__main__":
    sys.exit(main())

