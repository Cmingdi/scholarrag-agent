"""Bound multipart bytes including chunked transfer before parser spooling grows."""
import re
from starlette.formparsers import MultiPartException


def is_upload(scope):
    return scope.get('method')=='POST' and bool(re.fullmatch(r'/research/knowledge-bases/[^/]+/documents',scope.get('path','')))


class UploadBodyLimit:
    def __init__(self,app,limit=210*1024*1024):self.app,self.limit=app,limit
    async def __call__(self,scope,receive,send):
        if scope['type']!='http' or not is_upload(scope):return await self.app(scope,receive,send)
        received=0
        async def limited():
            nonlocal received
            message=await receive()
            if message['type']=='http.request':
                received+=len(message.get('body',b''))
                if received>self.limit:raise MultiPartException('上传请求总量超过210MB传输上限，请拆分上传')
            return message
        await self.app(scope,limited,send)
