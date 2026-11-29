"""Local backup/restore without API keys or model weights.

Restores only into a new empty directory. Vectors are rebuilt from immutable PDFs.
"""
import argparse
import hashlib
import json
import re
import sqlite3
import time
import zipfile
from contextlib import closing
from pathlib import Path
from uuid import uuid4

ROOT = Path(__file__).resolve().parents[1]


def backup(source, destination):
    source, destination = Path(source).resolve(), Path(destination).resolve()
    if destination.exists():
        raise ValueError('备份目标已存在，拒绝覆盖')
    if not (source / 'catalog.sqlite3').is_file():
        raise ValueError('没有找到知识库目录数据库')
    destination.parent.mkdir(parents=True, exist_ok=True)
    snapshot = destination.parent / f'.catalog-snapshot-{uuid4().hex}.sqlite3'
    temporary = destination.parent / (destination.name + '.' + uuid4().hex + '.partial')
    try:
        with closing(sqlite3.connect(f'{(source / "catalog.sqlite3").as_uri()}?mode=ro', uri=True)) as original:
            with closing(sqlite3.connect(snapshot)) as copied:
                original.backup(copied)
        with closing(sqlite3.connect(snapshot)) as copied:
            rows = copied.execute('SELECT id FROM documents').fetchall()
        manifest = {'format_version': 1, 'created': time.time(), 'files': {}}
        with zipfile.ZipFile(temporary, 'x', zipfile.ZIP_DEFLATED) as archive:
            paths = [('catalog.sqlite3', snapshot)]
            for (doc_id,) in rows:
                if not re.fullmatch('[a-f0-9]{32}', doc_id):
                    raise ValueError('数据库存在无效文档 ID')
                paths.append((f'pdfs/{doc_id}.pdf', source / 'pdfs' / f'{doc_id}.pdf'))
            for name, path in paths:
                if not path.is_file():
                    raise ValueError(f'备份不完整，文件不存在：{name}')
                data = path.read_bytes()
                manifest['files'][name] = hashlib.sha256(data).hexdigest()
                archive.writestr(name, data)
            archive.writestr('manifest.json', json.dumps(manifest, indent=2))
        temporary.rename(destination)
    finally:
        snapshot.unlink(missing_ok=True)
        temporary.unlink(missing_ok=True)
    return destination


def restore(archive_path, destination):
    destination = Path(destination).resolve()
    if destination.exists():
        raise ValueError('恢复目标必须是尚不存在的新目录，拒绝覆盖现有知识库')
    with zipfile.ZipFile(archive_path) as archive:
        names = archive.namelist()
        if len(names) != len(set(names)) or len(names) > 10000:
            raise ValueError('备份存在重复或过多条目')
        if sum(i.file_size for i in archive.infolist()) > 2 * 1024**3:
            raise ValueError('备份解压大小超过 2GB，请使用受控离线恢复流程')
        if not all(n in {'manifest.json', 'catalog.sqlite3'} or re.fullmatch(r'pdfs/[a-f0-9]{32}\.pdf', n) for n in names):
            raise ValueError('备份包含不允许的路径')
        manifest = json.loads(archive.read('manifest.json'))
        if manifest.get('format_version') != 1 or set(manifest['files']) != set(names) - {'manifest.json'}:
            raise ValueError('备份清单不匹配')
        # Verify every file before creating the destination.
        for name, digest in manifest['files'].items():
            if hashlib.sha256(archive.read(name)).hexdigest() != digest:
                raise ValueError('备份校验失败：' + name)
        destination.mkdir(parents=True)
        (destination / 'pdfs').mkdir()
        for name in manifest['files']:
            (destination / name).write_bytes(archive.read(name))
    with closing(sqlite3.connect(destination / 'catalog.sqlite3')) as c:
        if c.execute('PRAGMA integrity_check').fetchone()[0] != 'ok':
            raise ValueError('恢复数据库完整性检查失败')
        c.execute('DELETE FROM tokens')
        c.execute('DELETE FROM chunks')
        c.execute('DELETE FROM chunks_fts')
        c.execute("UPDATE jobs SET status='error',error='恢复备份后已创建新的重建任务' WHERE status IN ('queued','processing')")
        rows = c.execute("SELECT id FROM documents WHERE status IN ('ready','queued','processing')").fetchall()
        for (doc_id,) in rows:
            c.execute("UPDATE documents SET status='queued',chunks=0,error=NULL,updated=? WHERE id=?", (time.time(), doc_id))
            c.execute('INSERT INTO jobs(id,doc_id,status,created,updated) VALUES(?,?,?,?,?)', (uuid4().hex, doc_id, 'queued', time.time(), time.time()))
        c.execute('INSERT INTO audit(actor_id,action,details,created) VALUES(?,?,?,?)',
                  ('backup-restore', 'restore', json.dumps({'rebuild_documents': len(rows)}), time.time()))
        c.commit()
    return destination


if __name__ == '__main__':
    parser = argparse.ArgumentParser()
    sub = parser.add_subparsers(dest='operation', required=True)
    create = sub.add_parser('backup'); create.add_argument('--source', default=str(ROOT / 'data' / 'research')); create.add_argument('--output', required=True)
    recover = sub.add_parser('restore'); recover.add_argument('--archive', required=True); recover.add_argument('--destination', required=True)
    arguments = parser.parse_args()
    if arguments.operation == 'backup':
        print(backup(arguments.source, arguments.output))
    else:
        print(restore(arguments.archive, arguments.destination))
