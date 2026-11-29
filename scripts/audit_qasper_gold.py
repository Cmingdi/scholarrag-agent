"""Audit imported human evidence against upstream bytes, not an AI support score."""
import hashlib
import io
import json
import tarfile
from pathlib import Path
from prepare_qasper_gold import normal

ROOT=Path(__file__).resolve().parents[1];BASE=ROOT/'data/evaluation/qasper-bilingual-v1'


def main():
    selection=json.loads((BASE/'selection.json').read_text(encoding='utf-8'))
    frozen=json.loads((BASE/'freeze.json').read_text(encoding='utf-8'))
    cases=json.loads((BASE/'cases.bilingual.json').read_text(encoding='utf-8'))
    units={p['id']:p for p in json.loads((BASE/'paragraphs.json').read_text(encoding='utf-8'))}
    papers={p['id']:p for p in json.loads((BASE/'papers.json').read_text(encoding='utf-8'))}
    source={};errors=[];annotation_count=0;review=[]
    for split in ('dev','test'):
        data=(BASE/(split+'.tgz')).read_bytes();assert hashlib.sha256(data).hexdigest()==selection['downloads'][split]['sha256']
        with tarfile.open(fileobj=io.BytesIO(data),mode='r:gz') as archive:
            member=next(m for m in archive.getmembers() if Path(m.name).name=='qasper-'+split+'-v0.3.json')
            source[split]=json.load(archive.extractfile(member))
    for name,digest in frozen['hashes'].items():
        if hashlib.sha256((BASE/name).read_bytes()).hexdigest()!=digest:errors.append({'file':name,'error':'frozen_file_changed'})
    for case in cases:
        paper=source[case['split']][case['paper_id']]
        qa=next(q for q in paper['qas'] if q['question_id']==case['id'])
        if qa['question']!=case['question_en']:errors.append({'id':case['id'],'error':'question_changed'})
        raw={a['annotation_id']:a for a in qa['answers']}
        if set(raw)!={a['annotation_id'] for a in case['annotations']}:errors.append({'id':case['id'],'error':'annotation_set_changed'})
        for annotation in case['annotations']:
            annotation_count+=1;actual=raw[annotation['annotation_id']]['answer']
            if actual['unanswerable'] or actual['evidence']!=annotation['evidence_quotes']:errors.append({'id':case['id'],'error':'human_evidence_changed'})
            actual_text={normal(q) for q in actual['evidence']}
            mapped_text={normal(units[key]['text']) for key in annotation['paragraph_ids']}
            if actual_text!=mapped_text:errors.append({'id':case['id'],'error':'paragraph_mapping_incomplete'})
            if any(units[key]['paper_id']!=case['paper_id'] for key in annotation['paragraph_ids']):errors.append({'id':case['id'],'error':'cross_paper_evidence'})
        review.append({'case_id':case['id'],'split':case['split'],'paper_title':papers[case['paper_id']]['title'],
            'question_en':case['question_en'],'question_zh':case['question_zh'],'source_annotations':case['annotations'],
            'translation_equivalence_review':{'status':'pending_human_review','reviewer':None,'reviewed_at':None,'reason':None},
            'note':'只审核中英文等价性；修改译文需建立新的数据集版本，不覆盖已冻结评测。'})
    report={'status':'PASS' if not errors else 'FAIL','paper_count':len(papers),'question_count':len(cases),'human_annotation_records':annotation_count,
        'upstream_human_gold_questions_verified':len(cases) if not errors else None,'new_local_human_review':False,
        'chinese_translations_human_reviewed':0,'physical_pdf_pages_verified':0,'errors':errors,'paid_api_calls':0,
        'scope':'integrity audit against public upstream human annotations; not independent expert reannotation'}
    (BASE/'gold-audit.json').write_text(json.dumps(report,ensure_ascii=False,indent=2),encoding='utf-8')
    target=BASE/'translation-review-template.json'
    if not target.exists():target.write_text(json.dumps(review,ensure_ascii=False,indent=2),encoding='utf-8')
    (ROOT/'logs/bilingual-gold-audit.json').write_text(json.dumps(report,ensure_ascii=False,indent=2),encoding='utf-8')
    print(json.dumps(report,ensure_ascii=False,indent=2));assert not errors

if __name__=='__main__':main()
