import sys, faulthandler
faulthandler.enable()
sys.path.insert(0,'server')
from core.vector_database import get_embeddings
from langchain_chroma import Chroma
from langchain_core.documents import Document
print('loading embedding',flush=True)
e=get_embeddings('deepseek')
print('embedding query',flush=True)
v=e.embed_query('The Aurora access code is ORCHID-7429.')
print('embedded dimensions',len(v),flush=True)
s=Chroma.from_documents([Document(page_content='The Aurora access code is ORCHID-7429.')],embedding=e,persist_directory='data/chroma_diagnostic',collection_name='embedding_diagnostic')
print('indexed',s._collection.count(),flush=True)
print(s.similarity_search('Aurora code')[0].page_content,flush=True)
