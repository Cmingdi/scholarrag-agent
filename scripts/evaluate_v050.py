"""Diagnostic replay of old 6 queries plus new routing invariants; zero paid calls."""
import json
import sys
import time
from pathlib import Path
from fastapi.testclient import TestClient

ROOT=Path(__file__).resolve().parents[1];sys.path.insert(0,str(ROOT/'scripts'))
import check_scholar as fixture
from core.research_index import vector_store,retrieve_v040
from core.scholar_retrieval import retrieve
from core.scholar_eval import retrieval_metrics


def main():
    with TestClient(fixture.app,base_url='http://127.0.0.1') as client:
        token=client.post('/research/auth/login',json={'username':'scholar-test-admin','password':'Synthetic-Scholar-Admin-42!'}).json()['token'];h={'Authorization':'Bearer '+token}
        kb=client.post('/research/knowledge-bases',headers=h,json={'name':'v050 diagnostic only'}).json()['id']
        uploaded=client.post(f'/research/knowledge-bases/{kb}/documents',headers=h,files=[('files',(f'study-{i}.pdf',fixture.paper(i),'application/pdf')) for i in (1,2,3)]).json()['documents']
        ids=[d['id'] for d in uploaded];deadline=time.monotonic()+180
        while time.monotonic()<deadline:
            papers=client.get(f'/research/knowledge-bases/{kb}/documents',headers=h).json()
            if all(p['status']=='ready' for p in papers):break
            time.sleep(.2)
        assert all(p['status']=='ready' for p in papers)
        for identifier in ids:client.post('/research/scholar/papers/'+identifier+'/scan',headers=h).raise_for_status()
        cases=[]
        for i,identifier in enumerate(ids,1):
            cases.extend([{'query':f'Synthetic Study {i} cohort participants external validation AUC','relevant':{identifier+':1':1}},
                {'query':f'study-{i}.pdf Figure 3 synthetic counts A B C','relevant':{identifier+':2':1}}])
        raw=[]
        for mode in ('baseline','v040_hybrid','v050_routed'):
            for case in cases:
                trace={}
                if mode=='baseline':ranked=[d.metadata['doc_id']+':'+str(d.metadata['page']) for d in vector_store().similarity_search(case['query'],k=10,filter={'doc_id':{'$in':ids}})]
                else:
                    items=retrieve_v040(case['query'],papers) if mode=='v040_hybrid' else retrieve(case['query'],papers,explain=trace)
                    ranked=[d['doc_id']+':'+str(d['page']) for d in items]
                raw.append({'mode':mode,**case,'ranked_pages':ranked,'trace':trace,'metrics':retrieval_metrics(ranked,case['relevant'],3)})
        checks={}
        for query,predicate in [
            ('study-2.pdf 第1页',lambda r:bool(r) and all(s['doc_id']==ids[1] and s['page']==1 for s in r)),
            ('study-1.pdf Figure 99',lambda r:not r),
            ('10.9999/synthetic-study-3',lambda r:bool(r) and all(s['doc_id']==ids[2] for s in r)),
            ('10.9999/unknown',lambda r:not r),
            ('study-1.pdf 第999页',lambda r:not r),
            ('study-3.pdf Figure 3 第1页',lambda r:not r)]:
            result=retrieve(query,papers);checks[query]=predicate(result)
        assert all(checks.values()),checks
        report={'status':'PASS','scope':'old six-query diagnostic replay, not independent quality test','paid_api_calls':0,
            'metrics':{mode:{key:sum(row['metrics'][key] for row in raw if row['mode']==mode)/6 for key in ('recall','mrr','ndcg')} for mode in ('baseline','v040_hybrid','v050_routed')},
            'new_routing_invariants':checks,'raw':raw,'test_root':str(fixture.TEST_ROOT)}
        (ROOT/'logs/v050-retrieval-diagnostic.json').write_text(json.dumps(report,ensure_ascii=False,indent=2),encoding='utf-8');print(json.dumps({k:v for k,v in report.items() if k!='raw'},ensure_ascii=False,indent=2))

if __name__=='__main__':main()
