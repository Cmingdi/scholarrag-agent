"""Freeze every input before test; retain exposed-test and fresh-test distinctions."""
import argparse
import hashlib
import json
import subprocess
import sys
import time
from pathlib import Path

ROOT=Path(__file__).resolve().parents[1];BASE=ROOT/'data/evaluation/cross-language-v052'
def sha(path):return hashlib.sha256(path.read_bytes()).hexdigest()


def freeze():
    subprocess.run([sys.executable,str(ROOT/'scripts/v052_experiment.py'),'freeze'],cwd=ROOT,check=True)
    models={}
    for name in ('all-MiniLM-L12-v2','ms-marco-MiniLM-L6-v2','e5-small','zh-en-marian'):
        root=ROOT/'data/models'/name;info=json.loads((root/'download-complete.json').read_text(encoding='utf-8'))
        weight=next(p for p in (root/'model.safetensors',root/'pytorch_model.bin') if p.exists());digest=hashlib.sha256()
        with weight.open('rb') as stream:
            for block in iter(lambda:stream.read(8*1024*1024),b''):digest.update(block)
        models[name]={'manifest':info,'weight_bytes':weight.stat().st_size,'weight_sha256':digest.hexdigest()}
    model_file=BASE/'model-versions.json'
    if model_file.exists():assert json.loads(model_file.read_text())==models
    else:model_file.write_text(json.dumps(models,indent=2),encoding='utf-8')
    plan={'chunks':{'size':900,'overlap':120},'candidates_per_channel':64,'reranker_budget':64,'RRF_k':60,
        'dual_default_weights':{'multilingual':1,'translated_vector':1,'translated_lexical':1},'dual_multilingual_weight_ablations':[.5,1,2],
        'MT':{'name':'Helsinki-NLP/opus-mt-zh-en','max_input_tokens':512,'max_new_tokens':160,'num_beams':2,'paid_api':False},
        'reference_English':'paired original question, NOT machine translation','Chinese_gold':'AI translation, no human equivalence review',
        'scope':'known-paper paragraph retrieval','controls':'original English pipeline preserved','seed':20261105}
    plan_file=BASE/'experiment-plan.json'
    if plan_file.exists():assert json.loads(plan_file.read_text())==plan
    else:plan_file.write_text(json.dumps(plan,indent=2),encoding='utf-8')
    inputs=['cases.json','papers.json','paragraphs.json','data-plan.json','frozen-config.json','results-dev.json','model-versions.json','experiment-plan.json']
    inputs.extend(str(p.relative_to(BASE)).replace('\\','/') for p in sorted((BASE/'translations').glob('*.json')))
    record={'inputs':{name:sha(BASE/name) for name in inputs},'frozen_at':time.time(),
            'english_noninferiority_gate':{'recall_at_3_max_drop':.02,'mrr_at_3_max_drop':.02,'reference':'prior exposed English controls'},
            'fresh_test_status':'not_ranked_before_parameter_freeze','old_test_status':'exposed_regression_only','paid_api_calls':0}
    target=BASE/'assets-freeze.json'
    if target.exists():
        existing=json.loads(target.read_text(encoding='utf-8'));assert existing['inputs']==record['inputs']
    else:target.write_text(json.dumps(record,indent=2),encoding='utf-8')


def run(split):
    record=json.loads((BASE/'assets-freeze.json').read_text(encoding='utf-8'))
    for name,digest in record['inputs'].items():assert sha(BASE/name)==digest,('Frozen input modified',name)
    marker=BASE/('final-'+split+'-execution.json')
    if marker.exists() and json.loads(marker.read_text())['status']=='completed':raise SystemExit('Final split already completed; do not reuse it for parameter tuning.')
    marker.write_text(json.dumps({'status':'started','time':time.time(),'assets_sha256':sha(BASE/'assets-freeze.json')}),encoding='utf-8')
    subprocess.run([sys.executable,str(ROOT/'scripts/v052_experiment.py'),split],cwd=ROOT,check=True)
    marker.write_text(json.dumps({'status':'completed','time':time.time(),'assets_sha256':sha(BASE/'assets-freeze.json'),'results_sha256':sha(BASE/('results-'+split+'.json'))}),encoding='utf-8')

if __name__=='__main__':
    parser=argparse.ArgumentParser();parser.add_argument('phase',choices=['freeze','test','fresh']);args=parser.parse_args()
    freeze() if args.phase=='freeze' else run(args.phase)
