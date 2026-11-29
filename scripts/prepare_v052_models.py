"""Inspect resources and download only selected official local model artifacts."""
import hashlib
import json
import time
from pathlib import Path
import requests

ROOT=Path(__file__).resolve().parents[1]
CHOICES={'e5-small':'intfloat/multilingual-e5-small','e5-base':'intfloat/multilingual-e5-base',
         'bge-m3':'BAAI/bge-m3','multilingual-reranker':'cross-encoder/mmarco-mMiniLMv2-L12-H384-v1',
         'zh-en-marian':'Helsinki-NLP/opus-mt-zh-en'}


def main():
    session=requests.Session();records={}
    for name,repo in CHOICES.items():
        response=session.get('https://huggingface.co/api/models/'+repo,params={'blobs':'true'},timeout=45);response.raise_for_status();meta=response.json()
        files={f['rfilename']:f for f in meta['siblings']}
        weights=next((key for key in ('model.safetensors','pytorch_model.bin') if key in files),None)
        record={'repo':repo,'revision':meta['sha'],'license':meta.get('cardData',{}).get('license'),'weight_file':weights,
                'weight_bytes':files.get(weights,{}).get('size'),'selected':name in {'e5-small','zh-en-marian'},'status':'not_downloaded'}
        records[name]=record
        if not record['selected']:continue
        assert record['license'] in {'mit','cc-by-4.0','apache-2.0'}
        target=ROOT/'data/models'/name;target.mkdir(parents=True,exist_ok=True);artifacts={}
        wanted={weights,'config.json','tokenizer.json','tokenizer_config.json','special_tokens_map.json','vocab.txt','vocab.json','source.spm','target.spm','generation_config.json','sentence_bert_config.json','modules.json','1_Pooling/config.json','README.md'}
        for path in sorted(wanted & files.keys()):
            destination=target/path;destination.parent.mkdir(parents=True,exist_ok=True)
            entry=files[path];expected=(entry.get('lfs') or {}).get('sha256')
            valid=destination.exists() and destination.stat().st_size==entry.get('size',destination.stat().st_size)
            if valid and expected:valid=hashlib.sha256(destination.read_bytes()).hexdigest()==expected
            if not valid:
                for attempt in range(3):
                    try:
                        with session.get(f'https://huggingface.co/{repo}/resolve/{meta["sha"]}/{path}',stream=True,timeout=(20,90)) as download:
                            download.raise_for_status()
                            with destination.with_suffix(destination.suffix+'.part').open('wb') as stream:
                                for block in download.iter_content(1024*1024):stream.write(block)
                        destination.with_suffix(destination.suffix+'.part').replace(destination);break
                    except requests.RequestException:
                        if attempt==2:raise
                        time.sleep(1)
            digest=hashlib.sha256(destination.read_bytes()).hexdigest()
            if expected:assert digest==expected,(repo,path,'digest mismatch')
            artifacts[path]={'bytes':destination.stat().st_size,'sha256':digest}
            print(name,path,destination.stat().st_size,flush=True)
        record.update(status='downloaded',files=artifacts)
        (target/'download-complete.json').write_text(json.dumps(record,indent=2),encoding='utf-8')
    (ROOT/'logs/v052-model-selection.json').write_text(json.dumps(records,indent=2),encoding='utf-8')
    print('Selected two CPU models; no model API inference or private upload.')

if __name__=='__main__':main()
