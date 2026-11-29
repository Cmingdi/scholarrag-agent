"""Test the actual LangChain retrieval chain with a clearly labelled fake LLM."""
import sys
from pathlib import Path
from unittest.mock import patch

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT / 'server'))
from fastapi.testclient import TestClient
from langchain_core.language_models.fake_chat_models import FakeListChatModel
from main import app

with TestClient(app) as client:
    with patch('core.llm_chain_factory.get_llm', return_value=FakeListChatModel(responses=['MOCK ONLY: ORCHID-7429'])):
        response = client.post('/chat', json={'model_provider': 'deepseek', 'model_name': 'deepseek-flash',
                                             'message': 'What is the Aurora laboratory access code?'})
        assert response.json()['data'] == 'MOCK ONLY: ORCHID-7429', response.json()
        print('PASS: actual retrieval chain + mock LLM; this is NOT a real model test.')
    assert client.post('/chat', json={}).status_code == 422
    print('PASS: request validation')
