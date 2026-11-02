import copy
import random
import unittest
from types import SimpleNamespace
from test_standard_runtime import e, reviews
from generation_concept_fixture import approve

api=SimpleNamespace(**vars(e))
g=e.dependency('사건생성절차')
r=e.dependency('인물분야')

def plan_v1(s,rows):
    """저장된 choice v1의 선택지별 추첨 호환성을 계속 검증한다."""
    out=e.plan_quarter(s,rows)
    for slot in out['schedule']:slot['choice_opportunity_version']=1
    return out

class ChoiceOpportunities(unittest.TestCase):
    def state(self):
        return e.begin_quarter(r.activate(e.fresh_state('choice-effects'),{'player_text':'43분야 검증'},api))

    def rows(self, fields, effects=('growth',)):
        return {kind:dict(eligible=kind in effects,reason='공개 상황에서 실행 가능한 직접 성과',
                         field_ids=fields,target='일본' if kind=='diplomatic_attitude' else '확인된 재원·권한·시설',
                         contact_basis='기존 공식 연락') for kind in g.OPPORTUNITY['weights']}

    def ready(self):
        s=self.state();s=plan_v1(s,reviews(s));sid=s['schedule'][0]['id']
        pool=r.pool(s,'regional')
        s=g.draw_opportunity(s,{'slot_id':sid,'reviews':self.rows(pool)},api)
        s=approve(s,sid,e,api)
        s=g.freeze(s,{'slot_id':sid,'situation':{'problem':'기존 거래와 업무를 개선할 방도를 의논하옵니다.',
            'context_basis':'기존 업무','fact_status':'시험 현안','stakes':'인수와 책임',
            'stakeholders':[{'actor':'담당자','interest':'업무 부담','demand':'책임 합의','action':'인수 조건 협의 요청'}]}},api)
        return s,sid,pool

    def test_shared_field_counts_all_choices_and_slot_kinds(self):
        s=self.state();pool=[102,103,137]
        for n in range(30):
            row=g.draw_choice(s,{'kind':'central' if n%2 else 'regional'},n%3+1,self.rows(pool),[],random.Random(n),api)
            self.assertEqual(row['count_before'],n//3)
        self.assertEqual(s['choice_field_allocations'],{str(fid):10 for fid in pool})
        self.assertEqual(s['choice_effect_allocations'],{'growth':30})
        self.assertNotIn('response_growth_allocations',s)

    def test_effect_weights_and_cash_political_possible_for_responses(self):
        base=self.state();seen=set();pool=r.pool(base,'central')
        for n in range(150):
            s=copy.deepcopy(base)
            row=g.draw_choice(s,{'kind':'central'},2,self.rows(pool,tuple(g.OPPORTUNITY['weights'])),[],random.Random(n),api)
            self.assertEqual(row['weights'],g.OPPORTUNITY['weights'])
            self.assertIn(row['effect'],r.FIELDS[row['field_id']]['effect_types']);seen.add(row['effect'])
            self.assertEqual(s['cash'],base['cash']);self.assertEqual(s['draws'],base['draws'])
        self.assertEqual(seen,set(g.OPPORTUNITY['weights']))

    def test_distinct_fields_templates_and_publish_locks(self):
        s,sid,pool=self.ready();before=copy.deepcopy(s)
        payload={'slot_id':sid,'reviews':{'2':self.rows(pool,('cash',)),'3':self.rows(pool,('political_influence',))}}
        out=g.draw_responses(s,payload,api);slot=out['schedule'][0]
        self.assertEqual(s,before)
        self.assertEqual(len(set(slot['field_ids'])),3)
        self.assertEqual(sum(out['choice_field_allocations'].values()),3)
        self.assertEqual([row['effect'] for row in slot['choice_opportunities']],['growth','cash','political_influence'])
        self.assertEqual(out,g.draw_responses(s,payload,api))
        draft=e.dependency('사건입력틀').build(out,sid,api)['payload']
        if slot['drawn_type']=='actual_opposition':draft['opponent'].update(name='담당자')
        # 중앙/지역 성장 대상과 선택지별 효과를 입력틀이 고정한다.
        self.assertEqual(draft['choices'][1]['effect_review']['primary'],'cash')
        self.assertEqual(draft['choices'][2]['effect_review']['primary'],'political_influence')
        valid=g.hydrate(draft,slot,api)
        self.assertEqual(valid['choice_opportunities'],slot['choice_opportunities'])
        for number in (2,3):
            bad=copy.deepcopy(draft);bad['choices'][number-1]['effect_review']['primary']='growth'
            with self.assertRaises(ValueError):g.hydrate(bad,slot,api)
            bad=copy.deepcopy(draft);bad['choices'][number-1]['effect_review']['target']='다른 대상'
            with self.assertRaises(ValueError):g.hydrate(bad,slot,api)
        with self.assertRaises(ValueError):g.draw_responses(out,payload,api)

    def test_new_cash_and_political_alternatives_publish_and_resolve(self):
        from test_standard_runtime import event_payload
        from unittest.mock import patch
        s,sid,pool=self.ready()
        s=g.draw_responses(s,{'slot_id':sid,'reviews':{'2':self.rows(pool,('cash',)),'3':self.rows(pool,('political_influence',))}},api)
        slot=s['schedule'][0]
        # 실제대항의 동일 상대 아래 서로 다른 세 효과를 공개·집행한다.
        slot['drawn_type']='actual_opposition'
        payload=event_payload(s,slot)
        payload['opponent'].update(name='담당자',action=slot['situation']['stakeholders'][0]['action'])
        for key in ('type','field_ids','reporter_id','situation','situation_hash','speech','stakeholder_review'):
            payload.pop(key)
        for choice,row in zip(payload['choices'],slot['choice_opportunities']):
            choice['component_spec']['field_id']=row['field_id']
            choice['proposer_id']=r.FIELDS[row['field_id']]['person_id']
            choice['effect_review']={'primary':row['effect'],'direct_result':'독립적인 직접 성과','reason':'기존 업무 수행','nonduplication':'중복 지급 없음'}
            if row['effect']=='growth':
                choice['growth_targets'][0]['score']=row['target']
            else:
                choice['growth_targets']=[]
                choice['effect_review']['target']=row['target']
            if row['effect']=='cash':
                choice['effect_review'].update(cash_source='정산에 포함되지 않은 확인된 회수금',cash_not_already_counted=True)
                for grade in e.SUCCESS:choice['effects_by_grade'][grade]=[{'kind':'cash','delta':3,'reason':'확인된 회수금'}]
        published=e.publish_event(s,payload)
        stored=published['events'][payload['id']]
        self.assertEqual(stored['choice_opportunities'],slot['choice_opportunities'])
        self.assertEqual(e.dependency('효과선정').faction_multiplier(stored,stored['choices'][2]),2)
        with patch.object(e,'grade',return_value='성공'):
            result=e.resolve_event(published,payload['id'],2)
        self.assertEqual(result['cash'],published['cash']+3)
        self.assertEqual(sum(result['choice_field_allocations'].values()),3)

    def test_failure_rolls_back_both_responses_and_requires_reviews(self):
        s,sid,pool=self.ready();before=copy.deepcopy(s)
        with self.assertRaises(ValueError):g.draw_responses(s,{'slot_id':sid},api)
        # 2번은 가능하지만 3번의 후보는 이미 고른 1번뿐이다.
        primary=s['schedule'][0]['primary_field_id']
        payload={'slot_id':sid,'reviews':{'2':self.rows(pool),'3':self.rows([primary])}}
        with self.assertRaises(ValueError):g.draw_responses(s,payload,api)
        self.assertEqual(s,before)

    def test_deficit_and_inactive_candidates_filtered_before_weighting(self):
        s=self.state();s['cash']='-1'
        pool=r.pool(s,'central')+[142]
        row=g.draw_choice(s,{'kind':'central'},3,self.rows(pool,('growth','facility')),[],random.Random(2),api)
        self.assertEqual(row['weights'],{'growth':50})
        self.assertNotIn(142,row['eligible_fields'])

    def test_old_marked_slot_keeps_growth_allocation(self):
        s,sid,pool=self.ready()
        # 호환 경로는 신규 표식 없는 저장 슬롯에서만 사용한다.
        slot=s['schedule'][0];slot.pop('choice_opportunity_version')
        slot.pop('choice_opportunities')
        out=g.draw_responses(s,{'slot_id':sid},api)
        self.assertEqual(len(out['schedule'][0]['response_growth_targets']),2)
        self.assertEqual(sum(out['choice_field_allocations'].values()),1)
