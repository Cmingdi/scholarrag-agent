"""Cross-language safety/control tests without model inference or network."""
import json
import os
import sqlite3
import sys
import unittest
from pathlib import Path
from unittest.mock import patch
from uuid import uuid4

ROOT=Path(__file__).resolve().parents[1];sys.path.insert(0,str(ROOT/'server'))
from core import cross_language as cross
from core import research_store as catalog


class ModelStub:
    def __init__(self):self.inputs=[]
    def encode(self,texts,**kwargs):
        import numpy as np
        self.inputs.extend(texts);return np.array([[1.,0.] for _ in texts])


class CrossTests(unittest.TestCase):
    def setUp(self):
        self.root=ROOT/'data/research-tests'/('v052-'+uuid4().hex);self.root.mkdir(parents=True)
        self.patches=[patch.object(catalog,'DATA_ROOT',self.root),patch.object(catalog,'DB_PATH',self.root/'catalog.sqlite3'),patch('core.cross_language.manifest',return_value={'revision':'synthetic-test-only'})]
        for p in self.patches:p.start()
    def tearDown(self):
        for p in reversed(self.patches):p.stop()
    def test_prefixes(self):
        embed=cross.E5Embeddings.__new__(cross.E5Embeddings);embed.model=ModelStub()
        embed.embed_query('中文问题');embed.embed_documents(['English evidence'])
        self.assertEqual(embed.model.inputs,['query: 中文问题','passage: English evidence'])
    def test_english_passthrough_no_translation(self):
        with patch('core.cross_language.translation_model',side_effect=AssertionError('must not load')):
            self.assertEqual(cross.translate('Which dataset?')['status'],'english_passthrough')
    def test_generated_chinese_scope_label_not_language(self):self.assertFalse(cross.chinese('Which dataset?\n明确研究对象：study.pdf'))
    def test_bare_pronoun_followup_keeps_paper(self):
        from core.scholar_store import resolve_reference
        papers=[{'id':'one','filename':'one.pdf'},{'id':'two','filename':'two.pdf'}]
        for question in ('它有多少参与者？','Does it use validation?'):
            resolved,clarification=resolve_reference(question,papers,{'current_paper_id':'one'})
            self.assertIsNone(clarification);self.assertEqual(resolved['target_paper_id'],'one')
    def test_english_ordinal_and_correction(self):
        from core.scholar_store import resolve_reference
        papers=[{'id':'one','filename':'one.pdf'},{'id':'two','filename':'two.pdf'}]
        for question in ('the second paper','not the first paper, I mean the 2nd paper'):
            resolved,clarification=resolve_reference(question,papers,{'paper_order':['one','two']})
            self.assertIsNone(clarification);self.assertEqual(resolved['target_paper_id'],'two')
    def test_english_figure_followup(self):
        from core.scholar_store import resolve_reference
        value,message=resolve_reference('What does that figure show?',[{'id':'one','filename':'one.pdf'}],{'current_paper_id':'one','current_figure_label':'Figure 3','last_figure_ids':['f3']})
        self.assertIsNone(message);self.assertIn('Figure 3',value['question']);self.assertEqual(value['target_paper_id'],'one')
    def test_disable(self):
        with patch.dict(os.environ,{'RAG_TRANSLATION_ENABLED':'false'}):self.assertEqual(cross.translate('数据集？')['status'],'disabled')
    def test_correction_owner_isolation(self):
        cross.correct_translation('one','用了什么数据集？','Which dataset was used?')
        self.assertEqual(cross.translate('用了什么数据集？','one')['status'],'human_user_correction')
        with patch('core.cross_language.translation_model',side_effect=RuntimeError('synthetic failure')):
            self.assertEqual(cross.translate('用了什么数据集？','two')['status'],'failure')
        with cross.cache_connection() as c:self.assertEqual(c.execute("SELECT count(*) FROM translations WHERE status='failure'").fetchone()[0],1)
    def test_no_fake_english_correction(self):
        with self.assertRaises(ValueError):cross.correct_translation('one','问题','仍然是中文')
    def test_failure_does_not_rerank_raw_chinese_with_english_model(self):
        from langchain_core.documents import Document
        from core.scholar_retrieval import retrieve
        from unittest.mock import MagicMock
        vector=MagicMock();vector.similarity_search.return_value=[Document(id='c1',page_content='Original evidence',metadata={'doc_id':'D','page':1})]
        trace={}
        with patch.dict(os.environ,{'RAG_CROSS_LANGUAGE_MODE':'translation'}),patch('core.cross_language.retrieve_cross',side_effect=RuntimeError('synthetic route failure')),patch('core.research_index.vector_store',return_value=vector),patch('core.research_store.lexical_search',return_value=[]),patch('core.scholar_retrieval.rerank',side_effect=AssertionError('raw Chinese must not reach English model')):
            result=retrieve('中文问题',[{'id':'D','filename':'paper.pdf','version':1}],mode='neural',explain=trace)
        self.assertEqual(result[0]['id'],'c1');self.assertEqual(trace['cross_language_fallback']['reranker'],'skipped_raw_chinese_english_model')
    def test_resume_index_and_original_ids(self):
        with sqlite3.connect(catalog.DB_PATH) as c:
            c.execute('CREATE TABLE chunks(id TEXT,doc_id TEXT,page INTEGER,section TEXT,text TEXT)')
            c.executemany('INSERT INTO chunks VALUES(?,?,?,?,?)',[(str(i),'D',i+1,'general','text '+str(i)) for i in range(35)])
        class FakeStore:
            def __init__(self):self.rows={};self.fail=True;self.calls=[]
            def get(self,**kwargs):return {'ids':list(self.rows),'metadatas':list(self.rows.values())}
            def add_documents(self,docs,ids):
                self.calls.extend(ids)
                for doc,key in zip(docs,ids):self.rows[key]=doc.metadata
                if self.fail:self.fail=False;raise RuntimeError('synthetic interrupt after persisted batch')
            def delete(self,ids):
                for key in ids:self.rows.pop(key)
        store=FakeStore()
        with patch('core.cross_language.multilingual_store',return_value=store),patch('core.cross_language.fingerprint',return_value={'test':True}):
            with self.assertRaises(RuntimeError):cross.ensure_index([{'id':'D','kb_id':'K'}])
            result=cross.ensure_index([{'id':'D','kb_id':'K'}])
            self.assertEqual(result['updated_chunks'],19);self.assertEqual(len(store.calls),35)
            self.assertEqual(store.rows['10']['page'],11)
            self.assertEqual(cross.ensure_index([{'id':'D','kb_id':'K'}])['updated_chunks'],0)
    def test_index_model_mismatch_blocks_load(self):
        root=self.root/'chroma-e5-small-v1';root.mkdir();(root/'embedding-fingerprint.json').write_text('{}')
        cross.multilingual_store.cache_clear()
        with patch('core.cross_language.fingerprint',return_value={'revision':'different'}):
            with self.assertRaises(ValueError):cross.multilingual_store()
        cross.multilingual_store.cache_clear()

if __name__=='__main__':
    result=unittest.TextTestRunner(verbosity=2).run(unittest.defaultTestLoader.loadTestsFromTestCase(CrossTests))
    (ROOT/'logs').mkdir(parents=True, exist_ok=True)
    (ROOT/'logs/v052-unit.json').write_text(json.dumps({'tests':result.testsRun,'failures':len(result.failures),'errors':len(result.errors),'paid_api_calls':0}),encoding='utf-8')
    raise SystemExit(not result.wasSuccessful())
