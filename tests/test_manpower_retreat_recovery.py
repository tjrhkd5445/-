import copy,sys,unittest
from pathlib import Path
sys.path.insert(0,str(Path(__file__).resolve().parents[1]/'outputs'))
from 게임자료 import load
from 전시인력 import battle,remove

class RetreatRecovery(unittest.TestCase):
    def setUp(self):
        self.s=load()
        self.s['rules'].pop('war_tactical_casualties',None)
        self.p=copy.deepcopy(next(p for p in self.s['projects'] if p.get('manpower')))
        self.f=self.p['fronts'][0]
        self.f['completed_stages']=[]
        self.f['manpower'].update(player=10000,enemy=10000,player_reserve=0,enemy_reserve=0,history=[])
        self.f['defender_deployment']['remaining_by_stage']={str(i):n for i,n in enumerate((1000,2000,3000,4000),1)}
        self.f['stages']=self.f['stages'][:4]
        for c in self.p['manpower']['countries'].values():
            c['recoveries']=[];c['permanent']=0

    def test_two_stage_advance_moves_skipped_defenders_without_extra_losses(self):
        battle(self.s,self.p,self.f,'대성공',None,0,2)
        remaining=self.f['defender_deployment']['remaining_by_stage']
        self.assertEqual(remaining,{'1':0,'2':0,'3':5880,'4':4000})
        self.assertEqual(self.f['manpower']['enemy'],9880)
        self.assertEqual(sum(remaining.values()),9880)
        self.assertEqual(self.f['manpower']['history'][-1]['loss_basis'],1000)

    def test_final_stage_retreat_goes_to_reserve(self):
        battle(self.s,self.p,self.f,'대성공',None,0,4)
        self.assertEqual(sum(self.f['defender_deployment']['remaining_by_stage'].values()),0)
        self.assertEqual(self.f['manpower']['enemy_reserve'],9880)

    def test_wounded_and_captured_use_same_recovery_schedule(self):
        results=[]
        for kind in ('wounded','captured'):
            p=copy.deepcopy(self.p);f=p['fronts'][0]
            remove(self.s,p,f,'player',1000,30,kind)
            c=p['manpower']['countries']['player']
            results.append((c['permanent'],[(r['due'],r['count']) for r in c['recoveries']]))
        self.assertEqual(results[0],results[1])
        self.assertEqual(results[0],(300,[(self.s['period']['turn']+2,350),(self.s['period']['turn']+4,350)]))
