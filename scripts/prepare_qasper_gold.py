"""Import existing public human annotations; never invent annotators or PDF pages."""
import hashlib
import io
import json
import re
import tarfile
from pathlib import Path
import requests

ROOT=Path(__file__).resolve().parents[1]
OUT=ROOT/'data/evaluation/qasper-bilingual-v1'
REVISION='fdc9d8214fbab5dd782958601db4d678e6934a54'
URLS={'dev':'https://qasper-dataset.s3.us-west-2.amazonaws.com/qasper-train-dev-v0.3.tgz',
      'test':'https://qasper-dataset.s3.us-west-2.amazonaws.com/qasper-test-and-evaluator-v0.3.tgz'}


def normal(text):return re.sub(r'\s+',' ',text).strip()
def digest(data):return hashlib.sha256(data).hexdigest()


def prepare(paper_id,paper,split):
    paragraphs=[];mapping={}
    for s,section in enumerate(paper['full_text']):
        for p,text in enumerate(section['paragraphs']):
            if not text.strip():continue
            key=paper_id+':P'+digest(normal(text).encode())[:16]
            if key not in {row['id'] for row in paragraphs}:
                paragraphs.append({'id':key,'paper_id':paper_id,'section_index':s,'paragraph_index':p,'section':section['section_name'],'text':text})
            mapping[normal(text)]=key
    cases=[];excluded={}
    for qa in paper['qas']:
        annotations=[];reason=None
        if not qa.get('answers'):reason='no_annotations'
        for annotation in qa.get('answers',[]):
            value=annotation['answer'];evidence=value.get('evidence',[])
            if value.get('unanswerable'):reason='unanswerable_or_annotator_disagreement';break
            if not evidence:reason='empty_evidence';break
            if any('FLOAT SELECTED' in e for e in evidence):reason='visual_evidence_not_text_retrieval';break
            if any(normal(e) not in mapping for e in evidence):reason='evidence_not_exact_paragraph';break
            annotations.append({'annotation_id':annotation['annotation_id'],'paragraph_ids':list(dict.fromkeys(mapping[normal(e)] for e in evidence)),
                'evidence_quotes':evidence,'provenance':'original_QASPER_human_annotation'})
        if reason:excluded[qa['question_id']]=reason;continue
        cases.append({'id':qa['question_id'],'paper_id':paper_id,'split':split,'question_en':qa['question'],'question_zh':None,
            'gold_status':'published_human_evidence','gold_source':'QASPER-v0.3','annotations':annotations,
            'translation_status':'not_translated','pdf_page_gold':None})
    return paragraphs,cases,excluded


def main():
    OUT.mkdir(parents=True,exist_ok=True)
    if (OUT/'selection.json').exists():raise SystemExit('Selection already frozen; use existing version or create a new explicit dataset version.')
    card_url=f'https://huggingface.co/datasets/allenai/qasper/raw/{REVISION}/README.md'
    response=requests.get(card_url,timeout=45);response.raise_for_status();assert 'cc-by-4.0' in response.text
    (OUT/'DATASET_CARD.md').write_text(response.text,encoding='utf-8')
    papers=[];cases=[];paragraphs=[];excluded={};downloads={}
    # Fixed sampling before any ranking: SHA256(id), 20 papers/split, 3 questions/paper.
    for split,url in URLS.items():
        archive_path=OUT/(split+'.tgz')
        if not archive_path.exists():
            response=requests.get(url,timeout=120);response.raise_for_status();archive_path.write_bytes(response.content)
        raw=archive_path.read_bytes();downloads[split]={'url':url,'sha256':digest(raw)}
        with tarfile.open(fileobj=io.BytesIO(raw),mode='r:gz') as archive:
            target='qasper-'+split+'-v0.3.json'
            member=next(m for m in archive.getmembers() if Path(m.name).name==target)
            assert member.isfile() and member.size<150_000_000
            source=json.load(archive.extractfile(member))
        accepted=0
        for identifier,paper in sorted(source.items(),key=lambda pair:digest(pair[0].encode())):
            units,questions,reasons=prepare(identifier,paper,split);excluded.update(reasons)
            if len(questions)<3:continue
            selected=sorted(questions,key=lambda c:digest(c['id'].encode()))[:3]
            papers.append({'id':identifier,'title':paper['title'],'split':split,'abstract':paper['abstract'],'source':'QASPER dataset full text; not an original PDF',
                'content_sha256':digest(json.dumps(paper['full_text'],ensure_ascii=False,sort_keys=True).encode()),'license':'CC-BY-4.0 dataset license'})
            paragraphs.extend(units);cases.extend(selected);accepted+=1
            if accepted==20:break
        assert accepted==20,(split,accepted)
    assert not ({p['id'] for p in papers if p['split']=='dev'} & {p['id'] for p in papers if p['split']=='test'})
    (OUT/'papers.json').write_text(json.dumps(papers,ensure_ascii=False,indent=2),encoding='utf-8')
    (OUT/'paragraphs.json').write_text(json.dumps(paragraphs,ensure_ascii=False,indent=2),encoding='utf-8')
    (OUT/'cases.source.json').write_text(json.dumps(cases,ensure_ascii=False,indent=2),encoding='utf-8')
    selection={'dataset':'QASPER-v0.3','upstream_revision':REVISION,'license':'CC-BY-4.0','source_card':card_url,
        'paper_count':len(papers),'question_count':len(cases),'paragraph_count':len(paragraphs),'sampling_rule':'sha256 paper ID ascending; first20 eligible per original split; first3 sha256-sorted eligible question IDs per paper',
        'downloads':downloads,'filters':'all original annotations must be answerable, nonempty, text-only, exactly mapped to full-text paragraphs',
        'excluded_annotation_questions':excluded,'source_cases_sha256':digest((OUT/'cases.source.json').read_bytes()),'no_ranking_used_for_selection':True,
        'gold_unit':'original dataset paragraph, NOT physical PDF page','local_human_review_performed':False,'paid_api_calls':0}
    (OUT/'selection.json').write_text(json.dumps(selection,ensure_ascii=False,indent=2),encoding='utf-8')
    print(json.dumps({k:v for k,v in selection.items() if k not in {'excluded_annotation_questions','downloads'}},ensure_ascii=False,indent=2))

if __name__=='__main__':main()
