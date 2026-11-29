"""Transactional catalog, lexical index, conversations and privacy-minimal audit."""
import hashlib
import json
import os
import re
import sqlite3
import time
from contextlib import contextmanager
from pathlib import Path
from uuid import uuid4

from config.settings import PROJECT_ROOT

DATA_ROOT = Path(os.getenv('RAG_RESEARCH_DATA', str(PROJECT_ROOT / 'data' / 'research'))).resolve()
DB_PATH = DATA_ROOT / 'catalog.sqlite3'


def uid():
    return uuid4().hex


@contextmanager
def db():
    DATA_ROOT.mkdir(parents=True, exist_ok=True)
    connection = sqlite3.connect(DB_PATH, timeout=30)
    connection.row_factory = sqlite3.Row
    connection.execute('PRAGMA foreign_keys=ON')
    try:
        yield connection
        connection.commit()
    except BaseException:
        connection.rollback()
        raise
    finally:
        connection.close()


def initialize():
    with db() as c:
        c.execute('PRAGMA journal_mode=WAL')
        if c.execute('PRAGMA user_version').fetchone()[0] > 1:
            raise RuntimeError('Catalog schema is newer than this application; refusing an unsafe downgrade')
        c.executescript('''
        CREATE TABLE IF NOT EXISTS users(id TEXT PRIMARY KEY, username TEXT UNIQUE NOT NULL,
          password_hash TEXT NOT NULL, role TEXT NOT NULL, created REAL NOT NULL, disabled INTEGER NOT NULL DEFAULT 0);
        CREATE TABLE IF NOT EXISTS tokens(hash TEXT PRIMARY KEY, user_id TEXT NOT NULL REFERENCES users(id), expires REAL NOT NULL);
        CREATE TABLE IF NOT EXISTS login_limits(key TEXT PRIMARY KEY, attempts INTEGER NOT NULL, reset_at REAL NOT NULL);
        CREATE TABLE IF NOT EXISTS knowledge_bases(id TEXT PRIMARY KEY, name TEXT NOT NULL, owner_id TEXT NOT NULL, created REAL NOT NULL);
        CREATE TABLE IF NOT EXISTS members(kb_id TEXT NOT NULL REFERENCES knowledge_bases(id), user_id TEXT NOT NULL,
          role TEXT NOT NULL, PRIMARY KEY(kb_id,user_id));
        CREATE TABLE IF NOT EXISTS documents(id TEXT PRIMARY KEY, kb_id TEXT NOT NULL REFERENCES knowledge_bases(id),
          filename TEXT NOT NULL, sha256 TEXT NOT NULL, version INTEGER NOT NULL, status TEXT NOT NULL,
          pages INTEGER NOT NULL DEFAULT 0, chunks INTEGER NOT NULL DEFAULT 0, error TEXT,
          created REAL NOT NULL, updated REAL NOT NULL, UNIQUE(kb_id,sha256));
        CREATE TABLE IF NOT EXISTS jobs(id TEXT PRIMARY KEY, doc_id TEXT NOT NULL REFERENCES documents(id),
          status TEXT NOT NULL, progress INTEGER NOT NULL DEFAULT 0, error TEXT, created REAL NOT NULL, updated REAL NOT NULL);
        CREATE TABLE IF NOT EXISTS chunks(id TEXT PRIMARY KEY, doc_id TEXT NOT NULL REFERENCES documents(id),
          page INTEGER NOT NULL, section TEXT NOT NULL, text TEXT NOT NULL);
        CREATE VIRTUAL TABLE IF NOT EXISTS chunks_fts USING fts5(terms, chunk_id UNINDEXED, doc_id UNINDEXED);
        CREATE TABLE IF NOT EXISTS conversations(id TEXT PRIMARY KEY, kb_id TEXT NOT NULL REFERENCES knowledge_bases(id),
          owner_id TEXT NOT NULL, scope TEXT NOT NULL, mode TEXT NOT NULL, title TEXT NOT NULL, created REAL NOT NULL);
        CREATE TABLE IF NOT EXISTS messages(id INTEGER PRIMARY KEY AUTOINCREMENT, conversation_id TEXT NOT NULL REFERENCES conversations(id),
          question TEXT NOT NULL, answer TEXT NOT NULL, evidence TEXT NOT NULL, created REAL NOT NULL, receipt TEXT NOT NULL DEFAULT '{}');
        CREATE TABLE IF NOT EXISTS audit(id INTEGER PRIMARY KEY AUTOINCREMENT, actor_id TEXT NOT NULL, action TEXT NOT NULL,
          kb_id TEXT, target_id TEXT, details TEXT NOT NULL, created REAL NOT NULL);
        CREATE INDEX IF NOT EXISTS documents_kb ON documents(kb_id,status);
        CREATE INDEX IF NOT EXISTS chunks_doc ON chunks(doc_id);
        CREATE INDEX IF NOT EXISTS messages_conversation ON messages(conversation_id,id);
        ''')
        if 'disabled' not in {r[1] for r in c.execute('PRAGMA table_info(users)')}:
            c.execute('ALTER TABLE users ADD COLUMN disabled INTEGER NOT NULL DEFAULT 0')
        if 'receipt' not in {r[1] for r in c.execute('PRAGMA table_info(messages)')}:
            c.execute("ALTER TABLE messages ADD COLUMN receipt TEXT NOT NULL DEFAULT '{}'")
        c.execute('PRAGMA user_version=1')


def audit(actor, action, kb_id=None, target_id=None, **details):
    # Never log prompts, PDF text, passwords, API keys or bearer tokens.
    with db() as c:
        c.execute('INSERT INTO audit(actor_id,action,kb_id,target_id,details,created) VALUES(?,?,?,?,?,?)',
                  (actor['id'], action, kb_id, target_id, json.dumps(details), time.time()))


def list_bases(actor):
    with db() as c:
        if actor['role'] == 'admin':
            rows = c.execute('SELECT * FROM knowledge_bases ORDER BY created').fetchall()
        else:
            rows = c.execute('''SELECT k.* FROM knowledge_bases k LEFT JOIN members m ON m.kb_id=k.id AND m.user_id=?
                WHERE k.owner_id=? OR m.user_id=? ORDER BY k.created''', (actor['id'],actor['id'],actor['id'])).fetchall()
        result = []
        for row in rows:
            item = dict(row)
            counts = c.execute("SELECT count(*) AS documents,coalesce(sum(chunks),0) AS chunks FROM documents WHERE kb_id=? AND status='ready'", (row['id'],)).fetchone()
            item.update(dict(counts))
            member = c.execute('SELECT role FROM members WHERE kb_id=? AND user_id=?', (row['id'], actor['id'])).fetchone()
            item['access_role'] = 'owner' if actor['role'] == 'admin' or row['owner_id'] == actor['id'] else member['role']
            result.append(item)
        return result


def require_base(actor, kb_id, write=False, manage=False):
    from fastapi import HTTPException
    with db() as c:
        if actor['id'] != 'local-admin':
            active = c.execute('SELECT role,disabled FROM users WHERE id=?', (actor['id'],)).fetchone()
            if not active or active['disabled']:
                raise HTTPException(403, '账号已被停用')
            actor['role'] = active['role']
        if (write or manage) and actor['role'] == 'viewer':
            raise HTTPException(403, '系统只读角色不能执行写入或权限管理')
        base = c.execute('SELECT * FROM knowledge_bases WHERE id=?', (kb_id,)).fetchone()
        if not base:
            raise HTTPException(404, '知识库不存在')
        if actor['role'] == 'admin' or base['owner_id'] == actor['id']:
            return dict(base)
        member = c.execute('SELECT role FROM members WHERE kb_id=? AND user_id=?', (kb_id, actor['id'])).fetchone()
        if not member or manage or (write and member['role'] != 'editor'):
            raise HTTPException(403, '无权执行此知识库操作')
        return dict(base)


def create_base(actor, name):
    if actor['role'] == 'viewer':
        from fastapi import HTTPException
        raise HTTPException(403, '只读用户不能创建知识库')
    identifier = uid()
    with db() as c:
        c.execute('INSERT INTO knowledge_bases VALUES(?,?,?,?)', (identifier, name.strip(), actor['id'], time.time()))
    audit(actor, 'create_base', identifier)
    return identifier


def documents(kb_id, include_archived=True):
    with db() as c:
        sql = 'SELECT * FROM documents WHERE kb_id=?'
        if not include_archived:
            sql += " AND status='ready'"
        return [dict(r) for r in c.execute(sql + ' ORDER BY created DESC', (kb_id,))]


def document(doc_id):
    with db() as c:
        row = c.execute('SELECT * FROM documents WHERE id=?', (doc_id,)).fetchone()
        if row is None:
            from fastapi import HTTPException
            raise HTTPException(404, '文档不存在')
        return dict(row)


def pdf_path(doc_id):
    if not re.fullmatch('[a-f0-9]{32}', doc_id):
        raise ValueError('Invalid document identifier')
    folder = DATA_ROOT / 'pdfs'
    folder.mkdir(parents=True, exist_ok=True)
    return folder / f'{doc_id}.pdf'


def reserve_document(kb_id, filename, digest, content):
    """Serializes duplicate reservation across requests before scheduling a worker."""
    with db() as c:
        c.execute('BEGIN IMMEDIATE')
        existing = c.execute('SELECT * FROM documents WHERE kb_id=? AND sha256=?', (kb_id, digest)).fetchone()
        if existing:
            return dict(existing), True
        identifier, now = uid(), time.time()
        version = c.execute('SELECT coalesce(max(version),0)+1 FROM documents WHERE kb_id=? AND filename=?', (kb_id, filename)).fetchone()[0]
        path = pdf_path(identifier)
        path.write_bytes(content)
        try:
            c.execute('INSERT INTO documents(id,kb_id,filename,sha256,version,status,created,updated) VALUES(?,?,?,?,?,?,?,?)',
                      (identifier, kb_id, filename, digest, version, 'queued', now, now))
        except BaseException:
            path.unlink(missing_ok=True)
            raise
    return document(identifier), False


def resolve_scope(actor, kb_id, selected):
    require_base(actor, kb_id)
    available = {d['id']: d for d in documents(kb_id, False)}
    ids = list(available) if selected is None else list(dict.fromkeys(selected))
    if any(i not in available for i in ids):
        from fastapi import HTTPException
        raise HTTPException(409, '选定文档不属于当前知识库、未就绪或已被删除/替换；请刷新范围')
    if not ids:
        from fastapi import HTTPException
        raise HTTPException(422, '请至少选择一篇已就绪的论文')
    if selected is not None and len(ids) > 20:
        from fastapi import HTTPException
        raise HTTPException(422, '单次阅读最多选择 20 篇论文，请缩小范围')
    if len(ids) > 2000:
        from fastapi import HTTPException
        raise HTTPException(422, '当前单实例全库范围上限 2000 篇，请使用指定论文范围或拆分知识库')
    return [available[i] for i in ids]


def tokenize(text):
    words = re.findall(r'[a-zA-Z0-9][a-zA-Z0-9_-]{1,}|[\u4e00-\u9fff]+', text.lower())
    result = []
    for word in words:
        if re.fullmatch('[\u4e00-\u9fff]+', word):
            result.extend(word[i:i+2] for i in range(max(1, len(word)-1)))
        else:
            result.append(word)
    return result


def replace_chunks(doc_id, items, pages):
    now = time.time()
    with db() as c:
        c.execute('DELETE FROM chunks WHERE doc_id=?', (doc_id,))
        c.execute('DELETE FROM chunks_fts WHERE doc_id=?', (doc_id,))
        for item in items:
            c.execute('INSERT INTO chunks VALUES(?,?,?,?,?)', (item['id'], doc_id, item['page'], item['section'], item['text']))
            c.execute('INSERT INTO chunks_fts VALUES(?,?,?)', (' '.join(tokenize(item['text'])), item['id'], doc_id))
        current = c.execute('SELECT * FROM documents WHERE id=?', (doc_id,)).fetchone()
        # A delete requested while the worker runs must win over job completion.
        if current['status'] == 'deleted':
            return False
        newer = c.execute("SELECT 1 FROM documents WHERE kb_id=? AND filename=? AND version>? AND status='ready'",
                          (current['kb_id'], current['filename'], current['version'])).fetchone()
        status = 'superseded' if newer else 'ready'
        c.execute('UPDATE documents SET status=?,pages=?,chunks=?,error=NULL,updated=? WHERE id=?', (status, pages, len(items), now, doc_id))
        if status == 'ready':
            c.execute("UPDATE documents SET status='superseded',updated=? WHERE kb_id=? AND filename=? AND version<? AND status='ready'",
                      (now, current['kb_id'], current['filename'], current['version']))
    return True


def lexical_search(query, ids, limit=40):
    terms = list(dict.fromkeys(tokenize(query)))[:32]
    if not terms:
        return []
    expression = ' OR '.join('"' + t.replace('"', '""') + '"' for t in terms)
    placeholders = ','.join('?' for _ in ids)
    with db() as c:
        return [dict(r) for r in c.execute(f'''SELECT c.*,bm25(chunks_fts) AS rank FROM chunks_fts
          JOIN chunks c ON c.id=chunks_fts.chunk_id WHERE chunks_fts MATCH ? AND c.doc_id IN ({placeholders})
          ORDER BY rank LIMIT ?''', (expression, *ids, limit))]


def get_chunks(ids):
    if not ids:
        return {}
    with db() as c:
        return {r['id']: dict(r) for r in c.execute('SELECT * FROM chunks WHERE id IN (' + ','.join('?' for _ in ids) + ')', ids)}


def conversation(actor, conversation_id, kb_id, ids, mode):
    if not conversation_id:
        return []
    from fastapi import HTTPException
    with db() as c:
        row = c.execute('SELECT * FROM conversations WHERE id=? AND owner_id=? AND kb_id=?', (conversation_id, actor['id'], kb_id)).fetchone()
        if not row:
            raise HTTPException(404, '会话不存在或无权访问')
        if json.loads(row['scope']) != sorted(ids) or row['mode'] != mode:
            raise HTTPException(409, '文档范围或模式已改变，请开启新会话')
        turns = c.execute('SELECT * FROM messages WHERE conversation_id=? ORDER BY id DESC LIMIT 6', (conversation_id,)).fetchall()
        return [dict(t) for t in reversed(turns)]


def save_turn(actor, kb_id, ids, mode, conversation_id, question, response):
    identifier = conversation_id or uid()
    with db() as c:
        c.execute('INSERT OR IGNORE INTO conversations VALUES(?,?,?,?,?,?,?)',
                  (identifier, kb_id, actor['id'], json.dumps(sorted(ids)), mode, question[:80], time.time()))
        c.execute('INSERT INTO messages(conversation_id,question,answer,evidence,created,receipt) VALUES(?,?,?,?,?,?)',
                  (identifier, question, response['answer'], json.dumps(response['sources'], ensure_ascii=False), time.time(),
                   json.dumps(response.get('receipt', {}), ensure_ascii=False)))
    return identifier
