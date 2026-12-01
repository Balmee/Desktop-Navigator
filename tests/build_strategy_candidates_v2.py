import argparse,json
from pathlib import Path
from datetime import datetime
from ollama import Client
from aura.knowledge.strategy_acquisition_v2 import extract

def main():
    p=argparse.ArgumentParser(); p.add_argument('--source',required=True); p.add_argument('--url',required=True); p.add_argument('--model',default='qwen3-vl:8b-instruct'); a=p.parse_args()
    client=Client(host='http://127.0.0.1:11434',timeout=120,trust_env=False,follow_redirects=False)
    report=extract(a.source,a.url,client,a.model)
    out=Path('data/knowledge/strategy/candidates_v2')/datetime.now().strftime('%Y%m%d_%H%M%S_%f'); out.mkdir(parents=True)
    (out/'source.txt').write_bytes(Path(a.source).read_bytes()); (out/'report.json').write_text(json.dumps(report,indent=2,ensure_ascii=False),encoding='utf-8')
    print('Candidates:',len(report['records']),'Errors:',len(report['errors']),'Complete:',report['complete']); print(out/'report.json')
if __name__=='__main__': main()
