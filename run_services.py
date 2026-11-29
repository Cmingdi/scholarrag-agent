"""Start both local services using the current project interpreter."""
import socket
import argparse
import json
import os
import subprocess
import shutil
import sys
import time
from pathlib import Path

ROOT = Path(__file__).resolve().parent
PID_FILE = ROOT / 'logs' / 'services.pid.json'


def stop_services():
    if not PID_FILE.exists():
        raise SystemExit('No managed launcher record. Stop the existing PyCharm run configuration instead.')
    info = json.loads(PID_FILE.read_text(encoding='utf-8'))
    if info.get('project') != str(ROOT):
        raise SystemExit('Launcher record does not belong to this project.')
    pid = int(info['pid'])
    script = str(ROOT / 'run_services.py').replace("'", "''")
    command = (f"$p=Get-CimInstance Win32_Process -Filter 'ProcessId={pid}'; "
               f"if($p -and $p.CommandLine -like '*{script}*'){{taskkill /PID {pid} /T /F}}"
               "else{Write-Output 'Recorded launcher is no longer active; no process was stopped.'}")
    subprocess.run([shutil.which('pwsh') or 'powershell.exe', '-NoProfile', '-NonInteractive', '-Command', command], check=True)
    PID_FILE.unlink(missing_ok=True)


def main():
    # Project-process CPU budget; does not change Windows/system environment.
    os.environ.setdefault('OMP_NUM_THREADS','4')
    os.environ.setdefault('MKL_NUM_THREADS','4')
    parser = argparse.ArgumentParser()
    parser.add_argument('--stop', action='store_true', help='Stop only this project managed launcher and its children')
    args = parser.parse_args()
    if args.stop:
        stop_services()
        return
    for port in (8000, 8501):
        with socket.socket() as sock:
            if sock.connect_ex(('127.0.0.1', port)) == 0:
                raise SystemExit(f'Port {port} is occupied. Stop the existing service first.')
    children = []
    PID_FILE.parent.mkdir(exist_ok=True)
    PID_FILE.write_text(json.dumps({'pid': os.getpid(), 'project': str(ROOT)}), encoding='utf-8')
    try:
        commands = [
            ([sys.executable, '-X', 'faulthandler', '-m', 'uvicorn', 'main:app', '--host', '127.0.0.1', '--port', '8000'], ROOT / 'server'),
            ([sys.executable, '-m', 'streamlit', 'run', 'app.py', '--server.address=127.0.0.1',
              '--server.port=8501', '--server.headless=true', '--browser.gatherUsageStats=false'], ROOT / 'client'),
        ]
        for command, cwd in commands:
            children.append(subprocess.Popen(command, cwd=cwd))
        print('Frontend: http://127.0.0.1:8501  API: http://127.0.0.1:8000/docs', flush=True)
        while all(child.poll() is None for child in children):
            time.sleep(0.5)
        for child in children:
            if child.returncode:
                raise SystemExit(child.returncode)
    except KeyboardInterrupt:
        pass
    finally:
        for child in children:
            if child.poll() is None:
                subprocess.run(['taskkill', '/PID', str(child.pid), '/T', '/F'], capture_output=True)
        if PID_FILE.exists() and json.loads(PID_FILE.read_text(encoding='utf-8')).get('pid') == os.getpid():
            PID_FILE.unlink(missing_ok=True)


if __name__ == '__main__':
    main()
