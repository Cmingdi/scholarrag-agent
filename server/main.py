import uvicorn
from contextlib import asynccontextmanager
import os
from uuid import uuid4

from fastapi import FastAPI, HTTPException
from fastapi.security import HTTPAuthorizationCredentials
from fastapi.exceptions import RequestValidationError
from fastapi.responses import JSONResponse
from starlette.middleware.trustedhost import TrustedHostMiddleware

from api.routes import router
from core.vector_database import initialize_empty_vectorstores
from utils.logger import logger
from utils.logger import safe_error
from api.research_routes import router as research_router
from core import research_store, research_auth, research_index
from api.scholar_routes import router as scholar_router
from core import scholar_store, scholar_agent
from core.upload_boundary import UploadBodyLimit,is_upload


@asynccontextmanager
async def lifespan(app):
  logger.info("Starting up app...")
  initialize_empty_vectorstores()
  research_store.initialize()
  research_auth.initialize_auth()
  scholar_store.initialize()
  scholar_agent.recover_interrupted()
  research_index.start_worker()
  logger.info("Startup complete.")
  yield
  await scholar_agent.shutdown()
  research_index.stop_worker()

app = FastAPI(title="ScholarRAG-Agent · 研证", version='0.5.2', description="连续科研问答、跨语言证据检索与可追溯综述", lifespan=lifespan)
app.include_router(router)
app.include_router(research_router)
app.include_router(scholar_router)
app.add_middleware(UploadBodyLimit)
app.add_middleware(TrustedHostMiddleware, allowed_hosts=os.getenv('RAG_ALLOWED_HOSTS', '127.0.0.1,localhost,::1').split(','))

@app.middleware('http')
async def local_boundary(request, call_next):
  request_id = uuid4().hex
  request.state.request_id = request_id
  if is_upload(request.scope):
    # Reject unauthenticated uploads before FastAPI parses/spools the multipart body.
    header=request.headers.get('authorization','').split(' ',1)
    credentials=HTTPAuthorizationCredentials(scheme='Bearer',credentials=header[1]) if len(header)==2 and header[0].lower()=='bearer' else None
    try:await research_auth.current_actor(request,credentials)
    except HTTPException as error:return JSONResponse({'detail':error.detail},status_code=error.status_code,headers={'X-Request-ID':request_id})
    length=request.headers.get('content-length')
    if length:
      try:size=int(length)
      except ValueError:return JSONResponse({'detail':'无效Content-Length'},status_code=400)
      if size<0 or size>210*1024*1024:return JSONResponse({'detail':'上传请求传输上限210MB，请拆分上传'},status_code=413)
  if research_auth.AUTH_MODE == 'local':
    if request.client and request.client.host not in {'127.0.0.1', '::1'}:
      return JSONResponse({'detail': '本地模式拒绝非回环访问'}, status_code=403)
    if request.method not in {'GET', 'HEAD', 'OPTIONS'}:
      origin = request.headers.get('origin')
      if origin and origin not in {'http://127.0.0.1:8501', 'http://localhost:8501', 'http://127.0.0.1:8000', 'http://localhost:8000'}:
        return JSONResponse({'detail': '拒绝跨站写入请求'}, status_code=403)
  if research_auth.AUTH_MODE == 'accounts' and (request.url.path.startswith('/vector_store') or request.url.path in {'/chat', '/upload_and_process_pdfs'}):
    return JSONResponse({'detail': '账号模式已关闭旧版无隔离接口，请使用 /research API'}, status_code=410)
  response = await call_next(request)
  response.headers['X-Request-ID'] = request_id
  response.headers['X-Content-Type-Options'] = 'nosniff'
  return response

@app.exception_handler(RequestValidationError)
async def validation_error(request, error):
  # Do not echo passwords, bearer tokens or complete request bodies in errors.
  errors = [{'loc': e['loc'], 'msg': e['msg'], 'type': e['type']} for e in error.errors()]
  return JSONResponse({'detail': errors}, status_code=422)

@app.exception_handler(Exception)
async def unexpected_error(request, error):
  request_id = getattr(request.state, 'request_id', uuid4().hex)
  logger.error('Research API failure request=%s: %s', request_id, safe_error(error))
  return JSONResponse({'detail': '服务处理失败，请查看本地日志；可重试或检查模型配置。', 'request_id': request_id},
                      status_code=500, headers={'X-Request-ID': request_id})

if __name__ == "__main__":
  logger.info("Running app...")
  uvicorn.run("main:app", host="127.0.0.1", port=8000, reload=True)
