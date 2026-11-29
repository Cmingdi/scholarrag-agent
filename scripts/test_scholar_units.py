"""No network, no real LLM. Deterministic provenance/memory/metric tests."""
import json
import os
import sys
import unittest
from unittest.mock import patch
from pathlib import Path
from uuid import uuid4

ROOT=Path(__file__).resolve().parents[1]
os.environ['RAG_RESEARCH_DATA']=str(ROOT/'data/research-tests'/('units-'+uuid4().hex))
sys.path.insert(0,str(ROOT/'server'))
from core import research_store as catalog,scholar_store as store
from core.scholar_eval import retrieval_metrics,numeric_accuracy,percentile,configured_cost
from core.scholar_figures import CAPTION


class ScholarUnits(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        catalog.initialize();store.initialize()
        cls.actor={'id':'local-admin','role':'admin','username':'synthetic'}
        cls.kb=catalog.create_base(cls.actor,'synthetic unit fixture')
        cls.paper,_=catalog.reserve_document(cls.kb,'unit.pdf','synthetic-hash',b'unit-fixture-not-a-real-pdf')
        catalog.replace_chunks(cls.paper['id'],[{'id':cls.paper['id']+':0','page':1,'section':'methods','text':'The cohort included 40 participants.'}],1)

    def test_retrieval_exact(self):
        result=retrieval_metrics(['x','a','b'],{'a':1,'b':2},3)
        self.assertEqual(result['recall'],1);self.assertEqual(result['mrr'],.5)
        self.assertTrue(0<result['ndcg']<1)

    def test_duplicate_rank_and_empty_gold(self):
        self.assertEqual(retrieval_metrics(['a','a'],{'a':1},2)['ndcg'],1)
        self.assertIsNone(retrieval_metrics(['a'],{},2)['recall'])

    def test_percentile_and_numeric(self):
        self.assertEqual(percentile([1,2,3,4],.5),2.5)
        self.assertEqual(numeric_accuracy({'A':20,'B':40},{'A':20}),.5)

    def test_caption_not_body_reference(self):
        self.assertTrue(CAPTION.match('Figure 3. Validation results'))
        self.assertTrue(CAPTION.match('Table 2: Summary'))
        self.assertFalse(CAPTION.match('As shown in Figure 3, results differ.'))
        self.assertTrue(CAPTION.match('图3验证结果'))

    def test_cost_requires_explicit_price(self):
        with patch.dict(os.environ,{'MODEL_PRICES_JSON':'{}'}):self.assertIsNone(configured_cost('test',{}))
        prices={'test':{'currency':'TEST','input_per_million':1,'output_per_million':2}}
        with patch.dict(os.environ,{'MODEL_PRICES_JSON':json.dumps(prices)}):
            self.assertEqual(configured_cost('test',{'input_tokens':1000,'output_tokens':500})['amount'],.002)

    def test_ambiguous_reference(self):
        result,message=store.resolve_reference('它的Figure 3是什么？',[self.paper],{})
        self.assertIsNone(result);self.assertTrue(message)

    def test_stable_ordinal(self):
        papers=[{'id':'a','filename':'a.pdf'},{'id':'b','filename':'b.pdf'}]
        result,message=store.resolve_reference('第二篇为何不同？',papers,{'paper_order':['b','a']})
        self.assertIsNone(message);self.assertEqual(result['target_paper_id'],'a')

    def test_multiple_figures_need_clarification(self):
        value,message=store.resolve_reference('刚才那张图说明什么？',[self.paper],{'current_paper_id':self.paper['id'],'last_figure_ids':['a','b']})
        self.assertIsNone(value);self.assertTrue(message)

    def test_forged_excerpt_is_not_verified(self):
        source={'id':self.paper['id']+':0','doc_id':self.paper['id'],'page':1,'text':'The cohort included 999 patients.'}
        self.assertEqual(store.evidence(source)['location_status'],'unverified')

    def test_real_chunk_location(self):
        source={'id':self.paper['id']+':0','doc_id':self.paper['id'],'page':1,'text':'The cohort included 40 participants.'}
        self.assertEqual(store.evidence(source)['location_status'],'located')

    def test_long_history_budget_and_restart_read(self):
        response={'answer':'长对话合成片段。'*600,'sources':[],'receipt':{}}
        identifier=None
        for i in range(45):identifier=catalog.save_turn(self.actor,self.kb,[self.paper['id']],'agent',identifier,'合成问题'+str(i),response)
        store.update_state(identifier,{'topic':'synthetic topic','paper_order':[self.paper['id']]})
        history,state,used=store.bounded_memory(self.actor,identifier,800)
        self.assertLessEqual(used,800);self.assertTrue(history);self.assertEqual(state['topic'],'synthetic topic')
        # Fresh DB connections, same durable state; no in-process conversation cache.
        self.assertEqual(store.owned_session(self.actor,identifier)['state'],state)
        with catalog.db() as c:self.assertEqual(c.execute('SELECT count(*) FROM messages WHERE conversation_id=?',(identifier,)).fetchone()[0],45)


if __name__=='__main__':
    result=unittest.TextTestRunner(verbosity=2).run(unittest.defaultTestLoader.loadTestsFromTestCase(ScholarUnits))
    (ROOT/'logs/scholar-units.json').write_text(json.dumps({'tests':result.testsRun,'failures':len(result.failures),'errors':len(result.errors),'real_api_calls':0}),encoding='utf-8')
    raise SystemExit(not result.wasSuccessful())
