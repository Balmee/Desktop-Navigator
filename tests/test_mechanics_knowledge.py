import argparse
import json
from pathlib import Path
from datetime import datetime
from ollama import Client
from aura.knowledge.retrieval import KnowledgeRetriever
from aura.knowledge.grounded_knowledge import EntityGrounder, SemanticItemSearch, compact_evidence, compact_record
from aura.knowledge.query_planner import QueryPlanner
from aura.knowledge.constraint_validator import validate_constraints
from dataclasses import replace
from aura.knowledge.mechanics_ranker import MechanicsRanker
from aura.knowledge.evidence_assembler import assemble_evidence
from aura.knowledge.query_executor import QueryExecutor
from test_query_planner import LIVE_CASES, evaluate_case


def main():
    p=argparse.ArgumentParser(); p.add_argument('--database',default='data/knowledge/deadlock.sqlite3'); p.add_argument('--live',action='store_true'); a=p.parse_args()
    r=KnowledgeRetriever(a.database); g=EntityGrounder(r)
    for name,kind in [('Infernus','hero'),('Afterburn','ability'),('Extended Magazine','item')]:
        assert any(e['name']==name and e['kind']==kind for e in g.match('What does '+name+' do?'))
        print('PASS:',name,kind)
    assert not g.match('zzzzzzzzzz')
    assert compact_record({'description':{'desc':'A <svg><path/></svg> effect'}})['description']['desc']=='A effect'
    item=r.resolve_item('Extended Magazine').evidence[0]; assert compact_evidence(item)['data']['properties']
    print('PASS: markup removal and structured item properties')
    if not a.live: return
    client=Client(host='http://127.0.0.1:11434',trust_env=False,follow_redirects=False,timeout=120)
    semantic=SemanticItemSearch(r,client); planner=QueryPlanner(client=client,grounder=g); ranker=MechanicsRanker(r,semantic); executor=QueryExecutor(r,semantic_search=ranker)
    cases=[]
    for case in LIVE_CASES:
        result=planner.plan(case['question'],case.get('context')); checks={}; raw=[]; compact=[]
        if result.success:
            validation=validate_constraints(case["question"],result.plan,g,case.get("context"))
            result=replace(result,plan=validation.plan)
            checks=evaluate_case(case,result.plan)
            if case['name']=='net_worth_not_budget': checks['hero']= 'infernus' in [x.casefold() for x in (*result.plan.referenced_heroes,result.plan.player_hero or '')]
            if case['name']=='contextual_question': checks['purchase_intent']=bool({'build_recommendation','counter_build','budget_recommendation'} & {x.value for x in result.plan.intents})
            execution=executor.execute(result.plan); raw=[e.to_dict() for e in execution.evidence]; assembled=assemble_evidence(execution.evidence,result.plan); compact=assembled["evidence"]; checks["bounded"]=assembled["evidence_bytes"]<=16384
        passed=result.success and all(checks.values()); print(case['name'],passed,checks)
        cases.append({'name':case['name'],'passed':passed,'checks':checks,'planning':result.to_dict(),'raw_bytes':len(json.dumps(raw).encode()),'compact_bytes':len(json.dumps(compact,ensure_ascii=False,separators=(',',':')).encode()),'compact':compact})
    searches={q:[compact_evidence(e) for e in ranker.search(q,limit=5).evidence] for q in ['reduce enemy healing','increase personal healing','increase magazine capacity','increase movement speed']}
    for q,items in searches.items(): print(q, [e['name'] for e in items])
    out=Path('data/validation/mechanics_knowledge')/datetime.now().strftime('%Y%m%d_%H%M%S');out.mkdir(parents=True,exist_ok=True)
    report={'passed_cases':sum(c['passed'] for c in cases),'total_cases':len(cases),'cases':cases,'semantic_searches':searches,'patch_verified':False}; (out/'report.json').write_text(json.dumps(report,indent=2),encoding='utf-8'); print('Report:',out/'report.json')

if __name__=='__main__': main()
