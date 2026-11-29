"""Download the existing project's embedding model from its official HF repo.

The pinned commit is recorded locally. No user documents are transmitted.
"""
import json
import shutil
import urllib.request
from pathlib import Path

root = Path(__file__).resolve().parents[1]
target = root / 'data' / 'models' / 'all-MiniLM-L12-v2'
target.mkdir(parents=True, exist_ok=True)
repo = 'sentence-transformers/all-MiniLM-L12-v2'
with urllib.request.urlopen('https://huggingface.co/api/models/' + repo, timeout=60) as response:
    metadata = json.load(response)
commit = metadata['sha']
names = {entry['rfilename'] for entry in metadata['siblings']}
required = ['config.json', 'model.safetensors', 'modules.json', 'sentence_bert_config.json',
            'tokenizer.json', 'tokenizer_config.json', 'special_tokens_map.json', 'vocab.txt',
            '1_Pooling/config.json', 'config_sentence_transformers.json']
for name in required:
    if name not in names:
        if name == 'model.safetensors':
            raise RuntimeError('Official safetensors weights not found')
        continue
    destination = target / name
    destination.parent.mkdir(parents=True, exist_ok=True)
    url = f'https://huggingface.co/{repo}/resolve/{commit}/{name}'
    with urllib.request.urlopen(url, timeout=120) as response, destination.with_suffix(destination.suffix + '.part').open('wb') as stream:
        shutil.copyfileobj(response, stream)
    destination.with_suffix(destination.suffix + '.part').replace(destination)
    print(f'Downloaded {name}: {destination.stat().st_size} bytes', flush=True)
(target / 'download-complete.json').write_text(json.dumps({'repo': repo, 'commit': commit}, indent=2), encoding='utf-8')
print('PASS: official embedding model downloaded to E drive', flush=True)
