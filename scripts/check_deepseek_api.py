"""Minimal real DeepSeek connectivity test; never prints credentials."""
import json
import urllib.request
import urllib.error
from pathlib import Path
from dotenv import dotenv_values

root = Path(__file__).resolve().parents[1]
key = dotenv_values(root / '.env').get('DEEPSEEK_API_KEY')
if not key:
    raise SystemExit('DEEPSEEK_API_KEY is not configured')
request = urllib.request.Request(
    'https://api.deepseek.com/chat/completions',
    data=json.dumps({'model': 'deepseek-flash', 'messages': [{'role': 'user', 'content': 'Reply only OK.'}],
                     'thinking': {'type': 'disabled'}, 'max_tokens': 16}).encode(),
    headers={'Authorization': 'Bearer ' + key, 'Content-Type': 'application/json'},
)
try:
    with urllib.request.urlopen(request, timeout=60) as response:
        data = json.load(response)
    result = {'status': 'PASS', 'model': data.get('model'),
              'answer': data['choices'][0]['message']['content'], 'usage': data.get('usage')}
except urllib.error.HTTPError as error:
    result = {'status': 'FAIL', 'http_status': error.code, 'error': error.read().decode().replace(key, '[REDACTED]')}
except Exception as error:
    result = {'status': 'FAIL', 'error': str(error).replace(key, '[REDACTED]')}
(root / 'logs' / 'deepseek-api.json').write_text(json.dumps(result, ensure_ascii=False, indent=2), encoding='utf-8')
print(json.dumps(result, ensure_ascii=False, indent=2))
if result['status'] != 'PASS':
    raise SystemExit(1)
