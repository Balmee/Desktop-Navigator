import argparse,json,time,unittest
from pathlib import Path
from datetime import datetime
from types import SimpleNamespace
from aura.knowledge.mechanics_ranker import matches
from aura.knowledge.recommendation_validator import validate_recommendations
from aura.knowledge.query_plan import QueryIntent
from aura.knowledge.reliable_reasoner import ReliableReasoner as StrategicReasoner

class Tests(unittest.TestCase):
    def setUp(self):
        self.plan=SimpleNamespace(intents=(QueryIntent.BUILD_RECOMMENDATION,),owned_items=(),budget=800,clarification_needed=False,to_dict=lambda:{})
        self.evidence=[{'evidence_id':'item:20','entity_type':'item','name':'Test Upgrade','data':{'id':20,'cost':800}}]
        self.response={'recommendations':[{'evidence_id':'item:20','reason':'Test reason','supporting_evidence_ids':['item:20']}],'advice':[],'uncertainties':[]}
    def test_valid(self): self.assertEqual(validate_recommendations(self.response,self.evidence,self.plan)['recommendations'][0]['cost'],800)
    def test_budget(self):
        self.plan.budget=799
        with self.assertRaises(ValueError): validate_recommendations(self.response,self.evidence,self.plan)
    def test_owned(self):
        self.plan.owned_items=('Test Upgrade',)
        with self.assertRaises(ValueError): validate_recommendations(self.response,self.evidence,self.plan)
    def test_reference(self):
        self.response['recommendations'][0]['supporting_evidence_ids'].append('fake')
        with self.assertRaises(ValueError): validate_recommendations(self.response,self.evidence,self.plan)
    def test_unknown_item(self):
        self.response['recommendations'][0]['evidence_id']='fake'
        with self.assertRaises(ValueError): validate_recommendations(self.response,self.evidence,self.plan)
    def test_unknown_budget(self):
        self.plan.budget=None
        self.assertEqual(validate_recommendations(self.response,self.evidence,self.plan)['recommendations'][0]['affordability'],'unknown')
    def test_speed(self):
        for value,expected in [('0.75m',True),('2m',True),('-2m',False),('2junk',False),('0m',False)]:
            self.assertEqual(bool(matches({'properties':{'BonusMoveSpeed':{'value':value}}},'movement_speed')),expected)
    def test_fake_model(self):
        client=SimpleNamespace(chat=lambda **kw:{'message':{'content':json.dumps({"recommendations":[{"evidence_id":"E1","reason":"Test reason","supporting_evidence_ids":[]}],"advice":[],"uncertainties":[]})}})
        self.assertTrue(StrategicReasoner(client).reason('What should I buy?',self.plan,self.evidence)['success'])
    def test_truncated(self):
        client=SimpleNamespace(chat=lambda **kw:{'done_reason':'length'})
        self.assertFalse(StrategicReasoner(client).reason('What should I buy?',self.plan,self.evidence)['success'])

def live(database):
    from ollama import Client
    from aura.knowledge.retrieval import KnowledgeRetriever
    from aura.knowledge.grounded_knowledge import EntityGrounder,SemanticItemSearch
    from aura.knowledge.query_planner import QueryPlanner
    from aura.knowledge.constraint_validator import validate_constraints
    from aura.knowledge.mechanics_ranker import MechanicsRanker
    from aura.knowledge.query_executor import QueryExecutor
    from aura.knowledge.evidence_assembler import assemble_evidence
    from test_query_planner import LIVE_CASES,evaluate_case
    r=KnowledgeRetriever(database); g=EntityGrounder(r); client=Client(host='http://127.0.0.1:11434',trust_env=False,follow_redirects=False,timeout=120)
    ranker=MechanicsRanker(r,SemanticItemSearch(r,client)); planner=QueryPlanner(client=client,grounder=g); executor=QueryExecutor(r,semantic_search=ranker); reasoner=StrategicReasoner(client)
    cases=[]
    for case in LIVE_CASES:
        start=time.perf_counter(); entry={'name':case['name'],'question':case['question']}
        try:
            p=planner.plan(case['question'],case.get('context')); entry['planning']=p.to_dict()
            if not p.success: raise ValueError(p.error)
            plan=validate_constraints(case['question'],p.plan,g,case.get('context')).plan
            entry['validated_plan']=plan.to_dict(); entry['checks']=evaluate_case(case,plan)
            assembled=assemble_evidence(executor.execute(plan).evidence,plan); entry['assembled']=assembled
            entry['reasoning']=reasoner.reason(case['question'],plan,assembled['evidence'],case.get('context'))
            entry['passed']=all(entry['checks'].values()) and entry['reasoning']['success']
        except Exception as exc: entry.update(passed=False,error=str(exc))
        entry['total_ms']=(time.perf_counter()-start)*1000; cases.append(entry); print(entry['name'],entry['passed'],round(entry['total_ms']),entry.get('reasoning',{}).get('response') or entry.get('error') or entry.get('reasoning',{}).get('error'))
    speed=[e.to_dict() for e in ranker.search('increase movement speed',limit=5).evidence]
    out=Path('data/validation/reliable_reasoning')/datetime.now().strftime('%Y%m%d_%H%M%S_%f');out.mkdir(parents=True)
    (out/'report.json').write_text(json.dumps({'passed_cases':sum(c['passed'] for c in cases),'total_cases':len(cases),'cases':cases,'movement_speed':speed,'patch_verified':False},indent=2),encoding='utf-8'); print('Report:',out/'report.json')

if __name__=='__main__':
    p=argparse.ArgumentParser();p.add_argument('--live',action='store_true');p.add_argument('--database',default='data/knowledge/deadlock.sqlite3');a=p.parse_args()
    result=unittest.TextTestRunner(verbosity=2).run(unittest.defaultTestLoader.loadTestsFromTestCase(Tests))
    if not result.wasSuccessful(): raise SystemExit(1)
    if a.live: live(a.database)
