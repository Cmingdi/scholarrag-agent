"""Metric and unit-identity invariants; no external calls."""
import json
import sys
import unittest
from pathlib import Path

ROOT=Path(__file__).resolve().parents[1];sys.path.insert(0,str(ROOT/'scripts'))
from evaluate_bilingual_gold import score
from core.scholar_retrieval import fuse,identity
from prepare_qasper_gold import prepare


class EvaluationTests(unittest.TestCase):
    def test_union_recall_and_alternative_complete(self):
        result=score(['a','b'],[{'paragraph_ids':['a','b']},{'paragraph_ids':['c']}],2)
        self.assertAlmostEqual(result['recall'],2/3);self.assertEqual(result['complete_any_annotation'],1)
    def test_partial_evidence_not_complete(self):
        self.assertEqual(score(['a'],[{'paragraph_ids':['a','b']}],1)['complete_any_annotation'],0)
    def test_missing_gold_zero(self):self.assertEqual(score(['x'],[{'paragraph_ids':['a']}],3)['recall'],0)
    def test_no_pdf_page_invented(self):
        item={'doc_id':'paper','unit_id':'original-paragraph-id','text':'evidence'}
        self.assertEqual(identity(item)[1],'original-paragraph-id');self.assertEqual(len(fuse({'one':[item],'two':[item]})),1)
    def test_mixed_visual_evidence_excluded(self):
        paper={'full_text':[{'section_name':'Methods','paragraphs':['original text']}],'qas':[{'question_id':'q','question':'x',
            'answers':[{'annotation_id':'a','answer':{'unanswerable':False,'evidence':['FLOAT SELECTED: Figure 1']}}]}]}
        _,questions,excluded=prepare('p',paper,'dev');self.assertFalse(questions);self.assertIn('q',excluded)
    def test_unmatched_gold_never_fuzzily_assigned(self):
        paper={'full_text':[{'section_name':'Methods','paragraphs':['Original evidence']}],'qas':[{'question_id':'q','question':'x',
            'answers':[{'annotation_id':'a','answer':{'unanswerable':False,'evidence':['Different evidence']}}]}]}
        _,questions,excluded=prepare('p',paper,'dev');self.assertFalse(questions);self.assertEqual(excluded['q'],'evidence_not_exact_paragraph')
    def test_case_and_translation_freeze(self):
        base=ROOT/'data/evaluation/qasper-bilingual-v1';cases=json.loads((base/'cases.bilingual.json').read_text(encoding='utf-8'))
        self.assertEqual(len(cases),120);self.assertEqual(len({c['id'] for c in cases}),120)
        self.assertTrue(all(c['question_zh'] and c['translation_status']=='AI_translated_pending_human_equivalence_review' for c in cases))

if __name__=='__main__':
    result=unittest.TextTestRunner(verbosity=2).run(unittest.defaultTestLoader.loadTestsFromTestCase(EvaluationTests))
    (ROOT/'logs/bilingual-eval-unit.json').write_text(json.dumps({'tests':result.testsRun,'failures':len(result.failures),'errors':len(result.errors),'paid_api_calls':0}),encoding='utf-8')
    raise SystemExit(not result.wasSuccessful())
