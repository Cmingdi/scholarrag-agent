"""All native PDF operations use one thread; native objects never cross threads."""
import threading
from concurrent.futures import ThreadPoolExecutor
from functools import wraps

_worker=ThreadPoolExecutor(max_workers=1,thread_name_prefix='pdf-native')
_local=threading.local()


def pdf_task(function):
    @wraps(function)
    def serialized(*args,**kwargs):
        if getattr(_local,'inside',False):return function(*args,**kwargs)
        def execute():
            _local.inside=True
            return function(*args,**kwargs)
        return _worker.submit(execute).result(timeout=180)
    return serialized


@pdf_task
def extract_pages(path):
    import fitz
    pages=[];characters=0
    with fitz.open(path) as pdf:
        if pdf.needs_pass:raise ValueError('PDF已加密，请上传已解密副本')
        if len(pdf)>1500:raise ValueError('单个PDF最多1500页，请拆分')
        for number,page in enumerate(pdf,1):
            text=page.get_text('text',sort=True).replace('\x00','').strip()
            characters+=len(text)
            if len(text)>500_000 or characters>20_000_000:raise ValueError('提取文本超过安全处理上限，请拆分PDF')
            pages.append((number,text))
    return pages
