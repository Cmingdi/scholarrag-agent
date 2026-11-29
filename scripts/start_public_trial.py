"""Expose only the authenticated Streamlit frontend via an official Quick Tunnel."""
import argparse
import json
import shutil
import subprocess
from pathlib import Path

import requests

ROOT = Path(__file__).resolve().parents[1]
PID_FILE = ROOT / 'logs' / 'public-tunnel.pid.json'
POWERSHELL = shutil.which('pwsh') or 'powershell.exe'


def recorded_process():
    if not PID_FILE.exists():
        return None
    info = json.loads(PID_FILE.read_text(encoding='utf-8'))
    if info.get('project') != str(ROOT):
        raise RuntimeError('Tunnel record does not belong to this project.')
    pid = int(info['pid'])
    escaped = str(ROOT / 'tools' / 'cloudflared' / 'cloudflared.exe').replace("'", "''")
    check = subprocess.run([POWERSHELL, '-NoProfile', '-NonInteractive', '-Command',
        f"$p=Get-CimInstance Win32_Process -Filter 'ProcessId={pid}'; "
        f"if($p -and $p.ExecutablePath -eq '{escaped}' -and $p.CommandLine -like '*http://127.0.0.1:8501*'){{exit 0}}else{{exit 1}}"], capture_output=True)
    return pid if check.returncode == 0 else None


def check_local():
    base = 'http://127.0.0.1:8000/research'
    mode = requests.get(base + '/auth/mode', timeout=10)
    mode.raise_for_status()
    if mode.json().get('mode') != 'accounts':
        raise RuntimeError('Account mode is required. Restart RAG - All Services after configuring .env.')
    for path in ('/auth/me', '/knowledge-bases'):
        response = requests.get(base + path, timeout=10)
        if response.status_code != 401:
            raise RuntimeError(f'Anonymous protection failed for {path}: {response.status_code}')
    requests.get('http://127.0.0.1:8501/_stcore/health', timeout=10).raise_for_status()
    print('PASS: account mode, anonymous API rejection and frontend health.', flush=True)


def main():
    parser = argparse.ArgumentParser()
    parser.add_argument('--check', action='store_true', help='Verify local authentication without publishing')
    parser.add_argument('--stop', action='store_true', help='Stop only the recorded project tunnel')
    args = parser.parse_args()
    pid = recorded_process()
    if args.stop:
        if pid:
            subprocess.run(['taskkill', '/PID', str(pid), '/T', '/F'], check=True)
        PID_FILE.unlink(missing_ok=True)
        print('Project tunnel stopped (or already stopped).')
        return
    if pid and not args.check:
        raise RuntimeError('This project tunnel is already running. Use --stop before restarting.')
    check_local()
    if args.check:
        return
    executable = ROOT / 'tools' / 'cloudflared' / 'cloudflared.exe'
    if not executable.is_file():
        raise RuntimeError('Verified project-local cloudflared.exe is missing.')
    escaped = str(executable).replace("'", "''")
    verification = subprocess.run([POWERSHELL, '-NoProfile', '-NonInteractive', '-Command',
        f"$s=Get-AuthenticodeSignature -LiteralPath '{escaped}'; "
        "if($s.Status -ne 'Valid' -or $s.SignerCertificate.Subject -notmatch 'Cloudflare'){exit 1}"],
        capture_output=True)
    if verification.returncode:
        raise RuntimeError('Cloudflare publisher signature verification failed; refusing to run.')
    print('Trial URL is printed below. Share only with intended testers. Ctrl+C stops the tunnel.', flush=True)
    child = subprocess.Popen([str(executable), 'tunnel', '--no-autoupdate', '--protocol', 'http2',
        '--url', 'http://127.0.0.1:8501'], cwd=ROOT)
    PID_FILE.parent.mkdir(exist_ok=True)
    PID_FILE.write_text(json.dumps({'project': str(ROOT), 'pid': child.pid}), encoding='utf-8')
    try:
        raise SystemExit(child.wait())
    except KeyboardInterrupt:
        pass
    finally:
        if child.poll() is None:
            child.terminate()
            try:
                child.wait(timeout=10)
            except subprocess.TimeoutExpired:
                child.kill()
        if PID_FILE.exists() and json.loads(PID_FILE.read_text(encoding='utf-8')).get('pid') == child.pid:
            PID_FILE.unlink(missing_ok=True)


if __name__ == '__main__':
    main()
