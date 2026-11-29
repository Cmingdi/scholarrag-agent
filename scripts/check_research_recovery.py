"""Restore synthetic acceptance data and verify startup reindex recovery."""
import json
import os
import sys
import time
import sqlite3
from pathlib import Path
from uuid import uuid4
from research_backup import backup, restore

root = Path(__file__).resolve().parents[1]
source = Path(json.loads((root / 'logs/research-acceptance.json').read_text(encoding='utf-8'))['test_root'])
if not source.is_relative_to(root / 'data/research-tests'):
    raise RuntimeError('Recovery test may only use the isolated synthetic acceptance directory')
archive = root / 'data/research-tests' / ('backup-' + uuid4().hex + '.zip')
target = root / 'data/research-tests' / ('restored-' + uuid4().hex)
backup(source, archive)
restore(archive, target)
with sqlite3.connect(target / 'catalog.sqlite3') as c:
    # Simulate a worker interrupted while its persisted task was processing.
    pending = c.execute("SELECT id,doc_id FROM jobs WHERE status='queued' LIMIT 1").fetchone()
    c.execute("UPDATE jobs SET status='processing' WHERE id=?", (pending[0],))
    c.execute("UPDATE documents SET status='processing' WHERE id=?", (pending[1],))
try:
    restore(archive, target)
    raise AssertionError('Restore overwrote an existing directory')
except ValueError:
    pass
os.environ.update(RAG_RESEARCH_DATA=str(target), RAG_AUTH_MODE='accounts')
sys.path.insert(0, str(root / 'server'))
from fastapi.testclient import TestClient
from main import app
with TestClient(app, base_url='http://127.0.0.1', client=('127.0.0.1', 50000)) as client:
    logged_in = client.post('/research/auth/login', json={'username': 'test-admin', 'password': 'Synthetic-Only-42!Admin'})
    assert logged_in.status_code == 200, logged_in.text
    headers = {'Authorization': 'Bearer ' + logged_in.json()['token']}
    bases = client.get('/research/knowledge-bases', headers=headers).json()
    kb = next(k['id'] for k in bases if k['name'] == 'Synthetic research acceptance')
    deadline = time.monotonic() + 180
    while True:
        documents = client.get(f'/research/knowledge-bases/{kb}/documents', headers=headers).json()
        assert not any(d['status'] == 'error' for d in documents), documents
        if not any(d['status'] in {'queued', 'processing'} for d in documents): break
        assert time.monotonic() < deadline
        time.sleep(0.5)
    ready = [d['id'] for d in documents if d['status'] == 'ready']
    found = client.post('/research/search', headers=headers, json={'knowledge_base_id': kb, 'document_ids': ready,
        'message': 'primary cohort participants', 'mode': 'compare'})
    assert found.status_code == 200 and {s['doc_id'] for s in found.json()} == set(ready), found.text
result = {'status': 'PASS', 'source': str(source), 'archive': str(archive), 'restored_to': str(target),
          'checks': ['backup manifest hashes', 'refuse overwrite', 'account login after restore', 'interrupted processing task resumes', 'automatic vector rebuild', 'balanced retrieval after recovery']}
(root / 'logs/research-recovery.json').write_text(json.dumps(result, indent=2), encoding='utf-8')
print(json.dumps(result, indent=2))
