"""Keep exposed splits, add an unused paper holdout, and write pending review tasks."""
import csv
import hashlib
import io
import json
import re
import tarfile
from pathlib import Path
from prepare_qasper_gold import prepare,digest

ROOT=Path(__file__).resolve().parents[1];BASE=ROOT/'data/evaluation/cross-language-v052';OLD=ROOT/'data/evaluation/qasper-bilingual-v1'


def main():
    BASE.mkdir(parents=True,exist_ok=True)
    if (BASE/'cases.json').exists():raise SystemExit('Dataset already prepared; do not overwrite frozen labels')
    cases=json.loads((OLD/'cases.bilingual.json').read_text(encoding='utf-8'));papers=json.loads((OLD/'papers.json').read_text(encoding='utf-8'));units=json.loads((OLD/'paragraphs.json').read_text(encoding='utf-8'))
    used={p['id'] for p in papers};hashes={p['content_sha256'] for p in papers}
    with tarfile.open(fileobj=io.BytesIO((OLD/'test.tgz').read_bytes()),mode='r:gz') as archive:
        member=next(m for m in archive.getmembers() if Path(m.name).name=='qasper-test-v0.3.json');source=json.load(archive.extractfile(member))
    count=0
    for identifier,paper in sorted(source.items(),key=lambda pair:digest(pair[0].encode())):
        content=digest(json.dumps(paper['full_text'],ensure_ascii=False,sort_keys=True).encode())
        if identifier in used or content in hashes:continue
        paragraphs,questions,_=prepare(identifier,paper,'fresh')
        if len(questions)<3:continue
        chosen=sorted(questions,key=lambda c:digest(c['id'].encode()))[:3]
        papers.append({'id':identifier,'title':paper['title'],'split':'fresh','abstract':paper['abstract'],'content_sha256':content,'license':'CC-BY-4.0 dataset license'})
        units.extend(paragraphs);cases.extend(chosen);used.add(identifier);hashes.add(content);count+=1
        if count==10:break
    assert count==10
    for name,value in [('cases.json',cases),('papers.json',papers),('paragraphs.json',units)]:
        (BASE/name).write_text(json.dumps(value,ensure_ascii=False,indent=2),encoding='utf-8')
    # Stratify DEV only, never pick review tasks using final-test failures.
    patterns={'methods':r'method|approach|model|train|learn','dataset':r'data|corpus|annotat','metrics':r'metric|score|evaluation|recall',
              'numeric':r'how (?:much|many|big|long)|size|length|time','acronym':r'\b[A-Z]{2,}\b','long_sentence':r'.{90}'}
    selected={}
    for category,pattern in patterns.items():
        group=[c for c in cases if c['split']=='dev' and re.search(pattern,c['question_en'],re.I if category!='acronym' else 0)]
        group.sort(key=lambda c:hashlib.sha256((category+c['id']).encode()).hexdigest())
        for case in group[:5]:selected.setdefault(case['id'],(case,[]))[1].append(category)
    for case in cases:
        if case['split']=='dev' and len(selected)<24:selected.setdefault(case['id'],(case,['extra_dev']))
    rows=[]
    for case,categories in list(selected.values())[:30]:
        rows.append({'question_id':case['id'],'paper_id':case['paper_id'],'original_english':case['question_en'],'translated_chinese':case['question_zh'],
            'terminology_correct':'','semantic_equivalent':'','ambiguity':'','corrected_chinese':'','reviewer_status':'pending','reviewer':'','reviewed_at':'','strata':';'.join(categories)})
    with (ROOT/'TRANSLATION_REVIEW.csv').open('w',encoding='utf-8-sig',newline='') as stream:
        writer=csv.DictWriter(stream,fieldnames=list(rows[0]));writer.writeheader();writer.writerows(rows)
    metadata={'old_test_status':'EXPOSED: prior published results already viewed; report as exposed regression test',
        'dev_questions':60,'exposed_test_questions':60,'fresh_questions':30,'fresh_papers':10,'fresh_status':'unused IDs and content hashes, selected before ranking',
        'translation_review_tasks':len(rows),'all_reviews_pending':True,'paid_api_calls':0,'new_local_human_gold':0}
    (BASE/'data-plan.json').write_text(json.dumps(metadata,indent=2),encoding='utf-8')
    print(json.dumps(metadata,indent=2))
    print('\n'.join(str(i)+' | '+c['question_en'] for i,c in enumerate(cases) if c['split']=='fresh'))

if __name__=='__main__':main()
