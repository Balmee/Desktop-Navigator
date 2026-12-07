import sys,json,time,argparse,statistics,math
from pathlib import Path
from datetime import datetime
sys.path.insert(0,str(Path(__file__).resolve().parents[1]/'src'))
from aura.knowledge.strategy_retrieval import StrategyRetriever
CASES=[('I am losing my lane. What should I do?',('laning',),['Laning Phase','Freezing lanes for safety']),('How should I farm efficiently?',('economy',),['Clearing Trooper Waves vs. Neutral Camps','Farming']),('Should I solo Mid Boss?',('objectives',),['Midboss','Mid-Boss']),('When should I leave my lane?',('rotation',),['Waves']),('How do I counter a strong opponent?',('counterplay',),['Counterbuying']),('How do I close out a game?',('endgame',),['Patron','Lategame']),('What are unsecured souls?',('economy',),['Haunted Souls']),('How should I approach my build?',('builds',),['Tempo and build efficiency']),('How do I avoid enemy fire?',('combat',),['Cover usage','Crouch']),('How should I position in teamfights?',('teamfight',),['Positioning in teamfights'])]
def main():
    p=argparse.ArgumentParser(); p.add_argument('--lexical-only',action='store_true'); p.add_argument("--extended",action="store_true"); p.add_argument("--no-warmup",action="store_true"); a=p.parse_args(); client=None; identity=None
    if not a.lexical_only:
        from ollama import Client
        client=Client(host='http://127.0.0.1:11434',timeout=120,trust_env=False,follow_redirects=False)
        try:
            for m in client.list().models:
                if m.model in ('nomic-embed-text','nomic-embed-text:latest'): identity=m.digest; break
        except Exception: pass
    r=StrategyRetriever('data/knowledge/strategy/reviewed/corpus.json',client,cache_path='data/knowledge/strategy/embeddings.json',model_identity=identity); start=time.perf_counter(); error=None
    if client:
        try:r.prepare()
        except Exception as e:error=str(e)
    preparation_ms=(time.perf_counter()-start)*1000; cases=[]; warmup_ms=None; warmup_error=None
    if client and error is None and not a.no_warmup:
        t=time.perf_counter()
        try:r.warmup()
        except Exception as e:warmup_error=str(e)
        warmup_ms=(time.perf_counter()-t)*1000
    extra=[('I keep getting bullied by my lane opponent',('laning',),['Laning Phase','Freezing lanes for safety']),('How can I collect more souls between waves?',('economy',),['Clearing Trooper Waves vs. Neutral Camps','Box Running']),('Can I take the central boss without teammates?',('objectives',),['Midboss','Mid-Boss']),('How do I bake a chocolate cake?',(),[]),('What is the capital of France?',(),[])]
    for q,c,expected in CASES+(extra if a.extended else []):
        results=[r.search(q,categories=c,semantic=False)]
        if client and error is None: results.append(r.search(q,categories=c))
        for result in results:
            ranks=[i+1 for i,x in enumerate(result['records']) if x['subject'] in expected]; result.update(expected_subjects=expected,category_hints=c,hit_at_5=bool(ranks),reciprocal_rank=1/min(ranks) if ranks else 0,negative_case=not expected,abstained=not result["records"])
            print(result['mode'],q,'PASS' if ranks else 'MISS',round(result['processing_ms'],2),'ms'); cases.append(result)
    summary={}
    for mode in ('lexical','hybrid'):
        rows=[x for x in cases if x['mode']==mode and not x['negative_case']]
        if rows: summary[mode]=dict(count=len(rows),hits=sum(x['hit_at_5'] for x in rows),mrr=sum(x['reciprocal_rank'] for x in rows)/len(rows),mean_ms=sum(x['processing_ms'] for x in rows)/len(rows),median_ms=statistics.median(x['processing_ms'] for x in rows),p95_ms=sorted(x['processing_ms'] for x in rows)[math.ceil(.95*len(rows))-1])
    path=Path('data/validation/strategy_retrieval')/datetime.now().strftime('%Y%m%d-%H%M%S-%f'); path.mkdir(parents=True); (path/'report.json').write_text(json.dumps(dict(cache_status=r.cache_status,model_identity=identity,warmup_ms=warmup_ms,warmup_error=warmup_error,inference_metrics=r.inference_metrics,preparation_ms=preparation_ms,embedding_error=error,summary=summary,cases=cases),indent=2),encoding='utf-8'); print(summary,path)
if __name__=='__main__': main()
