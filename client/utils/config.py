import os
from pathlib import Path
from dotenv import load_dotenv

load_dotenv(Path(__file__).resolve().parents[2] / '.env')
API_URL = os.getenv('API_URL', 'http://127.0.0.1:8000').rstrip('/')
