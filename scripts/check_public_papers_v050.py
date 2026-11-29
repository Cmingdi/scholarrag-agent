"""Public DEV papers only: real PDF/index/figure/excerpt smoke, no LLM or human gold."""
import hashlib
import json
import os
import sys
import time
import xml.etree.ElementTree as ET
from pathlib import Path
from fastapi.testclient import TestClient

ROOT=Path(__file__).resolve().parents[1];sys.path.insert(0,str(ROOT/'scripts'))
import check_scholar as fixture
from core.scholar_retrieval import retrieve
from core import scholar_store as store
from core.scholar_quality import excerpt_check
from core.scholar_figures import find


def main():
    os.environ['RAG_RERANKER_PATH']=str(ROOT/'data/models/ms-marco-MiniLM-L6-v2')
    base=ROOT/'data/evaluation/v050-public';manifest=json.loads((base/'manifest.json').read_text(encoding='utf-8'))
    rows=[e for e in manifest if e['status']=='downloaded' and e['split']=='dev'];assert rows
    samples=[];questions=[]
    with TestClient(fixture.app,base_url='http://127.0.0.1') as client:
        token=client.post('/research/auth/login',json={'username':'scholar-test-admin','password':'Synthetic-Scholar-Admin-42!'}).json()['token'];h={'Authorization':'Bearer '+token}
        actor=client.get('/research/auth/me',headers=h).json()
        kb=client.post('/research/knowledge-bases',headers=h,json={'name':'Public CC-BY DEV smoke, not human gold'}).json()['id']
        uploaded=client.post(f'/research/knowledge-bases/{kb}/documents',headers=h,files=[('files',(row['pdf'],(base/row['pdf']).read_bytes(),'application/pdf')) for row in rows]).json()['documents']
        assert len(uploaded)==len(rows) and all('id' in row for row in uploaded)
        deadline=time.monotonic()+240
        while time.monotonic()<deadline:
            papers=client.get(f'/research/knowledge-bases/{kb}/documents',headers=h).json()
            if all(p['status']=='ready' for p in papers):break
            time.sleep(.25)
        assert all(p['status']=='ready' for p in papers),papers
        for doc in papers:client.post('/research/scholar/papers/'+doc['id']+'/scan',headers=h).raise_for_status()
        for row in rows:
            paper=next(p for p in papers if p['filename']==row['pdf'])
            # Publisher metadata corrects PDF-property omissions, with provenance explicit.
            client.put('/research/scholar/papers/'+paper['id']+'/metadata',headers=h,json={'fields':{'title':row['title'],'doi':row['doi']}}).raise_for_status()
            tree=ET.parse(base/row['xml']);sections=tree.findall('.//body//sec')
            for section_index,section in enumerate(sections[:8]):
                title=section.findtext('title')
                if not title:continue
                query='What does this article recommend about '+title+'?'
                trace={};ranked=retrieve(query,[paper],explain=trace)
                verified=[]
                for item in ranked[:3]:
                    source=store.evidence(item);record=store.evidence_record(actor,source['evidence_id'])
                    verified.append({'page':item['page'],'evidence_id':source['evidence_id'],'excerpt_matches_pdf':record.get('excerpt_matches_pdf',False),'text_excerpt':item['text'][:180]})
                samples.append({'doi':row['doi'],'query':query,'retrieval_trace':trace,'top_sources':verified})
                if section_index<2:
                    neural_trace={};neural=retrieve(query,[paper],mode='neural',explain=neural_trace)
                    assert neural and neural_trace['reranker']['status']=='applied'
                    samples.append({'doi':row['doi'],'query':query,'local_neural_engineering_smoke':True,'retrieval_trace':neural_trace,
                        'note':'ranking computed locally; no human gold, no quality improvement assertion'})
                questions.append({'id':row['doi']+':'+str(len(questions)),'split':'dev','question':query,'paper_dois':[row['doi']],
                    'category':'methods_or_recommendations','expected_evidence':[],'label_status':'pending_human_review','reviewer':None,'generated_by':'section_title_template_not_human'})
            figures=find(actor,kb,[paper['id']])
            samples.append({'doi':row['doi'],'pages':paper['pages'],'chunks':paper['chunks'],'detected_figures':[{'id':f['id'],'page':f['page'],'label':f['label'],'crop_status':f['status']} for f in figures]})
            for query in (row['pdf']+' 第1页',row['doi']):
                result=retrieve(query,papers);assert result and all(x['doc_id']==paper['id'] for x in result)
            assert excerpt_check(base/row['pdf'],1, next(x['text'] for x in retrieve(row['pdf']+' 第1页',papers)))
        assert all(e['excerpt_matches_pdf'] for sample in samples for e in sample.get('top_sources',[]))
    (base/'dev-annotation-candidates.json').write_text(json.dumps(questions,ensure_ascii=False,indent=2),encoding='utf-8')
    # A separate held-out inventory, never indexed or ranked by this script.
    (base/'heldout-inventory.json').write_text(json.dumps([{'doi':e['doi'],'sha256':e['pdf_sha256'],'split':'test','label_status':'unannotated','retrieval_evaluated':False} for e in manifest if e['split']=='test' and e['status']=='downloaded'],indent=2),encoding='utf-8')
    report={'status':'PASS','real_public_papers_indexed':len(rows),'heldout_papers_not_evaluated':sum(e['split']=='test' and e['status']=='downloaded' for e in manifest),
        'candidate_questions':len(questions),'human_gold_questions':0,'scope':'engineering smoke and source consistency only; no semantic retrieval quality metric','paid_model_calls':0,
        'raw_samples':samples,'manifest_hash':hashlib.sha256((base/'manifest.json').read_bytes()).hexdigest(),'test_root':str(fixture.TEST_ROOT)}
    (ROOT/'logs/v050-public-smoke.json').write_text(json.dumps(report,ensure_ascii=False,indent=2),encoding='utf-8');print(json.dumps({k:v for k,v in report.items() if k!='raw_samples'},ensure_ascii=False,indent=2))

if __name__=='__main__':main()
