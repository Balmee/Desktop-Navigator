import argparse,json,sys
from pathlib import Path
from collections import Counter
from datetime import datetime
sys.path.insert(0,str(Path(__file__).resolve().parents[1]/'src'))
from aura.knowledge.strategy_review import screen,propose,export_approved
p=argparse.ArgumentParser(); p.add_argument('--root',default='data/knowledge/strategy/candidates_v2'); p.add_argument('--distill',action='store_true'); p.add_argument('--limit',type=int,default=20); p.add_argument('--queue'); p.add_argument('--decisions'); a=p.parse_args()
if a.limit<1: p.error('limit must be positive')
if a.decisions:
    if not a.queue: p.error('--queue required for export')
    entries=json.loads(Path(a.queue).read_text(encoding='utf-8'))['entries']; result=export_approved(entries,json.loads(Path(a.decisions).read_text(encoding='utf-8-sig'))); name='reviewed.json'
else:
    if a.queue: entries=json.loads(Path(a.queue).read_text(encoding='utf-8'))['entries']
    else:
        latest={}
        for path in sorted(Path(a.root).glob('**/report.json')):
            r=json.loads(path.read_text(encoding='utf-8')); latest[r['source_url']]=r
        if not latest: p.error('No reports found')
        entries=screen(latest.values())
    if a.distill:
        from ollama import Client
        client=Client(host='http://127.0.0.1:11434',timeout=120,trust_env=False,follow_redirects=False)
        for e in [e for e in entries if e['proposal'] is None][:a.limit]:
            try: propose(e,client); e.pop('proposal_error',None)
            except Exception as exc: e['proposal_error']=str(exc)
            print(e['original']['id'], 'proposed' if e['proposal'] else e.get('proposal_error'))
    result={'entries':entries,'summary':{'records':len(entries),'flags':dict(Counter(f for e in entries for f in e['flags'])),'related_pairs':sum(len(e['related']) for e in entries)//2,'proposals':sum(e['proposal'] is not None for e in entries)}}; name='queue.json'
out=Path('data/knowledge/strategy/review')/datetime.now().strftime('%Y%m%d_%H%M%S_%f')/name; out.parent.mkdir(parents=True); out.write_text(json.dumps(result,indent=2,ensure_ascii=False),encoding='utf-8'); print(result.get('summary',{'approved':len(result.get('records',[]))})); print(out)
