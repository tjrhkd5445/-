import copy,sys,tempfile,unittest
from pathlib import Path
sys.path.insert(0,str(Path(__file__).resolve().parents[1]/'outputs'))
from game_fixture import baseline_state
from 게임자료 import load
from 작전보정 import calculate,validate_project
from 전쟁계획 import declare,register_plan
from 전쟁문서 import export
from war_fixture import stage

class OperationModifier(unittest.TestCase):
    def setUp(self):
        self.s=baseline_state();self.step=stage();self.p={'id':'작전','name':'일본 전쟁','enemy':'일본','project_type':'war_campaign','status':'진행 중','completed_stages':[],'stages':[self.step],'attacker_side':'player','airfields':[],'fixed_enemy_bonus_review':[],'attacker_endurance':6}
        self.s['projects'].append(self.p);self.e={'event_kind':'war','war_project_id':'작전','stage_number':1}
    def test_unlimited_equipment_and_total_no_duplicate(self):
        self.s['national']['육군']=1000
        self.step['forces']['player']['personnel']=24000
        self.step['terrain'].update(kind='city',description='도시',attacker_modifier=-1)
        out=calculate(self.s,self.e)
        self.assertEqual(out['personnel'],3)
        self.assertEqual(out['equipment'],7)
        self.assertEqual(out['total'],9)
    def test_multiple_branches_average_and_ship_counts_ignored(self):
        self.step['military_fields']=['육군','해군']
        expected=((4-4)+(3-4))/2
        out=calculate(self.s,self.e);self.assertEqual(out['equipment'],expected)
        self.step['forces']['player']['ships']={'전함':1000}
        self.step['forces']['enemy']['ships']={'전함':1}
        self.assertEqual(calculate(self.s,self.e),out)
    def enable_air(self):
        self.step['military_fields']=['육군','공군']
        self.step['air_operations']={side:{'mission':'fighter','base_ids':[side]} for side in ('player','enemy')}
        for side in ('player','enemy'):
            self.step['forces'][side]['aircraft']={'전투기':12}
            self.p['airfields'].append({'id':side,'name':side,'side':side,'available_from_stage':1,'supported_types':['fighter'],'radius_km':{'fighter':200},'distance_km_by_stage':{'1':200}})
    def test_airfield_range_capture_and_aircraft_counts(self):
        self.enable_air();validate_project(self.p)
        out=calculate(self.s,self.e);self.assertEqual(out['air_available'],{'player':True,'enemy':True})
        self.step['forces']['player']['aircraft']['전투기']=999
        self.assertEqual(calculate(self.s,self.e),out)
        self.p['airfields'][0]['distance_km_by_stage']['1']=201
        self.assertFalse(calculate(self.s,self.e)['air_available']['player'])
        self.p['airfields'][0]['distance_km_by_stage']['1']=200
        self.p['airfields'][0]['available_from_stage']=2
        self.assertFalse(calculate(self.s,self.e)['air_available']['player'])
        self.p['airfields'][1]['operational']=False
        self.assertEqual(calculate(self.s,self.e)['military_fields'],['육군'])
    def test_next_stage_conditions_apply_only_next_battle(self):
        from 전쟁계획 import settle_battle
        self.p['stages']=[stage(i) for i in range(1,4)]
        self.p['stages'][0]['terrain'].update(kind='city',description='도시',attacker_modifier=-1)
        self.p['stages'][1]['terrain'].update(kind='fort',description='요새',attacker_modifier=-3)
        before=calculate(self.s,self.e)
        self.assertEqual(before['terrain'],-1)
        settle_battle(self.s,'작전','대성공')
        self.assertEqual(self.p['completed_stages'],[1,2])
        self.e['stage_number']=3
        self.assertEqual(calculate(self.s,self.e)['terrain'],0)

    def test_defender_and_stale_stage(self):
        self.p['attacker_side']='enemy';self.step['terrain']['attacker_modifier']=-2
        out=calculate(self.s,self.e);self.assertEqual(out['applied_to'],'enemy');self.assertEqual(out['total'],-2)
        self.e['stage_number']=2
        with self.assertRaises(ValueError):calculate(self.s,self.e)
    def test_war_document_is_derived_and_other_md_untouched(self):
        s=baseline_state()
        declaration={'enemy':'일본','final_goal':'시험 목표','enemy_force_estimate':{'divisions':20,'personnel':200000,'ships':{'전함':2},'aircraft':{'전투기':24}}}
        with tempfile.TemporaryDirectory() as tmp:
            folder=Path(tmp)/'현재 사용 폴더';folder.mkdir()
            forbidden=folder/'설정집.md';forbidden.write_text('유지')
            self.assertEqual(export(s,tmp),[])
            self.assertEqual(list(folder.glob('*전쟁.md')),[])
            declare(s,declaration)
            path=folder/f"{s['period']['year']}년 일본전쟁.md"
            comparison=folder/(path.stem+'_전력비교.md')
            self.assertEqual(export(s,tmp),[path.name,comparison.name])
            self.assertIn('단계표',path.read_text())
            p=register_plan(s,{'campaign_id':s['peace_state']['campaign']['id'],'user_instruction':'협의 확정','final_goal':'시험 목표','critical_objectives':['시험 목표'],'route':['목표도시'],'stages':[stage()]})
            export(s,tmp);self.assertIn('작전 단계',comparison.read_text());self.assertIn('우리 투입 전력',comparison.read_text())
            self.assertEqual(forbidden.read_text(),'유지')
            self.assertEqual(export(s,tmp),[])
    def test_war_project_not_sent_to_timed_completion(self):
        from 턴공통 import automatic_settlements,Draws,period_label
        self.s['period'].update(year=1931,quarter=3,turn=247)
        self.p['due']=period_label(self.s['period'])
        _,records=automatic_settlements(self.s,Draws('전쟁 완료 제외 시험'))
        self.assertFalse(any(r.get('project')==self.p['name'] for r in records))
        self.assertEqual(self.p['status'],'진행 중')
