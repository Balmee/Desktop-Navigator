"""Reusable synchronous coaching boundary; no screen capture or speech side effects."""
import math, time
from dataclasses import replace
from aura.knowledge.query_plan import QueryPlan, QueryIntent
from aura.knowledge.constraint_validator import validate_constraints
from aura.knowledge.evidence_assembler import assemble_evidence
from aura.knowledge.reliable_reasoner import ReliableReasoner
from aura.knowledge.response_renderer import render_response, role_context

class CoachingEngine:
    def __init__(self, planner, grounder, executor, reasoner):
        self.planner=planner; self.grounder=grounder; self.executor=executor; self.reasoner=reasoner

    def ask(self, question, context=None):
        start=time.perf_counter()
        try:
            p=self.planner.plan(question,context)
            if not p.success: raise ValueError(p.error)
            plan=validate_constraints(question,p.plan,self.grounder,context).plan
            if plan.clarification_needed:
                return {'success':True,'text':plan.clarification_question,'mode':'clarification','patch_verified':False}
            assembled=assemble_evidence(self.executor.execute(plan).evidence,plan)
            evidence=assembled['evidence']
            ctx=dict(context or {}); ctx['hero_roles']=role_context(plan,evidence)
            result=self.reasoner.reason(question,plan,evidence,ctx)
            return self._finish(result,plan,evidence,start)
        except Exception as exc: return self._failure(exc,start)

    def tactical(self, *, health_fraction, observed_at, continuity_id, current_continuity_id, observation_available, change_pp=None):
        """Caller supplies trusted monotonic observation timestamps and current continuity."""
        start=time.perf_counter()
        try:
            age=time.monotonic()-observed_at
            if observation_available is not True or continuity_id!=current_continuity_id or not 0<=age<=1: raise ValueError('Unavailable or stale observation')
            if type(health_fraction) not in (int,float) or not math.isfinite(health_fraction) or not 0<=health_fraction<=1: raise ValueError('Invalid health evidence')
            ctx={'health_fraction':health_fraction}
            if change_pp is not None:
                if type(change_pp) not in (int,float) or not math.isfinite(change_pp) or abs(change_pp)>100: raise ValueError('Invalid health change')
                ctx['health_change_pp']=change_pp
            plan=QueryPlan(intents=(QueryIntent.COMBAT_STRATEGY,))
            result=self.reasoner.reason('What immediate tactical advice is appropriate for this observed health state?',plan,[],ctx)
            if time.monotonic()-observed_at>4: raise ValueError('Tactical response expired')
            return self._finish(result,plan,[],start)
        except Exception as exc: return self._failure(exc,start)

    @staticmethod
    def _failure(exc,start):
        return {'success':False,'text':None,'error':str(exc),'total_ms':(time.perf_counter()-start)*1000}

    def _finish(self,result,plan,evidence,start):
        if not result['success']: return {**result,'text':None,'total_ms':(time.perf_counter()-start)*1000}
        text=render_response(result['response'],plan,evidence,result['mode'])
        return {**result,'text':text,'patch_verified':False,'total_ms':(time.perf_counter()-start)*1000}
