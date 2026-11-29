"""Fixed synthetic local benchmark. No external model calls, no private PDFs."""
import json
import time
from pathlib import Path
import sys
from fastapi.testclient import TestClient

ROOT=Path(__file__).resolve().parents[1]
sys.path.insert(0,str(ROOT/'scripts'))
import check_scholar as fixture
from core.research_index import retrieve_v040 as retrieve,vector_store
from core.scholar_figures import find
from core.scholar_eval import retrieval_metrics,percentile


def main():
    with TestClient(fixture.app,base_url='http://127.0.0.1',client=('127.0.0.1',50004)) as client:
        login=client.post('/research/auth/login',json={'username':'scholar-test-admin','password':'Synthetic-Scholar-Admin-42!'}).json()
        h={'Authorization':'Bearer '+login['token']}
        actor=client.get('/research/auth/me',headers=h).json()
        kb=client.post('/research/knowledge-bases',headers=h,json={'name':'Independent synthetic ranking benchmark'}).json()['id']
        uploaded=client.post(f'/research/knowledge-bases/{kb}/documents',headers=h,
            files=[('files',(f'study-{i}.pdf',fixture.paper(i),'application/pdf')) for i in (1,2,3)]).json()['documents']
        ids=[d['id'] for d in uploaded];deadline=time.monotonic()+180
        while time.monotonic()<deadline:
            papers=client.get(f'/research/knowledge-bases/{kb}/documents',headers=h).json()
            if all(p['status']=='ready' for p in papers):break
            time.sleep(.2)
        assert all(p['status']=='ready' for p in papers)
        for identifier in ids:client.post(f'/research/scholar/papers/{identifier}/scan',headers=h).raise_for_status()
        queries=[]
        for i,identifier in enumerate(ids,1):
            queries.extend([{'query':f'Synthetic Study {i} cohort participants external validation AUC','relevant':{identifier+':1':1}},
                            {'query':f'study-{i}.pdf Figure 3 synthetic counts A B C','relevant':{identifier+':2':1}}])
        raw=[];timings=[]
        for mode in ('baseline','hybrid','text_figure_fusion'):
            for case in queries:
                started=time.perf_counter()
                if mode=='baseline':
                    docs=vector_store().similarity_search(case['query'],k=10,filter={'doc_id':{'$in':ids}})
                    ranked=[d.metadata['doc_id']+':'+str(d.metadata['page']) for d in docs]
                else:
                    docs=retrieve(case['query'],papers)
                    ranked=[d['doc_id']+':'+str(d['page']) for d in docs]
                    if mode=='text_figure_fusion':
                        images=find(actor,kb,ids,case['query'])
                        figure_pages=[f['paper_id']+':'+str(f['page']) for f in images]
                        # Rank fusion over page units, not incomparable chunk vs image IDs.
                        scores={}
                        for ranking in (ranked,figure_pages):
                            for rank,key in enumerate(dict.fromkeys(ranking)):scores[key]=scores.get(key,0)+1/(61+rank)
                        ranked=sorted(scores,key=lambda key:scores[key],reverse=True)
                elapsed=time.perf_counter()-started;timings.append(elapsed)
                raw.append({'mode':mode,**case,'ranked_pages':ranked,'latency_seconds':elapsed,
                            'metrics':{str(k):retrieval_metrics(ranked,case['relevant'],k) for k in (1,3,5)}})
        aggregate={}
        for mode in ('baseline','hybrid','text_figure_fusion'):
            selected=[r for r in raw if r['mode']==mode]
            aggregate[mode]={str(k):{name:sum(r['metrics'][str(k)][name] for r in selected)/len(selected) for name in ('recall','mrr','ndcg')} for k in (1,3,5)}
        report={'status':'PASS','dataset':'fixed synthetic 3 papers / 6 ranking queries; page-level relevance',
            'samples':len(raw),'metrics':aggregate,'latency_seconds':{'p50':percentile(timings,.5),'p95':percentile(timings,.95)},
            'notes':['Not a real scholarly corpus; no general performance improvement claim.','text_figure_fusion uses caption/metadata, not visual embeddings.','Warm local retrieval latency only; not production concurrency or model latency.'],
            'unmeasured':{'semantic_support_accuracy':None,'unsupported_claim_rate':None,'human_review_score':None,'visual_interpretation_accuracy_on_real_papers':None,'actual_api_bill':None},
            'test_root':str(fixture.TEST_ROOT),'raw_outputs':raw}
        (ROOT/'logs/scholar-evaluation.json').write_text(json.dumps(report,ensure_ascii=False,indent=2),encoding='utf-8')
        (fixture.TEST_ROOT/'benchmark-cases.json').write_text(json.dumps(queries,ensure_ascii=False,indent=2),encoding='utf-8')
        print(json.dumps({k:v for k,v in report.items() if k!='raw_outputs'},ensure_ascii=False,indent=2))


if __name__=='__main__':main()
