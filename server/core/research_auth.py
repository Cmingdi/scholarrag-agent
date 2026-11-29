"""Local-only development identity or explicit account-based authentication."""
import hashlib
import hmac
import os
import re
import secrets
import time

from fastapi import Depends, HTTPException, Request
from fastapi.security import HTTPBearer, HTTPAuthorizationCredentials
from core.research_store import db, uid, audit

AUTH_MODE = os.getenv('RAG_AUTH_MODE', 'local')
bearer = HTTPBearer(auto_error=False)
ITERATIONS = 600_000


def password_hash(password, salt=None):
    salt = salt or secrets.token_hex(16)
    digest = hashlib.pbkdf2_hmac('sha256', password.encode(), bytes.fromhex(salt), ITERATIONS).hex()
    return f'{salt}${digest}'


def check_password(password, encoded):
    return hmac.compare_digest(password_hash(password, encoded.split('$')[0]), encoded)


def create_user(username, password, role):
    username = username.strip().casefold()
    if not re.fullmatch(r'[a-z0-9_.-]{3,64}', username):
        raise HTTPException(422, '用户名需为 3–64 位字母、数字、下划线、点或短横线')
    if len(password) < 12 or len(password) > 256:
        raise HTTPException(422, '密码长度须为 12–256 字符')
    if role not in {'admin', 'editor', 'viewer'}:
        raise HTTPException(422, '无效角色')
    identifier = uid()
    import sqlite3
    try:
        with db() as c:
            c.execute('INSERT INTO users(id,username,password_hash,role,created) VALUES(?,?,?,?,?)', (identifier, username, password_hash(password), role, time.time()))
    except sqlite3.IntegrityError:
        raise HTTPException(409, '用户名已存在')
    return {'id': identifier, 'username': username, 'role': role}


def initialize_auth():
    if AUTH_MODE not in {'local', 'accounts'}:
        raise RuntimeError('RAG_AUTH_MODE must be local or accounts')
    if AUTH_MODE == 'accounts':
        with db() as c:
            exists = c.execute("SELECT 1 FROM users WHERE role='admin'").fetchone()
        if not exists:
            username = os.getenv('RAG_ADMIN_USERNAME', 'admin')
            password = os.getenv('RAG_ADMIN_PASSWORD', '')
            if len(password) < 12:
                raise RuntimeError('Account mode requires a first-run RAG_ADMIN_PASSWORD of at least 12 characters in .env')
            create_user(username, password, 'admin')


def local_actor():
    return {'id': 'local-admin', 'username': '本地开发者', 'role': 'admin'}


async def current_actor(request: Request, credentials: HTTPAuthorizationCredentials | None = Depends(bearer)):
    if AUTH_MODE == 'local':
        if not request.client or request.client.host not in {'127.0.0.1', '::1'}:
            raise HTTPException(403, '本地模式只允许回环地址访问；多人部署须切换 accounts 模式')
        return local_actor()
    if not credentials:
        raise HTTPException(401, '请先登录', headers={'WWW-Authenticate': 'Bearer'})
    digest = hashlib.sha256(credentials.credentials.encode()).hexdigest()
    with db() as c:
        row = c.execute('''SELECT u.id,u.username,u.role FROM tokens t JOIN users u ON u.id=t.user_id
                          WHERE t.hash=? AND t.expires>? AND u.disabled=0''', (digest, time.time())).fetchone()
    if not row:
        raise HTTPException(401, '登录已过期，请重新登录')
    return dict(row)


def login(username, password, client_ip):
    if AUTH_MODE != 'accounts':
        raise HTTPException(409, '当前是本地开发模式，无需登录')
    username = username.casefold().strip()
    key = hashlib.sha256((client_ip + ':' + username).encode()).hexdigest()
    now = time.time()
    with db() as c:
        c.execute('BEGIN IMMEDIATE')
        limit = c.execute('SELECT * FROM login_limits WHERE key=?', (key,)).fetchone()
        if limit and limit['reset_at'] > now and limit['attempts'] >= 6:
            raise HTTPException(429, '登录失败次数过多，请 5 分钟后重试')
        attempts = limit['attempts'] if limit and limit['reset_at'] > now else 0
        c.execute('INSERT OR REPLACE INTO login_limits VALUES(?,?,?)', (key, attempts + 1, now + 300))
        row = c.execute('SELECT * FROM users WHERE username=?', (username,)).fetchone()
    encoded = row['password_hash'] if row else DUMMY_HASH
    if not check_password(password, encoded) or not row or row['disabled']:
        raise HTTPException(401, '用户名或密码错误')
    token = secrets.token_urlsafe(32)
    with db() as c:
        c.execute('DELETE FROM login_limits WHERE key=?', (key,))
        c.execute('DELETE FROM tokens WHERE expires<?', (now,))
        c.execute('INSERT INTO tokens VALUES(?,?,?)', (hashlib.sha256(token.encode()).hexdigest(), row['id'], now + 8 * 3600))
    actor = {k: row[k] for k in ('id', 'username', 'role')}
    audit(actor, 'login')
    return {'token': token, 'user': actor, 'expires_in': 8 * 3600}


DUMMY_HASH = password_hash('invalid-placeholder-password', '0' * 32)
