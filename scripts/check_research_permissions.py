"""Additional role/race checks without PDFs or real model calls."""
import json
import os
import sys
import time
from concurrent.futures import ThreadPoolExecutor
from pathlib import Path
from uuid import uuid4

root = Path(__file__).resolve().parents[1]
folder = root / 'data' / 'research-tests' / ('permissions-' + uuid4().hex)
os.environ.update(RAG_RESEARCH_DATA=str(folder), RAG_AUTH_MODE='accounts',
                  RAG_ADMIN_USERNAME='first-admin', RAG_ADMIN_PASSWORD='Synthetic-First-Admin-123!')
sys.path.insert(0, str(root / 'server'))
from fastapi.testclient import TestClient
from main import app
from core import research_store as catalog

with TestClient(app, base_url='http://127.0.0.1', client=('127.0.0.1', 50000)) as client:
    def login(name, password):
        response = client.post('/research/auth/login', json={'username': name, 'password': password})
        assert response.status_code == 200, response.text
        return {'Authorization': 'Bearer ' + response.json()['token']}
    first = login('first-admin', 'Synthetic-First-Admin-123!')
    first_id = client.get('/research/auth/me', headers=first).json()['id']
    viewer = client.post('/research/users', headers=first, json={'username': 'readonly', 'password': 'Synthetic-Readonly-123!', 'role': 'viewer'}).json()
    second = client.post('/research/users', headers=first, json={'username': 'other-admin', 'password': 'Synthetic-Other-Admin-123!', 'role': 'admin'}).json()
    second_headers = login('other-admin', 'Synthetic-Other-Admin-123!')
    kb = client.post('/research/knowledge-bases', headers=first, json={'name': 'Permission invariants'}).json()['id']
    response = client.put(f'/research/knowledge-bases/{kb}/members', headers=first, json={'username': 'readonly', 'role': 'editor'})
    assert response.status_code == 422, response.text
    # Metadata-only boundary check: all-doc scope is not mistaken for a 20-item selection.
    with catalog.db() as c:
        for i in range(21):
            c.execute('INSERT INTO documents(id,kb_id,filename,sha256,version,status,created,updated) VALUES(?,?,?,?,?,?,?,?)',
                      (uuid4().hex, kb, f'synthetic-{i}.pdf', uuid4().hex, 1, 'ready', time.time(), time.time()))
    assert len(catalog.resolve_scope({'id': first_id, 'role': 'admin'}, kb, None)) == 21
    convo = catalog.save_turn({'id': first_id, 'role': 'admin'}, kb, [], 'qa', None, 'synthetic metadata test',
                              {'answer': 'synthetic answer', 'sources': [], 'receipt': {'strategy': 'synthetic receipt'}})
    restored = client.get(f'/research/conversations/{convo}/messages', headers=first).json()
    assert restored[-1]['receipt']['strategy'] == 'synthetic receipt'
    with ThreadPoolExecutor(max_workers=2) as pool:
        responses = list(pool.map(lambda pair: client.post(f'/research/users/{pair[0]}/disable', headers=pair[1]),
                                  [(second['id'], first), (first_id, second_headers)]))
    assert sum(r.status_code == 200 for r in responses) == 1, [r.status_code for r in responses]
    with catalog.db() as c:
        assert c.execute("SELECT count(*) FROM users WHERE role='admin' AND disabled=0").fetchone()[0] == 1
        disabled = dict(c.execute('SELECT * FROM users WHERE disabled=1').fetchone())
    try:
        catalog.require_base({'id': disabled['id'], 'role': 'admin'}, kb)
        raise AssertionError('Disabled actor snapshot retained access')
    except Exception as error:
        assert getattr(error, 'status_code', None) == 403
result = {'status': 'PASS', 'checks': ['viewer cannot receive write elevation', 'all-doc scope above 20 items remains valid', 'conversation receipt persists and restores', 'concurrent admin disable preserves one admin', 'disabled actor snapshot rejected']}
(root / 'logs/research-permissions.json').write_text(json.dumps(result, indent=2), encoding='utf-8')
print(json.dumps(result, indent=2))
