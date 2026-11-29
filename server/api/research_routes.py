import hashlib
import json
import re
import time
from typing import Literal

from fastapi import APIRouter, Depends, File, HTTPException, Request, UploadFile
from fastapi.responses import FileResponse, Response
from pydantic import BaseModel, ConfigDict, Field, SecretStr
from starlette.concurrency import run_in_threadpool

from core import research_store as catalog
from core import research_auth as auth
from core.research_index import enqueue, retrieve
from core.research_chat import answer
from core.pdf_runtime import pdf_task

router = APIRouter(prefix='/research', tags=['论文证据工作台'])


class StrictBody(BaseModel):
    model_config = ConfigDict(extra='forbid')


class Login(StrictBody):
    username: str = Field(min_length=1, max_length=64)
    password: SecretStr


class UserCreate(Login):
    role: Literal['admin', 'editor', 'viewer'] = 'viewer'


class BaseCreate(StrictBody):
    name: str = Field(min_length=1, max_length=100)


class Member(StrictBody):
    username: str = Field(min_length=3, max_length=64)
    role: Literal['editor', 'viewer']


class ResearchQuery(StrictBody):
    knowledge_base_id: str = Field(min_length=1, max_length=64)
    document_ids: list[str] | None = Field(default=None, max_length=20)
    message: str = Field(min_length=1, max_length=4000)
    model_provider: str = 'deepseek'
    model_name: str = 'deepseek-flash'
    mode: Literal['qa', 'methods', 'compare', 'review'] = 'qa'
    conversation_id: str | None = Field(default=None, max_length=64)


class VisionQuery(StrictBody):
    document_id: str = Field(min_length=1, max_length=64)
    page: int = Field(ge=1, le=1500)
    question: str = Field(min_length=1, max_length=4000)
    consent: bool = False
    conversation_id: str | None = Field(default=None, max_length=64)
    figure_id: str | None = Field(default=None, max_length=64)


@router.get('/vision/capability')
def vision_capability(actor=Depends(auth.current_actor)):
    from core.research_vision import capability
    return capability()


@router.post('/vision/analyze')
async def vision_analyze(body: VisionQuery, actor=Depends(auth.current_actor)):
    from core.research_vision import analyze
    return await analyze(actor, body)


@router.get('/auth/mode')
def auth_mode():
    return {'mode': auth.AUTH_MODE, 'note': 'local 仅用于本机；多人部署使用 accounts、HTTPS 和反向代理'}


@router.post('/auth/login')
def login(body: Login, request: Request):
    if len(body.password.get_secret_value()) > 256:
        raise HTTPException(422, '密码过长')
    return auth.login(body.username, body.password.get_secret_value(), request.client.host)


@router.get('/auth/me')
def me(actor=Depends(auth.current_actor)):
    return actor


@router.post('/auth/logout')
def logout(request: Request, actor=Depends(auth.current_actor)):
    token = request.headers.get('Authorization', '').removeprefix('Bearer ')
    with catalog.db() as c:
        c.execute('DELETE FROM tokens WHERE hash=?', (hashlib.sha256(token.encode()).hexdigest(),))
    return {'ok': True}


@router.get('/users')
def users(actor=Depends(auth.current_actor)):
    if actor['role'] != 'admin':
        raise HTTPException(403, '仅管理员可管理用户')
    with catalog.db() as c:
        return [dict(r) for r in c.execute('SELECT id,username,role,created,disabled FROM users ORDER BY created')]


@router.post('/users')
def user_create(body: UserCreate, actor=Depends(auth.current_actor)):
    if actor['role'] != 'admin':
        raise HTTPException(403, '仅管理员可创建用户')
    result = auth.create_user(body.username, body.password.get_secret_value(), body.role)
    catalog.audit(actor, 'create_user', target_id=result['id'], role=body.role)
    return result


@router.post('/users/{user_id}/disable')
def disable_user(user_id: str, actor=Depends(auth.current_actor)):
    if actor['role'] != 'admin' or actor['id'] == user_id:
        raise HTTPException(403, '仅管理员可停用其他账号')
    with catalog.db() as c:
        c.execute('BEGIN IMMEDIATE')
        if actor['id'] != 'local-admin':
            current = c.execute('SELECT disabled FROM users WHERE id=?', (actor['id'],)).fetchone()
            if not current or current['disabled']:
                raise HTTPException(403, '操作账号已停用')
        row = c.execute('SELECT * FROM users WHERE id=?', (user_id,)).fetchone()
        if not row:
            raise HTTPException(404, '用户不存在')
        if row['role'] == 'admin' and c.execute("SELECT count(*) FROM users WHERE role='admin' AND disabled=0").fetchone()[0] <= 1:
            raise HTTPException(409, '不能停用最后一个管理员')
        c.execute('UPDATE users SET disabled=1 WHERE id=?', (user_id,))
        c.execute('DELETE FROM tokens WHERE user_id=?', (user_id,))
    catalog.audit(actor, 'disable_user', target_id=user_id)
    return {'ok': True}


@router.get('/knowledge-bases')
def bases(actor=Depends(auth.current_actor)):
    return catalog.list_bases(actor)


@router.post('/knowledge-bases', status_code=201)
def base_create(body: BaseCreate, actor=Depends(auth.current_actor)):
    if not body.name.strip():
        raise HTTPException(422, '知识库名称不能为空')
    return {'id': catalog.create_base(actor, body.name)}


@router.get('/knowledge-bases/{kb_id}/members')
def members(kb_id: str, actor=Depends(auth.current_actor)):
    catalog.require_base(actor, kb_id, manage=True)
    with catalog.db() as c:
        return [dict(r) for r in c.execute('SELECT m.user_id,u.username,m.role FROM members m JOIN users u ON u.id=m.user_id WHERE m.kb_id=?', (kb_id,))]


@router.put('/knowledge-bases/{kb_id}/members')
def share(kb_id: str, body: Member, actor=Depends(auth.current_actor)):
    catalog.require_base(actor, kb_id, manage=True)
    with catalog.db() as c:
        row = c.execute('SELECT id,role FROM users WHERE username=?', (body.username.casefold(),)).fetchone()
        if not row:
            raise HTTPException(404, '用户不存在，请先由管理员创建用户')
        if body.role == 'editor' and row['role'] == 'viewer':
            raise HTTPException(422, '该用户是系统只读角色，不能授予编辑权限')
        c.execute('INSERT OR REPLACE INTO members VALUES(?,?,?)', (kb_id, row['id'], body.role))
    catalog.audit(actor, 'share_base', kb_id, row['id'], role=body.role)
    return {'ok': True}


@router.delete('/knowledge-bases/{kb_id}/members/{user_id}')
def unshare(kb_id: str, user_id: str, actor=Depends(auth.current_actor)):
    catalog.require_base(actor, kb_id, manage=True)
    with catalog.db() as c:
        c.execute('DELETE FROM members WHERE kb_id=? AND user_id=?', (kb_id, user_id))
    catalog.audit(actor, 'unshare_base', kb_id, user_id)
    return {'ok': True}


@router.get('/knowledge-bases/{kb_id}/documents')
def documents(kb_id: str, actor=Depends(auth.current_actor)):
    catalog.require_base(actor, kb_id)
    return catalog.documents(kb_id)


@router.post('/knowledge-bases/{kb_id}/documents', status_code=202)
async def upload(kb_id: str, files: list[UploadFile] = File(...), actor=Depends(auth.current_actor)):
    catalog.require_base(actor, kb_id, write=True)
    if not 1 <= len(files) <= 10:
        raise HTTPException(422, '每批上传 1–10 个 PDF')
    accepted = []
    total = 0
    # Each file is individually committed; partial batch success is reported explicitly.
    for file in files:
        filename = re.sub(r'[^\w .()-]', '_', (file.filename or '').replace('\\', '/').split('/')[-1])[:200]
        if not filename.lower().endswith('.pdf'):
            accepted.append({'filename': filename, 'error': '只接受 PDF 文件'})
            await file.close()
            continue
        content = await file.read(50 * 1024 * 1024 + 1)
        total += len(content)
        if len(content) > 50 * 1024 * 1024 or total > 200 * 1024 * 1024:
            accepted.append({'filename': filename, 'error': '单文件上限 50MB，每批总量上限 200MB'})
            await file.close()
            continue
        if b'%PDF-' not in content[:1024]:
            accepted.append({'filename': filename, 'error': '文件缺少有效 PDF 头'})
            await file.close()
            continue
        digest = hashlib.sha256(content).hexdigest()
        info, duplicate = await run_in_threadpool(catalog.reserve_document, kb_id, filename, digest, content)
        job_id = None if duplicate else enqueue(info['id'])
        accepted.append({'id': info['id'], 'filename': info['filename'], 'duplicate': duplicate, 'status': info['status'], 'job_id': job_id})
        catalog.audit(actor, 'upload_duplicate' if duplicate else 'upload', kb_id, info['id'], bytes=len(content))
        await file.close()
    return {'documents': accepted}


def authorized_document(actor, doc_id, write=False, allow_archived=False):
    info = catalog.document(doc_id)
    catalog.require_base(actor, info['kb_id'], write=write)
    if info['status'] in {'deleted', 'superseded'} and not allow_archived:
        raise HTTPException(410, '文档已删除或被新版本替代')
    return info


@router.post('/documents/{doc_id}/reindex', status_code=202)
def reindex(doc_id: str, actor=Depends(auth.current_actor)):
    info = authorized_document(actor, doc_id, write=True, allow_archived=True)
    if info['status'] in {'queued', 'processing'}:
        raise HTTPException(409, '该文档已有入库任务')
    job_id = enqueue(doc_id)
    catalog.audit(actor, 'reindex', info['kb_id'], doc_id)
    return {'job_id': job_id}


@router.delete('/documents/{doc_id}')
def remove_document(doc_id: str, actor=Depends(auth.current_actor)):
    info = authorized_document(actor, doc_id, write=True, allow_archived=True)
    with catalog.db() as c:
        c.execute("UPDATE documents SET status='deleted',updated=? WHERE id=?", (time.time(), doc_id))
    catalog.audit(actor, 'soft_delete', info['kb_id'], doc_id)
    return {'ok': True, 'note': '已移入回收站并排除检索；原 PDF 保留，可通过重新入库恢复'}


@router.get('/documents/{doc_id}/file')
def file_download(doc_id: str, actor=Depends(auth.current_actor)):
    info = authorized_document(actor, doc_id)
    catalog.audit(actor, 'download_pdf', info['kb_id'], doc_id)
    return FileResponse(catalog.pdf_path(doc_id), media_type='application/pdf', filename=info['filename'], headers={'Cache-Control': 'no-store'})


@router.get('/documents/{doc_id}/pages/{page}')
@pdf_task
def page_preview(doc_id: str, page: int, actor=Depends(auth.current_actor)):
    info = authorized_document(actor, doc_id)
    if not 1 <= page <= info['pages']:
        raise HTTPException(422, '无效页码')
    import fitz
    with fitz.open(catalog.pdf_path(doc_id)) as pdf:
        selected = pdf[page-1]
        scale = min(1.3, 1600 / max(selected.rect.width, selected.rect.height, 1))
        image = selected.get_pixmap(matrix=fitz.Matrix(scale, scale)).tobytes('png')
    return Response(image, media_type='image/png', headers={'Cache-Control': 'no-store'})


@router.get('/knowledge-bases/{kb_id}/jobs')
def jobs(kb_id: str, actor=Depends(auth.current_actor)):
    catalog.require_base(actor, kb_id)
    with catalog.db() as c:
        return [dict(r) for r in c.execute('SELECT j.*,d.filename FROM jobs j JOIN documents d ON d.id=j.doc_id WHERE d.kb_id=? ORDER BY j.created DESC LIMIT 30', (kb_id,))]


@router.post('/search')
async def search(body: ResearchQuery, actor=Depends(auth.current_actor)):
    docs = catalog.resolve_scope(actor, body.knowledge_base_id, body.document_ids)
    if body.mode == 'compare' and not 2 <= len(docs) <= 6:
        raise HTTPException(422, '对照检索需选择 2–6 篇论文')
    if body.mode == 'review':
        if not 1 <= len(docs) <= 8:
            raise HTTPException(422, '综述写作每次请选择 1–8 篇就绪论文')
        from core.research_index import retrieve_review
        result = await run_in_threadpool(retrieve_review, body.message, docs)
    else:
        result = await run_in_threadpool(retrieve, body.message, docs, body.mode, body.message)
    catalog.resolve_scope(actor, body.knowledge_base_id, [d['id'] for d in docs])
    return result


@router.post('/chat')
async def chat(body: ResearchQuery, actor=Depends(auth.current_actor)):
    return await answer(actor, body)


@router.get('/knowledge-bases/{kb_id}/conversations')
def conversations(kb_id: str, actor=Depends(auth.current_actor)):
    catalog.require_base(actor, kb_id)
    with catalog.db() as c:
        return [dict(r) for r in c.execute('''SELECT x.* FROM conversations x LEFT JOIN scholar_sessions s ON s.conversation_id=x.id
            WHERE x.kb_id=? AND x.owner_id=? AND coalesce(s.deleted,0)=0 ORDER BY x.created DESC LIMIT 100''', (kb_id, actor['id']))]


@router.get('/conversations/{conversation_id}/messages')
def messages(conversation_id: str, actor=Depends(auth.current_actor)):
    with catalog.db() as c:
        convo = c.execute('SELECT * FROM conversations WHERE id=? AND owner_id=?', (conversation_id, actor['id'])).fetchone()
        if not convo:
            raise HTTPException(404, '会话不存在')
        catalog.require_base(actor, convo['kb_id'])
        ready = {d['id'] for d in catalog.documents(convo['kb_id'], False)}
        result = []
        for row in c.execute('SELECT * FROM messages WHERE conversation_id=? ORDER BY id', (conversation_id,)):
            item = dict(row)
            sources = json.loads(item.pop('evidence'))
            item['receipt'] = json.loads(item['receipt'])
            if any(s['doc_id'] not in ready for s in sources):
                item.update(answer='来源文档已删除或替换，该历史回答已隐藏。', sources=[], receipt={})
            else:
                item['sources'] = sources
            result.append(item)
        return result


@router.get('/knowledge-bases/{kb_id}/audit')
def audit(kb_id: str, actor=Depends(auth.current_actor)):
    catalog.require_base(actor, kb_id, manage=True)
    with catalog.db() as c:
        return [dict(r) for r in c.execute('''SELECT a.*,coalesce(u.username,a.actor_id) AS actor FROM audit a
                     LEFT JOIN users u ON u.id=a.actor_id WHERE a.kb_id=? ORDER BY a.id DESC LIMIT 100''', (kb_id,))]
