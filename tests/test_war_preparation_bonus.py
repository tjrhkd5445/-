import copy,sys,unittest
from pathlib import Path
sys.path.insert(0,str(Path(__file__).resolve().parents[1]/'outputs'))
from 게임자료 import load
from 판정지원 import named_bonuses
from 전쟁준비보정 import eligible,consume
from 전쟁계획 import finish_war

class WarPreparation(unittest.TestCase):
    def setUp(self):
        self.s=load();self.p=copy.deepcopy(self.s['china_war_planning250']['detailed_campaign']['project_template'])
        self.p['id']='preparation-test';self.s['projects'].append(self.p)
        self.entry=next(b for b in self.s['explicit_bonuses'] if b['keyword']=='중국전쟁')
        self.entry['verified_bottlenecks']={};self.entry['used']=[];self.entry['active']=True
        self.review=[{'keyword':'중국전쟁','apply':True,'reason':'명시한 지정 단계 준비성과'}]
    def event(self,front,number,context):
        f=next(f for f in self.p['fronts'] if f['id']==front);f['completed_stages']=list(range(1,number))
        return {'event_kind':'war','war_project_id':self.p['id'],'front_id':front,'stage_number':number,'choices':[{'effect_plan':{'preparation_context':context}}]}
    def test_zhengzhou_and_wuhan_are_independent_single_uses(self):
        for front,n in [('front1',8),('front2',7)]:
            e=self.event(front,n,{'supply_interdiction':True});key='supply_'+front+'_stage'+str(n)
            self.assertIsNone(eligible(self.s,e,{'choice':1}))
            self.entry['verified_bottlenecks'][key]={'verified':True,'evidence':'시험용 확인 자료'}
            self.assertEqual(named_bonuses(self.s,self.review,e,{'choice':1})[0]['중국전쟁'],1)
            consume(self.s,key)
            self.assertIsNone(eligible(self.s,e,{'choice':1}))
        self.assertEqual(len(self.entry['used']),2)
    def test_air_needs_range_and_actual_support(self):
        e=self.event('front2',2,{'beachhead_air_support':True})
        f=self.p['fronts'][1];base=f['airfields'][2];base['operational']=True;base['distance_km_by_stage']['2']=200
        self.assertEqual(eligible(self.s,e,{'choice':1}),'air_front2_stage2')
        base['operational']=False;self.assertIsNone(eligible(self.s,e,{'choice':1}))
        self.assertIsNone(eligible(self.s,self.event('front2',1,{'beachhead_air_support':True}),{'choice':1}))
    def test_nonwar_missing_context_and_other_campaign_excluded(self):
        self.assertEqual(named_bonuses(self.s,self.review),({},['중국전쟁']))
        e=self.event('front1',8,{})
        self.assertIsNone(eligible(self.s,e,{'choice':1}))
        self.p['preparation_scope']='other'
        self.assertIsNone(eligible(self.s,e,{'choice':1}))
    def test_automatic_bonus_does_not_require_named_review(self):
        e=self.event('front1',8,{'supply_interdiction':True})
        self.entry['automatic']=True
        self.entry['verified_bottlenecks']['supply_front1_stage8']={'verified':True,'evidence':'시험 확인'}
        self.assertEqual(named_bonuses(self.s,[],e,{'choice':1})[0],{'중국전쟁':1})
        consume(self.s,'supply_front1_stage8')
        self.assertEqual(named_bonuses(self.s,[],e,{'choice':1})[0],{})
    def test_plan_success_unlocks_both_and_failure_does_not(self):
        from 전쟁준비보정 import award_from_event
        e={'id':'test-plan','event_kind':'special'}
        c={'effect_plan':{'campaign_preparation_award':{'scope':'china-war-planning250','conditions':['supply_front1_stage8','supply_front2_stage7'],'evidence':'시험 계획 성공'}}}
        self.entry['verified_bottlenecks']={}
        award_from_event(self.s,e,c,'실패')
        self.assertEqual(self.entry['verified_bottlenecks'],{})
        award_from_event(self.s,e,c,'성공')
        self.assertEqual(set(self.entry['verified_bottlenecks']),{'supply_front1_stage8','supply_front2_stage7'})
    def test_expiry_and_shared_cap(self):
        e=self.event('front1',8,{'supply_interdiction':True})
        self.entry['verified_bottlenecks']['supply_front1_stage8']={'verified':True,'evidence':'시험용 확인 자료'}
        reviews=self.review+[{'keyword':'행정·권리구제 역량','apply':True,'reason':'시험용'}]
        self.assertEqual(sum(named_bonuses(self.s,reviews,e,{'choice':1})[0].values()),5)
        finish_war(self.s,self.p,'attacker','시험용 종료')
        self.assertFalse(self.entry['active'])
        self.assertIsNone(eligible(self.s,e,{'choice':1}))

if __name__=='__main__':unittest.main()
