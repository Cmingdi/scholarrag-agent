import os
from pathlib import Path
from dotenv import load_dotenv


PROJECT_ROOT = Path(__file__).resolve().parents[2]
load_dotenv(PROJECT_ROOT / '.env')
os.environ.setdefault('HF_HOME', str(PROJECT_ROOT / 'data' / 'huggingface'))
os.environ.setdefault('SENTENCE_TRANSFORMERS_HOME', str(PROJECT_ROOT / 'data' / 'sentence_transformers'))
os.environ.setdefault('TIKTOKEN_CACHE_DIR', str(PROJECT_ROOT / 'data' / 'tiktoken'))
os.environ['ANONYMIZED_TELEMETRY'] = 'False'
os.environ['HF_HUB_DISABLE_TELEMETRY'] = '1'
os.environ['LANGSMITH_TRACING'] = 'false'
os.environ['LANGCHAIN_TRACING_V2'] = 'false'

OPENAI_API_KEY = os.getenv("OPENAI_API_KEY")
GROQ_API_KEY = os.getenv("GROQ_API_KEY")
GOOGLE_API_KEY = os.getenv("GOOGLE_API_KEY")
DEEPSEEK_API_KEY = os.getenv('DEEPSEEK_API_KEY')
DEEPSEEK_BASE_URL = 'https://api.deepseek.com'

TEMPFILE_UPLOAD_DIRECTORY = str(PROJECT_ROOT / 'temp' / 'uploaded_files')

MODEL_OPTIONS = {
  "deepseek": {
    "playground": "https://platform.deepseek.com/api_keys",
    "models": ["deepseek-flash", "deepseek-v4-pro"]
  },
  "groq": {
    "playground": "https://console.groq.com",
    "models": ["llama-3.1-8b-instant", "llama-3.3-70b-versatile"]
  },
  "gemini": {
    "playground": "https://ai.google.dev",
    "models": ["gemini-3.5-flash-lite", "gemini-3.8-flash"]
  }
}

VECTORSTORE_DIRECTORY = {
  key.lower(): str(PROJECT_ROOT / 'data' / f'{key.lower()}_vector_store')
  for key in MODEL_OPTIONS.keys()
}
