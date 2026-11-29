"""Free live health and static container checks; never performs model inference."""
import json
import os
import shutil
import time
from pathlib import Path
import requests
import yaml

ROOT=Path(__file__).resolve().parents[1]


def main():
    deadline=time.monotonic()+40
    while True:
        try:
            backend=requests.get('http://127.0.0.1:8000/openapi.json',timeout=10);backend.raise_for_status();break
        except requests.RequestException:
            if time.monotonic()>deadline:raise
            time.sleep(.5)
    checks={'backend_version':backend.json()['info']['version'],'docs_status':requests.get('http://127.0.0.1:8000/docs',timeout=15).status_code,
        'frontend_health':requests.get('http://127.0.0.1:8501/_stcore/health',timeout=15).status_code,
        'public_entry':requests.get('https://example.invalid/',timeout=25).status_code,
        'auth_mode':requests.get('http://127.0.0.1:8000/research/auth/mode',timeout=15).json()['mode'],
        'anonymous_scholar_status':requests.get('http://127.0.0.1:8000/research/scholar/sessions',params={'kb_id':'test'},timeout=15).status_code}
    assert checks['backend_version']=='0.5.0' and checks['auth_mode']=='accounts' and checks['anonymous_scholar_status']==401
    assert all(checks[key]==200 for key in ('docs_status','frontend_health'))
    if checks['public_entry'] is not None: assert checks['public_entry']==200
    config=yaml.safe_load((ROOT/'compose.yaml').read_text(encoding='utf-8'));backend_config=config['services']['backend'];front=config['services']['frontend']
    assert not backend_config.get('ports') and front['ports']==['127.0.0.1:8501:8501']
    assert backend_config['environment']['RAG_AUTH_MODE']=='accounts' and not front.get('env_file')
    assert '.env' in (ROOT/'.dockerignore').read_text() and 'USER scholar' in (ROOT/'Dockerfile').read_text()
    checks.update(compose_static_checks='PASS',docker_available=bool(shutil.which('docker')),container_runtime_test='NOT_RUN',paid_model_calls=0)
    (ROOT/'logs/v050-live-health.json').write_text(json.dumps(checks,indent=2),encoding='utf-8');print(json.dumps(checks,indent=2))

if __name__=='__main__':main()
