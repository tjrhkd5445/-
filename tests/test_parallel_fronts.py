import copy,json,sys,tempfile,unittest
from pathlib import Path
from unittest.mock import patch
sys.path.insert(0,str(Path(__file__).resolve().parents[1]/'outputs'))
from 게임자료 import load,save
from 전쟁계획 import declare,register_plan,settle_battle,finalize_front_wars,front_view
from 작전보정 import calculate
from 턴공통 import current_work_items
from 턴처리 import TurnProcessor
from 전쟁문서 import render

class ParallelFronts(unittest.TestCase):
    def setUp(self):
        self.s=load();self.template=copy.deepcopy(self.s['china_war_planning250']['detailed_campaign']['project_template'])
        # 읽어 온 복사본만 평시 시험 상태로 초기화한다. 실제 원장은 저장하지 않는다.
        self.s['peace_state']={'status':'평시'}
        self.s['projects']=[p for p in self.s['projects'] if p.get('project_type')!='war_campaign']
        self.s['scheduled_events']=[e for e in self.s.get('scheduled_events',[]) if not e.get('war_project_id')]
        # 이 검사는 전술 도입 전 기본 진군 규칙을 검증한다.
        self.s['rules'].pop('war_tactics',None)
        self.s['rules'].pop('war_endurance_clock',None)
        self.s['rules'].pop('war_tactical_casualties',None)
        c=declare(self.s,{'enemy':'중화민국','final_goal':self.template['final_goal']})
        payload={**self.template,'campaign_id':c['id'],'user_instruction':'승인한 두 전선 계획'}
        self.p=register_plan(self.s,payload)
    def test_registration_and_work_items(self):
        self.assertEqual(self.p['attacker_endurance'],6)
        self.assertEqual([len(f['stages']) for f in self.p['fronts']],[12,11])
        self.assertEqual(sum(f['defender_deployment']['initial_total'] for f in self.p['fronts']),1200000)
        work=current_work_items(self.s)
        self.assertEqual([e['field'] for e in work['war_events']],['전쟁1','전쟁2'])
        self.assertNotIn('군',work['required_fields'])
    def test_independent_progress_same_turn_and_shared_losses(self):
        settle_battle(self.s,self.p['id'],'대성공','front1')
        settle_battle(self.s,self.p['id'],'실패','front2')
        self.assertEqual(self.p['fronts'][0]['completed_stages'],[1,2])
        self.assertEqual(self.p['fronts'][1]['completed_stages'],[])
        self.assertEqual(self.p['attacker_endurance'],5)
        self.assertEqual(self.p['fronts'][1]['defender_deployment']['initial_total'],480000)
        with self.assertRaises(ValueError):settle_battle(self.s,self.p['id'],'성공','front1')
    def test_shared_zero_finishes_after_both_battles_once(self):
        self.p['attacker_endurance']=1
        settle_battle(self.s,self.p['id'],'실패','front1')
        self.assertEqual(self.p['status'],'진행 중')
        settle_battle(self.s,self.p['id'],'성공','front2')
        finalize_front_wars(self.s);finalize_front_wars(self.s)
        self.assertEqual(self.p['status'],'패배')
        self.assertEqual(len([e for e in self.s['scheduled_events'] if e.get('war_project_id')==self.p['id']]),1)
    def test_both_fronts_required_for_victory_and_completed_front_omitted(self):
        f1,f2=self.p['fronts'];f1['completed_stages']=list(range(1,13))
        finalize_front_wars(self.s);self.assertEqual(self.p['status'],'진행 중')
        self.assertEqual([e['field'] for e in current_work_items(self.s)['war_events']],['전쟁2'])
        f2['completed_stages']=list(range(1,11))
        settle_battle(self.s,self.p['id'],'성공','front2');finalize_front_wars(self.s)
        self.assertEqual(self.p['status'],'승리')
    def test_first_landing_air_and_document_fronts(self):
        e={'war_project_id':self.p['id'],'front_id':'front2','stage_number':1}
        result=calculate(self.s,e)
        self.assertFalse(result['air_available']['player'])
        out=render(self.s,self.p)
        self.assertIn('공유 전쟁지속력: 6',out);self.assertIn('전쟁1',out);self.assertIn('전쟁2',out)
        with self.assertRaises(ValueError):calculate(self.s,{**e,'front_id':None})
    def test_two_front_turn_pipeline_and_atomic_requirement(self):
        s=self.s;turn=s['period']['turn'];s['last_completed_turn']=turn-1
        events=[]
        for f in self.p['fronts']:
            choices=[{'proposer_name':'정유진','title':'진격','speech':'폐하, 보급을 확인하며 전진하겠습니다.','bonus_basis':{'national_fields':['육군','공군']},'reward_kind':'immediate_free','effect_plan':{'stage':'immediate','war_project_id':self.p['id'],'cash_cost':0}} for _ in range(3)]
            events.append({'id':f['id']+'-battle','field':f['label'],'front_id':f['id'],'war_project_id':self.p['id'],'stage_number':1,'event_kind':'war','interaction_type':'actual_opposition','title':f['label'],'reporter':'정유진','speech':'폐하, 전선 상황을 보고합니다.','choices':choices,'actual_opponent':{'name':'중국군','action':'거점 방어','failure_effect':'진격 저지','bonus_basis':{'national_fields':['육군','공군'],'national_country':'중화민국'}}})
        s['ledger'][f'turn{turn}']={'turn':turn,'judgments':[],'events':[],'automatic':[]}
        for event in events:
            for choice in event['choices']:
                choice['jurisdiction_review']={'office':'군부대신','domain':'군사작전','basis':'군부대신이 승인 전선의 군사작전을 지휘·조정한다.'}
        s['runtime']={'seed':'two-front-test','work_items':{'required_fields':['전쟁1','전쟁2'],'event_types':{},'scheduled':[],'history_candidates':[]},'revision':1}
        with tempfile.TemporaryDirectory() as tmp:
            root=Path(tmp);(root/'현재 사용 폴더').mkdir();save(s,root/'현재 사용 폴더'/'판정기준.json');t=TurnProcessor(root)
            t.prepare({'turn':turn,'events':events,'cash_reward_considered':True})
            actions=[{'event_id':e['id'],'choice':1,'named_bonuses':[],'bonus_review':[]} for e in events]
            with self.assertRaisesRegex(ValueError,'같은 묶음'):t.prepare({'turn':turn,'actions':actions[:1]})
            t.prepare({'turn':turn,'actions':actions})
            with patch('턴공통.Draws.roll',lambda self,key,sides:1 if ':opponent:' in key else 10):preview=t.compute()
            self.assertEqual(len(preview['judgments']),2)
            with patch.object(t,'_documents',return_value=[]):t.commit()
            p=next(p for p in t.load()['projects'] if p['id']==self.p['id'])
            self.assertEqual([len(f['completed_stages']) for f in p['fronts']],[2,2])
            self.assertEqual(p['attacker_endurance'],6)

if __name__=='__main__':unittest.main()
