"""Fail closed on unreviewed labels. A reviewer declaration is not proof of expertise."""
import argparse
import json
import sys
from pathlib import Path

ROOT=Path(__file__).resolve().parents[1];sys.path.insert(0,str(ROOT/'server'))
from core.scholar_quality import excerpt_check


def validate(cases,manifest,root):
    papers={r['doi']:r for r in manifest if r['status']=='downloaded'};errors=[];seen=set()
    for case in cases:
        identifier=case.get('id')
        if not identifier or identifier in seen:errors.append({'id':identifier,'error':'missing_or_duplicate_case_id'})
        seen.add(identifier)
        if case.get('label_status')!='human_reviewed' or not case.get('reviewer') or not case.get('reviewed_at'):
            errors.append({'id':identifier,'error':'human_review_declaration_missing'});continue
        evidence=case.get('expected_evidence',[])
        if not evidence:errors.append({'id':identifier,'error':'no_expected_evidence'});continue
        for item in evidence:
            paper=papers.get(item.get('doi'))
            if not paper or paper['split']!=case.get('split'):errors.append({'id':identifier,'error':'paper_split_mismatch'});continue
            if item.get('pdf_sha256')!=paper['pdf_sha256']:errors.append({'id':identifier,'error':'paper_version_mismatch'});continue
            try:matched=excerpt_check(root/paper['pdf'],int(item['page']),item['quote'])
            except (KeyError,ValueError,TypeError,FileNotFoundError):matched=False
            if not matched:errors.append({'id':identifier,'error':'quote_page_mismatch'})
    return {'ready_for_human_gold_evaluation':bool(cases) and not errors,'cases':len(cases),'errors':errors,
            'note':'程序检查来源和复核声明，不能证明标注者是人或其判断正确；需实际独立人工复核流程。'}


def main():
    parser=argparse.ArgumentParser();parser.add_argument('--labels',type=Path,default=ROOT/'data/evaluation/v050-public/dev-annotation-candidates.json');args=parser.parse_args()
    root=ROOT/'data/evaluation/v050-public';manifest=json.loads((root/'manifest.json').read_text(encoding='utf-8'))
    report=validate(json.loads(args.labels.read_text(encoding='utf-8')),manifest,root)
    (ROOT/'logs/v050-gold-readiness.json').write_text(json.dumps(report,ensure_ascii=False,indent=2),encoding='utf-8')
    print(json.dumps(report,ensure_ascii=False,indent=2))
    # Readiness report is a successful diagnostic, not a PASS quality benchmark.

if __name__=='__main__':main()
