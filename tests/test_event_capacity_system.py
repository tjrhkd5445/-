import copy,sys,unittest
from pathlib import Path
from unittest.mock import patch
sys.path.insert(0,str(Path(__file__).resolve().parents[1]/'outputs'))
from game_fixture import baseline_state
from 사건역량 import CAPACITIES,TYPE_MAP,score,refresh,freeze,freeze_action,row_for,record,display,validate,war_types
from 턴공통 import evaluate_case,Draws
from 게임자료 import digest


def state():
    s=baseline_state()
    s['rules']['event_capacity_system']={'enabled':True,'type_map':{k:v+' 역량' for k,v in TYPE_MAP.items()}}
    s['capacity_registry']=[{'keyword':n+' 역량','components':[],'negative_components':[]} for n in CAPACITIES]
    for b in s['capacity_registry']:refresh(b)
    s['capacity_component_history']=[]
    return s


def event(s,competition=False):
    people=[p for p in s['portraits'] if p.get('faction') in ('친미파','친소파','보수당')][:3]
    cs=[]
    for p,field in zip(people,['민심','교육','기술']):
        cs.append({'proposer_name':p['name'],'title':field+' 개선','speech':'폐하, 확인하겠습니다.',
            'bonus_basis':{'national_fields':['외교','민심'],'political_faction':p['faction']},
            'reward_kind':'immediate_free','effect_plan':{'stage':'immediate','targets':[{'target':field}]},
            'record_capacity':'공공감사·청렴 역량'})
    e={'id':'capacity-test','field':'경','title':'자료 검증','reporter':people[0]['name'],'speech':'폐하, 자료를 검증하겠습니다.',
       'occurrence_basis':'검증되지 않은 청구 접수','resolution_scope':'이번 계약의 청구 검증','activity_types':['중/지출·계약 검증'],
       'interaction_type':'policy_competition' if competition else 'actual_opposition','choices':cs}
    if not competition:e['actual_opponent']={'name':'업체','bonus_basis':{'national_fields':['외교','민심']},'action':'지급 요구','failure_effect':'검증 후퇴'}
    return e


class FixedDraws:
    def roll(self,key,sides):
        if ':player' in key:return 1
        if ':opponent:' in key:return 10
        return sides


class EventCapacitySystem(unittest.TestCase):
    def test_conversion_and_negative(self):
        for n,w in [(0,0),(1,1),(3,1),(4,2),(6,2),(7,3),(10,3),(11,4),(15,4),(16,5),(30,5)]:self.assertEqual(score(n),w)
        s=state();b=s['capacity_registry'][2];b['components']=['p']*7;b['negative_components']=['n']*3;refresh(b)
        self.assertEqual(b['bonus'],2)
        b['components']=[];b['negative_components']=['n']*16;refresh(b)
        e=event(s);freeze(s,e)
        self.assertEqual(row_for(e,{'choice':1})['modifiers']['공공감사·청렴 역량'],-5)

    def test_deduplicate_and_both_caps(self):
        s=state();e=event(s);e['activity_types']+=['중/이해충돌','정/법률·권리구제']
        for n in (1,2):s['capacity_registry'][n]['bonus']=-5
        freeze(s,e);row=row_for(e,{'choice':1})
        self.assertEqual(len(row['capacities']),2);self.assertEqual(sum(row['modifiers'].values()),-5)
        e=event(s);e['activity_types']+=['정/법률·권리구제']
        for n in (1,2):s['capacity_registry'][n]['bonus']=5
        freeze(s,e);self.assertEqual(sum(row_for(e,{'choice':1})['modifiers'].values()),5)

    def test_snapshot_survives_live_changes_and_tamper_rejected(self):
        s=state();e=event(s);freeze(s,e);expected=copy.deepcopy(row_for(e,{'choice':1}));html=display(e,1)
        s['national']['외교']=1;s['capacity_registry'][2]['bonus']=-5;s['factions'][0]['score']=0
        self.assertEqual(row_for(e,{'choice':1}),expected);self.assertEqual(display(e,1),html)
        e['choices'][0]['effect_plan']['cash_cost']=7
        with self.assertRaises(ValueError):validate(e)

    def test_extreme_only_and_idempotent_record(self):
        s=state();e=event(s);freeze(s,e);old=copy.deepcopy(e)
        self.assertIsNone(record(s,e,1,'대성공'))
        r=record(s,e,1,'초실패');self.assertEqual(r['polarity'],-1)
        self.assertEqual(r['after'],-1);self.assertIsNone(record(s,e,1,'초실패'))
        self.assertEqual(len(s['capacity_component_history']),1);self.assertEqual(e,old)
        e2=event(s);e2['id']='next';freeze(s,e2)
        self.assertEqual(row_for(e2,{'choice':1})['modifiers']['공공감사·청렴 역량'],-1)

    def test_policy_failure_executes_opponent_loss_without_own_loss(self):
        s=state();s['national'].update(민심=100,교육=100,기술=100,외교=100)
        # Ensure margin <= -8 despite faction differences.
        e=event(s,True)
        for c in e['choices']:c['bonus_basis'].pop('political_faction')
        freeze(s,e);before=copy.deepcopy(s['national'])
        s,j=evaluate_case(s,e,{'choice':1},FixedDraws())
        self.assertEqual(j['grade'],'초실패');self.assertEqual(j['adopted_choice'],2)
        self.assertEqual(j['applied_grade'],'초실패');self.assertFalse(j['player_loss_applied'])
        self.assertEqual(s['national']['민심'],before['민심'])
        self.assertEqual(s['national']['교육'],before['교육']-6)
        self.assertEqual(j['capacity_component_record']['executed_choice'],2)
        self.assertEqual(len(s['capacity_registry'][2]['negative_components']),1)

    def test_basic_and_opponent_frozen_at_execution(self):
        s=state();e=event(s);freeze(s,e);basic=copy.deepcopy(row_for(e,{'choice':1})['basic']);opp=e['capacity_contract']['opponent']['total']
        s['national']['외교']=0;s['national']['민심']=0
        s,j=evaluate_case(s,e,{'choice':1},FixedDraws())
        self.assertEqual(j['player_basic_bonuses'],basic);self.assertEqual(j['opponent_bonus_sum'],opp)

    def test_free_action_requires_prefreeze_and_keeps_negative(self):
        s=state();s['capacity_registry'][2]['bonus']=-3;e=event(s);freeze(s,e)
        a={'choice':1,'user_instruction':'교육기관에서 검증교육','assessment':'기존 인력으로 교육 가능',
           'named_bonuses':['교육·인력양성 역량'],'bonus_review':[{'keyword':'교육·인력양성 역량','apply':True,'reason':'검증 교육'}]}
        with self.assertRaises(ValueError):row_for(e,a)
        freeze_action(s,e,a);row=row_for(e,a)
        self.assertIn('교육·인력양성 역량',row['capacities']);self.assertEqual(row['modifiers']['공공감사·청렴 역량'],-3)
        a['capacity_override']['modifiers']['공공감사·청렴 역량']=0
        with self.assertRaises(ValueError):row_for(e,a)

    def test_selected_opponent_has_its_own_record_target(self):
        s=state();s['national'].update(민심=100,교육=100,기술=100,외교=100)
        e=event(s,True)
        for c in e['choices']:c['bonus_basis'].pop('political_faction')
        e['choices'][1]['activity_types']=['정/교육']
        e['choices'][1]['record_capacity']='교육·인력양성 역량'
        freeze(s,e);s,j=evaluate_case(s,e,{'choice':1},FixedDraws())
        self.assertEqual(j['capacity_component_record']['capacity'],'교육·인력양성 역량')
        self.assertEqual(len(s['capacity_registry'][2]['negative_components']),0)

    def test_effect_dice_frozen_after_rule_change(self):
        s=state();s['national'].update(민심=100,교육=100,기술=100,외교=100)
        e=event(s,True)
        for c in e['choices']:c['bonus_basis'].pop('political_faction')
        freeze(s,e);s['rules']['improvement13']['burden_reward_table']['loss']['초실패']=20
        s,j=evaluate_case(s,e,{'choice':1},FixedDraws())
        self.assertEqual(s['national']['교육'],94)

    def test_war_extreme_grades_never_record_components(self):
        s=state();e=event(s);freeze(s,e);e['event_kind']='war'
        before=digest(s)
        for grade in ('초성공','초실패'):
            self.assertIsNone(record(s,e,1,grade))
        self.assertEqual(digest(s),before)

    def test_war_own_support_only(self):
        stage={'military_fields':['육군','해군','공군'],'forces':{'player':{'personnel':100,'ships':{'구축함':2},'equipment_readiness':{'ships':1}}}}
        with patch('작전보정.stage_context',return_value=({},stage)),patch('작전보정.air_available',return_value=True):
            self.assertEqual(war_types({}, {'choices':[{}]}),['전/육군','전/해군','전/공군'])
        with patch('작전보정.stage_context',return_value=({},stage)),patch('작전보정.air_available',return_value=False):
            self.assertEqual(war_types({}, {'choices':[{}]}),['전/육군','전/해군'])

if __name__=='__main__':unittest.main()
