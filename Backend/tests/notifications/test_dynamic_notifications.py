import unittest
from decimal import Decimal
from unittest.mock import patch
import json
import notifications.dynamic_notifications as d
from tests.notifications.test_student_notifications import results
from notifications.student_notifications import build_notifications

def rules(threshold=70, high=50):
    return {k:dict(category=v,enabled=True,student_enabled=True,default_priority='normal',study_threshold=threshold,high_priority_threshold=high) for k,v in d.RULES.items()}

def items(scores, config=None):
    return {rule:c for (rule,scope),c in d.results_candidates(results(scores),config or rules()).items()}

class Rules(unittest.TestCase):
    def test_legacy_key(self):
        old=build_notifications(results([64,91])); new=items([64,91]); self.assertEqual(old[0]['source_key'],new['recorded_results']['source_key']); self.assertEqual(old[1]['source_key'],new['study_priorities']['source_key'])
    def test_threshold_from_config(self): self.assertIsNone(items([68],rules(65,50))['study_priorities'])
    def test_threshold_boundary(self): self.assertIsNone(items([70])['study_priorities'])
    def test_high(self): self.assertEqual(items([49.99])['study_priorities']['priority'],'high')
    def test_high_boundary(self): self.assertEqual(items([50])['study_priorities']['priority'],'normal')
    def test_zero(self): self.assertEqual(items([0])['study_priorities']['priority'],'high')
    def test_invalid(self): self.assertIsNone(items([None,True,-1,'NaN',101])['recorded_results'])
    def test_config_priority(self):
        r=rules(); r['recorded_results']['default_priority']='low'; self.assertEqual(items([80],r)['recorded_results']['priority'],'low')
    def test_bilingual_threshold(self):
        c=items([64],rules(75,40))['study_priorities']; self.assertIn('75%',c['message_en']); self.assertIn('75%',c['message_ar'])
    def test_equivalent_numbers(self): self.assertEqual(items([64]),items(['64.00']))
    def test_scope(self): self.assertNotEqual(d.period_scope('2026/2027','1'),d.period_scope('2026/2027','3'))
    def test_rule_config_in_fingerprint(self):
        c=items([64])['study_priorities']; self.assertNotEqual(d.state_for(c,'study_priorities',rules()['study_priorities']), d.state_for(c,'study_priorities',rules(75)['study_priorities']))
    def test_duplicate_period(self):
        r=results([64]); r['periods']*=2
        with self.assertRaises(ValueError): d.results_candidates(r,rules())
    def test_threshold_validation(self):
        with self.assertRaises(ValueError): items([64],rules(40,50))

class Transitions(unittest.TestCase):
    A={'present':True,'fingerprint':'A'}; B={'present':True,'fingerprint':'B'}; EMPTY={'present':False}
    def test_first(self): self.assertEqual(d.transition(None,0,self.A,True),(1,True))
    def test_legacy_baseline(self): self.assertEqual(d.transition(None,0,self.A,True,True),(1,False))
    def test_unchanged(self): self.assertEqual(d.transition(self.A,1,self.A,True),(1,False))
    def test_reversion(self):
        self.assertEqual(d.transition(self.A,1,self.B,True),(2,True)); self.assertEqual(d.transition(self.B,2,self.A,True),(3,True))
    def test_absence_and_return(self):
        self.assertEqual(d.transition(self.A,1,self.EMPTY,True),(2,False)); self.assertEqual(d.transition(self.EMPTY,2,self.A,True),(3,True))
    def test_muted(self): self.assertEqual(d.transition(self.A,1,self.B,False),(2,False))
    def test_reenable(self): self.assertEqual(d.transition(self.B,2,self.B,True),(2,False))
    def test_revision_key(self):
        c=items([64])['recorded_results']; a=d.revision_candidate(c,'recorded_results','scope',1,None); b=d.revision_candidate(c,'recorded_results','scope',3,self.B); self.assertNotEqual(a['source_key'],b['source_key']); self.assertLess(len(b['source_key']),255); self.assertIn('changed',b['title_en'])
    def test_priority_change_not_schedule_change(self):
        c=dict(source_key='A',priority='high',title_en='Available'); n=d.revision_candidate(c,'registered_timetable','current',2,self.A); self.assertEqual(n['title_en'],'Available')

class Rows:
    def __init__(self, rows): self.rows=rows
    def mappings(self): return self
    def all(self): return self.rows
    def scalar_one(self): return self.rows

class FakeConn:
    def __init__(self): self.state={}; self.legacy=set(); self.inserts=[]
    def execute(self, statement, params):
        sql=str(statement)
        if 'SELECT rule_key, scope_key' in sql:
            return Rows([dict(rule_key=k[1],scope_key=k[2],**v) for k,v in self.state.items() if k[0]==params['student_id']])
        if 'SELECT EXISTS' in sql: return Rows((params['student_id'],params['source_type'],params['source_key']) in self.legacy)
        if 'INSERT INTO public.notification_event_state' in sql:
            self.state[params['student_id'],params['rule_key'],params['scope_key']]=dict(snapshot=json.loads(params['snapshot']),revision=params['revision']); return Rows([])
        raise AssertionError(sql)
    def persist(self,conn,student,candidates): self.inserts.extend((student,c) for c in candidates); return len(candidates)

class Engine(unittest.TestCase):
    def setUp(self):
        self.conn=FakeConn(); self.rules=rules(); self.patches=[patch.object(d,'load_rules',return_value=self.rules),patch.object(d,'current_observations',side_effect=lambda c,s,r,config:d.results_candidates(r,config)),patch.object(d,'persist_notifications',side_effect=self.conn.persist)]
        for p in self.patches: p.start(); self.addCleanup(p.stop)
    def run_scores(self,scores,student='A'): return d.generate_dynamic(self.conn,student,results(scores))
    def test_baseline_and_repeat(self): self.assertEqual(self.run_scores([64]),2); self.assertEqual(self.run_scores([64]),0)
    def test_legacy_no_duplicate(self):
        for c in items([64]).values(): self.conn.legacy.add(('A',c['source_type'],c['source_key']))
        self.assertEqual(self.run_scores([64]),0); self.assertEqual(self.run_scores([65]),2)
    def test_engine_revert(self):
        self.assertEqual([self.run_scores([64]),self.run_scores([65]),self.run_scores([64])],[2,2,2]); self.assertEqual(len({c['source_key'] for _,c in self.conn.inserts}),6)
    def test_student_isolation(self): self.assertEqual(self.run_scores([64],'A'),2); self.assertEqual(self.run_scores([64],'B'),2); self.assertEqual(self.run_scores([64],'A'),0)
    def test_muting_and_resume(self):
        self.run_scores([64]); self.rules['study_priorities']['student_enabled']=False; self.assertEqual(self.run_scores([65]),1); self.rules['study_priorities']['student_enabled']=True; self.assertEqual(self.run_scores([65]),0); self.assertEqual(self.run_scores([66]),2)
    def test_disappeared_period(self):
        self.run_scores([64]); self.assertEqual(d.generate_dynamic(self.conn,'A',{'periods':[]}),0); self.assertEqual(self.run_scores([64]),2)
    def test_global_rule_disabled(self): self.rules['study_priorities']['enabled']=False; self.assertEqual(self.run_scores([64]),1)

if __name__=='__main__': unittest.main()
