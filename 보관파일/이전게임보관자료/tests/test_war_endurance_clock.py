import copy,sys,unittest
from pathlib import Path
sys.path.insert(0,str(Path(__file__).resolve().parents[1]/'outputs'))
from 게임자료 import load
from 전쟁계획 import declare,register_plan
from 전쟁지속력 import end_quarter

class EnduranceClock(unittest.TestCase):
    def setUp(self):
        self.s=load()
        self.rule={'effective_from_turn':264,'initial_endurance':100,'quarterly_decay':5}
        self.s['rules']['war_endurance_clock']=self.rule
        self.s['peace_state']={'status':'평시'}
        self.s['scheduled_events']=[]
        self.s['projects']=[]

    def register(self):
        c=declare(self.s,{'enemy':'시험국','final_goal':'시험목표'})
        return register_plan(self.s,{'campaign_id':c['id'],'user_instruction':'시험 승인','final_goal':'시험목표','critical_objectives':['시험목표'],'route':['시험목표'],'stages':[{'number':1,'objective':'시험목표','critical_objectives':['시험목표'],'military_fields':['육군'],'terrain':{'description':'평야','kind':'평야','attacker_modifier':0},'forces':{k:{'personnel':100,'divisions':1,'ships':{},'aircraft':{}} for k in ('player','enemy')}}],'enemy_national_scores':{'육군':100}})

    def project(self,**extra):
        p={'id':'test-war','project_type':'war_campaign','status':'진행 중','enemy':'시험국','attacker_endurance':100,'stages':[{}],'completed_stages':[],'endurance_clock':copy.deepcopy(self.rule)}
        p.update(extra);self.s['projects']=[p];return p

    def test_declared_war_gets_snapshot_and_initial_value(self):
        # 등록 검증에는 구형 장비 방식의 최소 단계표를 사용한다.
        self.s['rules'].pop('war_equipment_ratio',None)
        p=self.register()
        self.assertEqual(p['attacker_endurance'],100)
        self.s['rules']['war_endurance_clock']['quarterly_decay']=9
        self.assertEqual(p['endurance_clock']['quarterly_decay'],5)

    def test_new_parallel_war_initializes_shared_clock(self):
        template=copy.deepcopy(self.s['china_war_planning250']['detailed_campaign']['project_template'])
        c=declare(self.s,{'enemy':'시험국','final_goal':template['final_goal']})
        p=register_plan(self.s,{**template,'campaign_id':c['id'],'user_instruction':'신규 다전선 전쟁 시험'})
        self.assertEqual(p['attacker_endurance'],100)
        self.assertEqual(p['endurance_clock']['quarterly_decay'],5)

    def test_current_china_untouched(self):
        s=load();p=next(p for p in s['projects'] if p.get('fronts'))
        old=copy.deepcopy(p)
        end_quarter(s)
        self.assertEqual(p,old)

    def test_one_shared_charge_per_quarter_and_existing_loss(self):
        p=self.project(attacker_endurance=98,fronts=[{'stages':[{}],'completed_stages':[]} for _ in range(4)])
        end_quarter(self.s);end_quarter(self.s)
        self.assertEqual(p['attacker_endurance'],93)
        self.s['period']['turn']+=1;end_quarter(self.s)
        self.assertEqual(p['attacker_endurance'],88)

    def test_final_objective_exempts_clock(self):
        p=self.project(attacker_endurance=4,completed_stages=[1])
        end_quarter(self.s)
        self.assertEqual(p['status'],'승리');self.assertEqual(p['attacker_endurance'],4)

    def test_zero_from_battle_still_loses(self):
        p=self.project(attacker_endurance=0,completed_stages=[1])
        end_quarter(self.s)
        self.assertEqual(p['status'],'패배')

    def test_clock_exhaustion_and_no_repeat_peace_event(self):
        p=self.project(attacker_endurance=4)
        end_quarter(self.s);end_quarter(self.s)
        self.assertEqual(p['attacker_endurance'],0);self.assertEqual(p['status'],'패배')
        self.assertEqual(len(self.s['scheduled_events']),1)
