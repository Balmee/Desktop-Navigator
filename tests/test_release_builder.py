import argparse
import json
import tempfile
import time
from pathlib import Path
from datetime import datetime
from aura.knowledge.version_registry import KnowledgeVersionRegistry, file_hash, VersionRegistryError
from aura.knowledge.release_builder import inventory


def main():
    parser = argparse.ArgumentParser()
    parser.add_argument('--snapshot', type=Path)
    parser.add_argument('--assets', type=Path, default=Path('data/knowledge/assets'))
    args = parser.parse_args()
    snapshot = args.snapshot or sorted(Path('data/knowledge/snapshots').glob('*.json'))[-1]
    source_hash = file_hash(snapshot)
    cache_hashes = (inventory(args.assets), file_hash(args.assets/'manifest.json'))
    results = []
    def check(label, condition):
        assert condition, label
        results.append(label)
        print('PASS:', label)
    with tempfile.TemporaryDirectory() as tmp:
        registry = KnowledgeVersionRegistry(Path(tmp)/'versions')
        start = time.perf_counter()
        a = registry.register_snapshot(snapshot, complete=True, asset_cache=args.assets)
        build_ms = (time.perf_counter()-start)*1000
        aid = a['version_id']
        check('Complete release registered', a['release_type']=='complete')
        check('Complete release verified', registry.verify_version(aid)['passed'])
        check('Registration does not activate', registry.get_active_version() is None)
        registry.activate(aid)
        check('Complete release activation', registry.get_active_version()==aid)
        b = registry.register_snapshot(snapshot, complete=True, asset_cache=args.assets)
        bid = b['version_id']
        registry.activate(bid)
        check('Previous release retained', registry.get_previous_version()==aid)
        registry.rollback()
        check('Complete release rollback', registry.get_active_version()==aid)
        check('Restart persistence', KnowledgeVersionRegistry(registry.root).get_active_version()==aid)
        before = registry.registry_path.read_bytes()
        try:
            registry.register_snapshot(snapshot, complete=True, offline=True)
        except (ValueError, RuntimeError):
            pass
        else:
            raise AssertionError('Missing cache should fail')
        check('Failed candidate isolated', registry.registry_path.read_bytes()==before and not list(registry.staging.iterdir()))
        bdir = registry.releases/bid
        db = bdir/'deadlock.sqlite3'
        original = db.read_bytes()
        db.write_bytes(original+b'corrupt')
        check('Database tampering detected', not registry.verify_version(bid)['passed'])
        try:
            registry.activate(bid)
        except VersionRegistryError:
            pass
        else:
            raise AssertionError('Corrupt release activated')
        check('Invalid activation rejected', registry.registry_path.read_bytes()==before)
        db.write_bytes(original)
        asset = next(p for p in (bdir/'assets').rglob('*') if p.is_file() and p.name!='manifest.json')
        asset.unlink()
        check('Missing asset detected', not registry.verify_version(bid)['passed'])
        check('Active release unaffected', registry.verify_version(aid)['passed'])
        legacy = registry.register_snapshot(snapshot)
        check('Legacy snapshot support', registry.verify_version(legacy['version_id'])['passed'])
        check('Source snapshot unchanged', file_hash(snapshot)==source_hash)
        check('Source asset files unchanged', (inventory(args.assets), file_hash(args.assets/'manifest.json'))==cache_hashes)
        report = {'passed':True,'tests':results,'build_ms':round(build_ms,4),'asset_count':a['asset_count'],'database_counts':a['database_counts'],'patch_verified':False,'release':a['version_id']}
    output = Path('data/validation/release_builder')/datetime.now().strftime('%Y%m%d_%H%M%S_%f')/'report.json'
    output.parent.mkdir(parents=True)
    output.write_text(json.dumps(report,indent=2),encoding='utf-8')
    print(json.dumps(report,indent=2))
    print(f'All {len(results)} release tests passed. Report: {output}')

if __name__=='__main__':
    main()
