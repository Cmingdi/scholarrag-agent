"""Seed only clearly labelled synthetic papers into the new local workbench."""
import json
import time
from pathlib import Path
import requests

root = Path(__file__).resolve().parents[1]
base = 'http://127.0.0.1:8000/research'
deadline = time.monotonic() + 120
while True:
    try:
        mode = requests.get(base + '/auth/mode', timeout=3)
        if mode.ok: break
    except requests.RequestException:
        pass
    if time.monotonic() > deadline: raise RuntimeError('New research API did not start')
    time.sleep(1)
assert mode.json()['mode'] == 'local', 'Demo seeding is restricted to local development mode'
name = '合成示例｜研究设计对照'
bases = requests.get(base + '/knowledge-bases', timeout=10).json()
existing = next((b for b in bases if b['name'] == name), None)
if existing:
    kb = existing['id']
else:
    response = requests.post(base + '/knowledge-bases', json={'name': name}, timeout=10)
    response.raise_for_status(); kb = response.json()['id']
source = Path(json.loads((root / 'logs/research-acceptance.json').read_text(encoding='utf-8'))['test_root'])
assert source.is_relative_to(root / 'data/research-tests')
already_ready = {d['filename'] for d in requests.get(base + f'/knowledge-bases/{kb}/documents', timeout=10).json() if d['status'] == 'ready'}
for filename in ('alpha.pdf', 'beta.pdf'):
    if filename in already_ready:
        continue
    with (source / filename).open('rb') as stream:
        response = requests.post(base + f'/knowledge-bases/{kb}/documents', files={'files': (filename, stream, 'application/pdf')}, timeout=30)
        response.raise_for_status()
deadline = time.monotonic() + 180
while True:
    all_docs = requests.get(base + f'/knowledge-bases/{kb}/documents', timeout=10).json()
    assert not any(d['status'] == 'error' for d in all_docs), all_docs
    docs = [d for d in all_docs if d['status'] == 'ready']
    if len(docs) == 2 and all(d['status'] == 'ready' for d in docs): break
    assert time.monotonic() < deadline
    time.sleep(1)
result = {'knowledge_base_id': kb, 'documents': [{'id': d['id'], 'filename': d['filename']} for d in docs], 'synthetic_only': True}
(root / 'logs/research-demo.json').write_text(json.dumps(result, indent=2), encoding='utf-8')
print(json.dumps(result, indent=2))
