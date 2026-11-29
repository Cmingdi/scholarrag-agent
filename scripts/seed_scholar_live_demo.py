"""Seed only deterministic synthetic PDFs; temporary UI account sees only the new demo."""
import json
import hashlib
from pathlib import Path
from uuid import uuid4
import requests
from dotenv import dotenv_values

ROOT=Path(__file__).resolve().parents[1]
base='http://127.0.0.1:8000/research'


def main():
    values=dotenv_values(ROOT/'.env')
    response=requests.post(base+'/auth/login',json={'username':values['RAG_ADMIN_USERNAME'],'password':values['RAG_ADMIN_PASSWORD']},timeout=15)
    response.raise_for_status();headers={'Authorization':'Bearer '+response.json()['token']}
    fixture=Path(json.loads((ROOT/'logs/scholar-integration.json').read_text(encoding='utf-8'))['test_root']).resolve()
    assert fixture.is_relative_to((ROOT/'data/research-tests').resolve())
    response=requests.post(base+'/knowledge-bases',headers=headers,json={'name':'ScholarRAG｜合成验收示例'},timeout=15)
    response.raise_for_status();kb=response.json()['id']
    files=[]
    for i in (1,2,3):
        data=(fixture/f'study-{i}.pdf').read_bytes()
        assert b'%PDF' in data[:10]
        files.append(('files',(f'study-{i}.pdf',data,'application/pdf')))
    response=requests.post(base+f'/knowledge-bases/{kb}/documents',headers=headers,files=files,timeout=30)
    response.raise_for_status();documents=response.json()['documents']
    username='scholar-ui-'+uuid4().hex[:8]
    response=requests.post(base+'/users',headers=headers,json={'username':username,'password':'Synthetic-Scholar-UI-Only-2026!','role':'viewer'},timeout=15)
    response.raise_for_status();user_id=response.json()['id']
    requests.put(base+f'/knowledge-bases/{kb}/members',headers=headers,json={'username':username,'role':'viewer'},timeout=15).raise_for_status()
    requests.post(base+'/auth/logout',headers=headers,timeout=10).raise_for_status()
    record={'knowledge_base_id':kb,'documents':documents,'synthetic_only':True,'ui_username':username,'ui_user_id':user_id,
            'input_hashes':[hashlib.sha256(item[1][1]).hexdigest() for item in files]}
    (ROOT/'logs/scholar-live-demo.json').write_text(json.dumps(record,ensure_ascii=False,indent=2),encoding='utf-8')
    print('Synthetic-only knowledge base ready. Temporary UI username:',username)


if __name__=='__main__':main()
