"""Official Apache-2.0 model download + local CPU smoke; no inference service."""
import hashlib
import json
import os
import shutil
import sys
import urllib.request
from pathlib import Path

ROOT=Path(__file__).resolve().parents[1]
TARGET=ROOT/'data/models/ms-marco-MiniLM-L6-v2'
REVISION='233902d25c440f23af6f7d6e94d2946bac0bee0a'


def main():
    repo='cross-encoder/ms-marco-MiniLM-L6-v2';TARGET.mkdir(parents=True,exist_ok=True)
    with urllib.request.urlopen('https://huggingface.co/api/models/'+repo+'/revision/'+REVISION,timeout=45) as response:meta=json.load(response)
    assert meta.get('cardData',{}).get('license')=='apache-2.0'
    commit=meta['sha'];names={entry['rfilename'] for entry in meta['siblings']};artifacts={}
    for name in ('config.json','model.safetensors','tokenizer.json','tokenizer_config.json','special_tokens_map.json','vocab.txt','README.md'):
        if name not in names:
            if name in {'config.json','model.safetensors','tokenizer_config.json'}:raise ValueError('Required official model file missing')
            continue
        dest=TARGET/name
        if not dest.exists():
            with urllib.request.urlopen(f'https://huggingface.co/{repo}/resolve/{commit}/{name}',timeout=120) as response,dest.with_suffix(dest.suffix+'.part').open('wb') as stream:shutil.copyfileobj(response,stream)
            dest.with_suffix(dest.suffix+'.part').replace(dest)
        artifacts[name]={'size':dest.stat().st_size,'sha256':hashlib.sha256(dest.read_bytes()).hexdigest()}
    (TARGET/'download-complete.json').write_text(json.dumps({'repo':repo,'commit':commit,'license':'apache-2.0','files':artifacts},indent=2),encoding='utf-8')
    os.environ.update(HF_HUB_OFFLINE='1',TRANSFORMERS_OFFLINE='1',RAG_RERANKER_PATH=str(TARGET))
    sys.path.insert(0,str(ROOT/'server'))
    from core.scholar_retrieval import rerank
    docs=[{'id':'irrelevant','doc_id':'synthetic','page':1,'text':'Venus has a thick atmosphere.'},
          {'id':'relevant','doc_id':'synthetic','page':2,'text':'Mars is called the red planet because of iron oxide on its surface.'}]
    ranked,status=rerank('Which planet is known as the red planet?',docs)
    result={'status':'PASS' if status.get('neural') and ranked[0]['id']=='relevant' else 'FAIL','neural_status':status,'model':repo,'commit':commit,
        'local_only':True,'paid_api_calls':0,'scope':'two English synthetic passages, not scholarly quality benchmark','ranked':[{'id':d['id'],'score':d.get('reranker_score')} for d in ranked]}
    (ROOT/'logs/v050-neural-smoke.json').write_text(json.dumps(result,indent=2),encoding='utf-8');print(json.dumps(result));assert result['status']=='PASS'

if __name__=='__main__':main()
