"""Independent deterministic counterexamples; no network or paid model calls."""
import json
import sys
import unittest
from pathlib import Path
from unittest.mock import patch

ROOT=Path(__file__).resolve().parents[1];sys.path.insert(0,str(ROOT/'server'))
from core.scholar_retrieval import classify,fuse,diversify,rerank
from core.scholar_quality import numeric_check,structured_visual,unsupported_sentences,normalize,claim_segments
from core.scholar_store import resolve_reference

def item(index,page=1,text=None):return {'id':str(index),'doc_id':'A','page':page,'text':text or str(index)}

class QualityTests(unittest.TestCase):
    def test_raw_scores_are_not_fused(self):
        a,b=item(1),item(2)
        self.assertEqual(fuse({'v':[dict(a,rank=999999),b],'b':[b,dict(a,rank=-100000)]})[0]['fusion_score'],fuse({'v':[a,b],'b':[b,a]})[0]['fusion_score'])
    def test_duplicate_channel_does_not_boost(self):
        a,b=item(1),item(2)
        self.assertEqual(fuse({'v':[a,a,a,b]}),fuse({'v':[a,b]}))
    def test_whitespace_duplicates(self):self.assertEqual(len(fuse({'a':[item(1,text='A  B')],'b':[item(2,text='A B')]})),1)
    def test_distinct_pages_not_collapsed(self):self.assertEqual(len(fuse({'a':[item(1,1,'same'),item(2,2,'same')]})),2)
    def test_no_early_duplicate_truncation(self):
        result=diversify([item(i,1) for i in range(10)]+[item(20,2)],3)
        self.assertEqual([r['page'] for r in result],[1,1,2])
    def test_comparison_coverage(self):
        result=diversify([item(1),item(2),dict(item(3),doc_id='B')],2,cover_ids=['A','B'])
        self.assertEqual({r['doc_id'] for r in result},{'A','B'})
    def test_query_routes(self):
        for query,kind in [('Figure 12b是否支持','figure'),('Table 7 data','figure'),('第37页中的方法','page'),('page 999','page'),('10.1371/journal.pcbi.1003285','doi'),('cohort recruitment','methods'),('AUC是多少','numeric'),('biological role','semantic')]:
            with self.subTest(query=query):self.assertEqual(classify(query)['type'],kind)
    def test_reranker_no_download_fallback(self):
        with patch.dict('os.environ',{'RAG_RERANKER_PATH':'Z:/missing/scholar-test'}):self.assertEqual(rerank('x',[item(1)])[1]['status'],'local_model_missing')
    def test_reranker_contract(self):
        fake=type('Model',(),{'predict':lambda self,*a,**k:[.1,.9]})()
        with patch.dict('os.environ',{'RAG_RERANKER_PATH':str(ROOT)}),patch('core.scholar_retrieval.local_reranker',return_value=fake):
            result,status=rerank('x',[item(1),item(2)]);self.assertEqual(result[0]['id'],'2');self.assertTrue(status['neural'])
    def test_units_equivalent(self):self.assertFalse(numeric_check('duration 1000 ms [S1]','duration 1 s')['quantity_warnings'])
    def test_units_wrong_dimension(self):self.assertTrue(numeric_check('dose 50 mg','length 50 mm')['quantity_warnings'])
    def test_number_substring_not_match(self):self.assertIn('20',numeric_check('20 participants','120 participants')['literal_numbers_missing'])
    def test_percentage_mismatch(self):self.assertTrue(numeric_check('90%','0.90')['quantity_warnings'])
    def test_unreadable_values_rejected(self):
        value=dict(chart_type='x',variables=[],readings=[{'reading_type':'unreadable','value':5}],trends=[],uncertainties=[],answer='x')
        self.assertEqual(structured_visual(json.dumps(value))['status'],'unsafe_unreadable_value')
    def test_no_fake_structured_prose(self):self.assertIsNone(structured_visual('some model prose')['facts'])
    def test_unsupported_marks_not_semantic_certification(self):
        self.assertEqual(len(unsupported_sentences('这是一个没有任何引用的重要实验结论需要核对。',{'S1'})),1)
        self.assertFalse(unsupported_sentences('这是一个附有来源的重要实验结论需要核对[S1]。',{'S1'}))
    def test_pdf_normalization(self):self.assertEqual(normalize('ofﬁce\n data'),normalize('office data'))
    def test_excerpt_normalization_preserves_unit_case(self):self.assertNotEqual(normalize('5 mM'),normalize('5 mm'))
    def test_citation_after_stop_is_attached(self):
        parts=claim_segments('样本量是四十人。[S1]结果需要核对。[S2]')
        self.assertIn('[S1]',parts[0]);self.assertIn('[S2]',parts[1])
    def test_correction_and_stale_context(self):
        papers=[{'id':str(i),'filename':f'paper{i}.pdf'} for i in range(1,5)]
        resolved,_=resolve_reference('不是第二篇，是第三篇的方法',papers,{'current_paper_id':'2'})
        self.assertEqual(resolved['target_paper_id'],'3')
        self.assertIsNotNone(resolve_reference('它的设计呢',papers,{'current_paper_id':'missing'})[1])
    def test_filename_overrides_old_paper(self):
        resolved,_=resolve_reference('paper2.pdf的结论',[{'id':'1','filename':'paper1.pdf'},{'id':'2','filename':'paper2.pdf'}],{'current_paper_id':'1'})
        self.assertEqual(resolved['target_paper_id'],'2')
    def test_figure_memory(self):
        resolved,_=resolve_reference('刚才那张图有什么局限',[{'id':'1','filename':'paper1.pdf'}],{'current_paper_id':'1','current_figure_label':'Figure 7b','last_figure_ids':['x']})
        self.assertIn('Figure 7b',resolved['question'])

if __name__=='__main__':
    result=unittest.TextTestRunner(verbosity=2).run(unittest.defaultTestLoader.loadTestsFromTestCase(QualityTests))
    (ROOT/'logs/v050-unit.json').write_text(json.dumps({'tests':result.testsRun,'failures':len(result.failures),'errors':len(result.errors),'paid_api_calls':0}),encoding='utf-8')
    raise SystemExit(not result.wasSuccessful())
