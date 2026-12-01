"""Build and validate self-contained releases without modifying source data."""
from __future__ import annotations
import json
import shutil
import sqlite3
from dataclasses import asdict
from pathlib import Path
from aura.knowledge.database import KnowledgeDatabase
from aura.knowledge.visual_assets import VisualAssetManager


def inventory(root):
    from aura.knowledge.version_registry import file_hash
    result = {}
    for path in sorted(root.rglob('*')):
        if path.is_symlink() or getattr(path, 'is_junction', lambda: False)():
            raise ValueError(f'Unsafe release entry: {path}')
        if path.is_file() and path != root / 'manifest.json':
            result[path.relative_to(root).as_posix()] = file_hash(path)
    return result


def build_components(directory, catalogue, asset_cache=None, offline=True, workers=4, refresh=False):
    assets = directory / 'assets'
    if asset_cache is not None:
        source = Path(asset_cache).resolve(strict=True)
        if not source.is_dir() or source in directory.resolve().parents:
            raise ValueError('Invalid asset cache directory')
        # Reject links before copying; never write to the source cache.
        inventory(source)
        shutil.copytree(source, assets)
    with KnowledgeDatabase(directory / 'deadlock.sqlite3') as db:
        counts = db.import_catalogue(catalogue)
        if not db.verify_integrity()['passed']:
            raise ValueError('Database integrity failure')
        manager = VisualAssetManager(db, root=assets, workers=workers)
        sync = manager.synchronise(offline=offline, refresh=refresh)
        if not sync['passed'] or not manager.verify_library()['passed']:
            raise ValueError(f"Asset synchronisation failed: {len(sync['failures'])} failures")
        db.connection.commit()
        checkpoint = db.connection.execute('PRAGMA wal_checkpoint(TRUNCATE)').fetchone()
        if checkpoint[0] != 0:
            raise ValueError('WAL checkpoint failed')
        if db.connection.execute('PRAGMA journal_mode=DELETE').fetchone()[0] != 'delete':
            raise ValueError('Could not seal database')
    # Retain only files referenced by the complete manifest.
    manifest = json.loads((assets / 'manifest.json').read_text(encoding='utf-8'))
    keep = {'manifest.json'} | {r['local_path'] for r in manifest['assets'].values()}
    for path in assets.rglob('*'):
        if path.is_file() and path.relative_to(assets).as_posix() not in keep:
            path.unlink()
    return {'database_counts': counts, 'asset_count': len(manifest['assets']),
            'source_content_hash': catalogue.metadata['content_hash'], 'files': inventory(directory)}


def validate_components(directory, catalogue, manifest):
    if inventory(directory) != manifest['files']:
        raise ValueError('Release file inventory mismatch')
    if manifest['source_content_hash'] != catalogue.metadata['content_hash']:
        raise ValueError('Source content hash mismatch')
    path = directory / 'deadlock.sqlite3'
    if not path.is_file() or any(Path(str(path)+s).exists() for s in ('-wal','-shm','-journal')):
        raise ValueError('Missing or unsealed database')
    from contextlib import closing
    with closing(sqlite3.connect(path.resolve().as_uri()+'?mode=ro&immutable=1', uri=True)) as conn:
        conn.row_factory = sqlite3.Row
        if [r[0] for r in conn.execute('PRAGMA integrity_check')] != ['ok'] or conn.execute('PRAGMA foreign_key_check').fetchall():
            raise ValueError('SQLite integrity failure')
        # Reuse read-only methods without invoking writable constructors.
        db = KnowledgeDatabase.__new__(KnowledgeDatabase)
        db.connection = conn
        db.path = path
        if db.get_metadata()['catalogue_metadata'] != catalogue.metadata or db.get_summary() != manifest['database_counts']:
            raise ValueError('Database metadata or counts mismatch')
        for table, key in [('heroes','id'),('items','id'),('ranks','tier')]:
            actual = [json.loads(r[0]) for r in conn.execute(f'SELECT raw_json FROM {table} ORDER BY {key}')]
            if actual != sorted(getattr(catalogue,table), key=lambda r:r[key]):
                raise ValueError(f'Database records mismatch: {table}')
        manager = VisualAssetManager.__new__(VisualAssetManager)
        manager.database = db
        manager.root = (directory / 'assets').resolve()
        manager.manifest_path = manager.root / 'manifest.json'
        assets = manager._load_manifest()
        records = assets['assets']
        expected = {r.asset_id:asdict(r) for r in manager.discover_assets()}
        if (assets.get('complete') is not True or assets.get('patch_verified') is not False
            or assets.get('knowledge_content_hash') != catalogue.metadata['content_hash']
            or not records or set(records) != set(expected) or len(records) != manifest['asset_count']):
            raise ValueError('Asset manifest mismatch')
        for key, record in records.items():
            if any(record.get(k) != v for k,v in expected[key].items()) or not manager.verify_record(record):
                raise ValueError(f'Invalid asset: {key}')
