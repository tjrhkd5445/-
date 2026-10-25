import copy
import importlib.util
import json
from pathlib import Path
import tempfile
import unittest
from unittest.mock import patch
import random
from decimal import Decimal as D

ROOT=Path(__file__).resolve().parents[1]
spec=importlib.util.spec_from_file_location('standard_engine',ROOT/'새게임5/표준운영.py')
e=importlib.util.module_from_spec(spec);spec.loader.exec_module(e)
spec2=importlib.util.spec_from_file_location('standard_renderer',ROOT/'새게임5/표준출력.py')
r=importlib.util.module_from_spec(spec2);spec2.loader.exec_module(r)


def reviews(s):
    return [{'history_id':h['id'],'eligible':False,'reason':'검증용 가상 상황에서 선행조건 불성립'} for h in e.history_candidates(s)]


def basis(s,fields,event_fields):
    return {'country':'조선','fields':fields,'attitude_countries':[],
            'modifier_reviews':[]}


def event_payload(s,slot,project=False,cost=0):
    ids=[p['id'] for p in s['people'].values() if p['role']=='국내 인물' and p['active_at_start']][:3]
    node=slot['node_id'] or next(iter(s['countries']['조선']['nodes']))
    event={'id':f'test-{s["quarter_index"]}-{slot["id"]}','slot_id':slot['id'],'field_ids':slot['field_ids'],
           'type':'actual_opposition','reporter_id':ids[0],'title':'검증용 집행 사건','speech':'공개된 방해에 대응할 방안을 보고합니다.',
           'difficulty':'매우쉬움','result_speech':{g:'확인된 집행 결과를 보고합니다.' for g in e.GRADES},
           'opponent':{'name':'검증용 지역 조직','action':'공개된 집행을 방해한다','failure_effect':'공개된 등급별 손실','basis':basis(s,['교육','보건'],slot['field_ids'])},'choices':[]}
    event['type_reason']='지역 조직의 실제 집행 방해를 해소하는 것이 핵심이다.'
    event['stakeholder_review']=[{'actor':event['opponent']['name'],'interest':'기존 집행권 유지','demand':'집행안 재검토','action':event['opponent']['action']}]
    for i,(person_id,field,pair) in enumerate(zip(ids,['교육','민심','재정'],[['행정','민심'],['재정','상업'],['교육','기술']]),1):
        c={'number':i,'proposer_id':person_id,'title':f'검증용 대안{i}','speech':'현지 인력과 협의하여 집행하겠습니다.','expected_effect':f'{field} 기반 개선',
           'policy_id':event['id']+'-'+str(i),'mode':'project' if project and i==1 else 'immediate',
           'cash_cost':cost if i==1 else 0,'reward_kind':'유료즉시' if cost and i==1 else '무료즉시','extra_burden':'1','burden_reason':'추가 희생 없음',
           'basis':basis(s,pair,slot['field_ids']),
           'growth_targets':[{'country':'조선','node_id':node,'scope':'node','score':field,'reason':'공개한 사업이 실제 인력을 양성하고 조직 기반을 개선한다'}],
           'execution_by_grade':{g:'choice' for g in e.GRADES},'effects_by_grade':{g:[] for g in e.GRADES},
           'component_spec':{'field_id':slot['field_ids'][0],'success_name':'검증한 집행 경험','failure_name':'확인한 집행 실패','condition':'같은 방식의 집행 조건이 성립할 때'}}
        if c['mode']=='project':
            c['project_spec']={'project_type':'objective','cash':{'min':0,'base':cost,'max':cost+2},'duration':{'min':1,'base':2,'max':4},'completion_dc':0,
                               'completion_condition':'검증용 인력 양성과 시설 인수를 확인','completion_field_ids':slot['field_ids'],
                               'completion_effects_by_grade':{g:[] for g in e.GRADES},
                               'result_speech':{g:'완료 검증 결과를 보고합니다.' for g in e.GRADES}}
        event['choices'].append(c)
    situation={'problem':'검증용 지역 조직의 집행 방해','context_basis':'테스트에서 생성한 관청 업무','fact_status':'검증용 가상 상황','stakes':'집행 지연','stakeholders':copy.deepcopy(event['stakeholder_review'])}
    event.update(e.dependency('사건유형검수').prepare_situation(situation))
    for choice in event['choices']:
        choice['response']={'action':'협의 후 집행','burden':'담당자의 협의 시간','observable_result':'업무 인수 기록'}
    return event


def legacy_plan(s):
    """기공개 3분야 사건의 판정 회귀 픽스처. 신규 생성은 test_generation_stages에서 검증."""
    module=e.dependency('사건생성절차')
    rng=random.Random(e.digest([s['seed'],'fields',s['quarter_index']]))
    pool=[i for i in e.LINKS.FIELDS if i!=31 or s['aviation_introduced']]
    module.initial_slot=lambda *args:{'field_ids':rng.sample(pool,3)}
    original=e.dependency
    with patch.object(e,'dependency',side_effect=lambda name:module if name=='사건생성절차' else original(name)):
        return e.plan_quarter(s,reviews(s))


def open_planned(s):
    return legacy_plan(e.begin_quarter(s))


def finish_events(s):
    for slot in s['schedule']:
        payload=event_payload(s,slot);s=e.publish_event(s,payload)
        s=e.resolve_event(s,payload['id'],1)
    return s


class StandardRuntimeTests(unittest.TestCase):
    def test_initial_seed_preserves_real_values_without_starting_game(self):
        s=e.fresh_state('initial')
        self.assertFalse(s['started']);self.assertEqual(s['cash'],20)
        self.assertEqual(e.totals(s['countries']['조선'])['재정'],280)
        self.assertEqual(s['attitudes'],{'일본':55,'청나라':65})
        self.assertNotIn('미국',s['countries']);self.assertNotIn('독일',s['countries'])

    def test_history_review_required_overflow_and_distinct_rotation(self):
        s=e.begin_quarter(e.fresh_state('history'))
        before=copy.deepcopy(s)
        with self.assertRaises(ValueError):e.plan_quarter(s,[])
        self.assertEqual(s,before)
        s=e.plan_quarter(s,reviews(s))
        self.assertEqual(len(s['schedule']),4)
        nodes=[x['node_id'] for x in s['schedule'] if x['kind']=='regional']
        self.assertEqual(len(set(nodes)),3)
        self.assertTrue(all(len(x['field_ids'])==1 and 31 not in x['field_ids'] for x in s['schedule']))
        with self.assertRaises(ValueError):e.plan_quarter(s,reviews(s))

    def test_end_to_end_four_quarters_annual_growth_tax_and_foreign(self):
        s=e.fresh_state('full-year')
        before_foreign=e.totals(s['countries']['일본'])['산업']
        central=copy.deepcopy({k:v['central'] for k,v in s['countries'].items()})
        for q in range(4):
            s=open_planned(s)
            for slot in s['schedule']:
                payload=event_payload(s,slot)
                # No growth rewards: isolate baseline/year timing while exercising judgments.
                for c in payload['choices']:c['growth_targets']=[]
                s=e.publish_event(s,payload);s=e.resolve_event(s,payload['id'],1)
            s=e.close_quarter(s)
            self.assertEqual(e.totals(s['countries']['조선'])['산업'],210)
        self.assertEqual(s['cash'],D(25))
        s=e.begin_quarter(s)
        self.assertEqual(e.totals(s['countries']['조선'])['산업'],D('212.10'))
        expected=before_foreign*(1+e.GROWTH.foreign_base_rate('일본','산업'))
        self.assertAlmostEqual(e.totals(s['countries']['일본'])['산업'],expected,places=20)
        for country,values in central.items():
            for field,before in values.items():
                rate=e.central_active_rate(s,country,field,3)
                self.assertAlmostEqual(e.num(s['countries'][country]['central'][field]),e.num(before)*(1+rate),places=20)
        self.assertEqual(s['settled'].count('finance:1836'),1)
        self.assertEqual(s['settled'].count('growth:1836'),1)
        with self.assertRaises(ValueError):e.begin_quarter(s)
        rendered=r.render_report(s);self.assertIn('정기정산',rendered);self.assertIn('1836',str(s['settled']))
        self.assertIn('212.10',r.render_scoreboard(s))

    def test_bad_target_missing_effects_tampering_and_duplicates_fail_atomically(self):
        s=open_planned(e.fresh_state('validation'));payload=event_payload(s,s['schedule'][0])
        bad=copy.deepcopy(payload);bad['choices'][0]['growth_targets'][0]['node_id']='없는거점'
        with self.assertRaises(ValueError):e.publish_event(s,bad)
        bad=copy.deepcopy(payload);bad['choices'][0]['effects_by_grade'].pop('초실패')
        with self.assertRaises(ValueError):e.publish_event(s,bad)
        s=e.publish_event(s,payload)
        tampered=copy.deepcopy(s);tampered['events'][payload['id']]['choices'][0]['cash_cost']=99
        with self.assertRaises(ValueError):e.resolve_event(tampered,payload['id'],1)
        s=e.resolve_event(s,payload['id'],1)
        with self.assertRaises(ValueError):e.resolve_event(s,payload['id'],1)
        with self.assertRaises(ValueError):e.close_quarter(s)

    def test_insufficient_cash_does_not_draw_or_mutate(self):
        s=open_planned(e.fresh_state('cash'));payload=event_payload(s,s['schedule'][0],cost=21)
        s=e.publish_event(s,payload);before=copy.deepcopy(s)
        with self.assertRaises(ValueError):e.resolve_event(s,payload['id'],1)
        self.assertEqual(s,before)

    def test_extra_budget_does_not_promote_reward_kind(self):
        s=open_planned(e.fresh_state('extra'));payload=event_payload(s,s['schedule'][0])
        s=e.publish_event(s,payload);s=e.resolve_event(s,payload['id'],1,extra_budget=2)
        result=s['results'][-1]
        self.assertEqual(s['cash'],18)
        self.assertEqual(result['extra_budget'],2)
        if s['effects']:
            effect=s['effects'][0]
            self.assertEqual(D(effect['annual_pp']),D(e.GROWTH.RULE['fields']['교육'][result['grade']])*D('.75'))
        self.assertEqual(s['events'][payload['id']]['choices'][0]['reward_kind'],'무료즉시')

    def test_long_project_starts_without_growth_and_completes_once(self):
        s=open_planned(e.fresh_state('project'));payload=event_payload(s,s['schedule'][0],project=True,cost=2)
        s=e.publish_event(s,payload);s=e.resolve_event(s,payload['id'],1)
        self.assertEqual(s['effects'],[]);self.assertEqual(s['opportunities'],[])
        project=next(iter(s['projects'].values()))
        self.assertGreaterEqual(project['duration'],1)
        # Complete the remaining first-quarter events.
        for slot in s['schedule'][1:]:
            p=event_payload(s,slot)
            for c in p['choices']:c['growth_targets']=[]
            s=e.publish_event(s,p);s=e.resolve_event(s,p['id'],1)
        s=e.close_quarter(s)
        while s['quarter_index']<project['due']:
            s=open_planned(s);s=finish_events(s);s=e.close_quarter(s)
        s=open_planned(s);s=finish_events(s)
        with self.assertRaises(ValueError):e.close_quarter(s)
        s=e.complete_project(s,project['id'],condition_met=True,reason='검증용 인수 확인')
        self.assertEqual(s['projects'][project['id']]['status'],'completed')
        with self.assertRaises(ValueError):e.complete_project(s,project['id'],condition_met=True,reason='재시도')
        records=[r for r in s['opportunities'] if r['opportunity_id'].startswith(project['id'])]
        self.assertEqual(len(records),1)
        self.assertEqual(records[0]['stage'],'completion')
        with tempfile.TemporaryDirectory() as folder:
            e.save_state(Path(folder)/'state.json',s)
        completion=next(n['record'] for n in s['completion_reports'] if n['record']['id']==project['id'])
        self.assertEqual(completion['grade'],s['projects'][project['id']]['completion_grade'])
        s=e.close_quarter(s);s=e.begin_quarter(s)
        self.assertIn('완료판정',r.render_report(s))

    def test_report_is_pure_fixed_template_with_portraits_and_scores(self):
        s=open_planned(e.fresh_state('render'));p=event_payload(s,s['schedule'][0]);s=e.publish_event(s,p)
        before=copy.deepcopy(s);one=r.render_report(s);two=r.render_report(s)
        self.assertEqual(s,before);self.assertEqual(one,two)
        self.assertIn('보정 기준',one);self.assertIn('예상효과',one)
        self.assertIn('00-prime-minister.png',one)
        self.assertNotIn('$speech',one)

    def test_atomic_persistence_revision_and_no_reset(self):
        s=e.fresh_state('persistence')
        with tempfile.TemporaryDirectory() as folder:
            p=Path(folder)/'state.json';e.save_state(p,s)
            loaded=e.read_state(p);next_state=e.begin_quarter(loaded)
            e.save_state(p,next_state,expected_revision=0)
            with self.assertRaises(ValueError):e.save_state(p,s,expected_revision=0)
            self.assertEqual(e.read_state(p)['revision'],1)
            with self.assertRaises(ValueError):e.save_state(p,s)
            self.assertFalse(any(x.name.startswith('tmp') for x in Path(folder).iterdir()))

    def test_war_cannot_silently_pass_peacetime_pipeline(self):
        s=e.fresh_state('war');s['active_wars']=['test-war']
        with self.assertRaises(ValueError):e.begin_quarter(s)

    def test_partial_year_bonus_and_direct_change_exposure(self):
        s=e.fresh_state('exposure')
        node=next(iter(s['countries']['조선']['nodes']))
        # Only the last two quarters receive +2 percentage points.
        s['effects']=[{'country':'조선','node_id':node,'field':'산업','source_id':'partial','annual_pp':'2','start':2,'end':4}]
        for q in range(4):
            s=open_planned(s)
            for slot in s['schedule']:
                payload=event_payload(s,slot)
                for c in payload['choices']:c['growth_targets']=[]
                if q==1 and slot==s['schedule'][0]:
                    for grade in e.GRADES:
                        payload['choices'][0]['effects_by_grade'][grade]=[{'kind':'score','country':'조선','scope':'node','node_id':node,'score':'산업','delta':100,'reason':'검증용 실제 생산기반 편입','physical_change':True}]
                s=e.publish_event(s,payload);s=e.resolve_event(s,payload['id'],1)
            s=e.close_quarter(s)
        # Base growth:2.1; new 100 points for half year:.5; bonus on140 for half year:1.4.
        self.assertEqual(e.totals(s['countries']['조선'])['산업'],310)
        s=e.begin_quarter(s)
        self.assertEqual(e.totals(s['countries']['조선'])['산업'],D('314.0'))

    def test_policy_competition_single_adoption_and_faction_conservation(self):
        s=open_planned(e.fresh_state('policy'));p=event_payload(s,s['schedule'][0]);p['type']='policy_competition';p.pop('opponent')
        for c in p['choices']:
            c['execution_by_grade'].update({grade:'winner' for grade in e.GRADES[:3]})
        s=e.publish_event(s,p);total_before=sum(s['factions'].values());s=e.resolve_event(s,p['id'],1)
        result=s['results'][-1]
        self.assertEqual(len(result['opponents']),2)
        self.assertEqual(sum(s['factions'].values()),total_before)
        self.assertEqual(len(s['opportunities']),1)
        self.assertEqual(len(s['selected_opportunities']),1)
        self.assertIn(result['adopted'],[1,2,3])
        # Rendering cannot reroll or alter faction transfers.
        before=copy.deepcopy(s);r.render_report(s);self.assertEqual(before,s)

    def test_central_growth_effect_registered_without_immediate_points(self):
        s=open_planned(e.fresh_state('central'));p=event_payload(s,s['schedule'][0]);c=p['choices'][0]
        c['growth_targets']=[{'country':'조선','scope':'central','score':'외교','reason':'대외 교섭 인력 확충'}]
        initial=copy.deepcopy(s['countries']['조선']['central'])
        s=e.publish_event(s,p);s=e.resolve_event(s,p['id'],1)
        self.assertEqual(s['countries']['조선']['central'],initial)
        self.assertEqual(s['effects'][0]['scope'],'central')
        self.assertEqual(s['effects'][0]['field'],'외교')
        self.assertFalse(any(x.get('score')=='외교' for x in s['results'][-1]['deferred']))

    def test_rendered_views_match_committed_revision_and_detect_manual_edit(self):
        s=e.fresh_state('views')
        with tempfile.TemporaryDirectory() as folder:
            r.write_views(s,folder);self.assertTrue(r.verify_views(s,folder))
            Path(folder,'점수표.md').write_text('manual edit')
            with self.assertRaises(ValueError):r.verify_views(s,folder)
            r.write_views(s,folder);self.assertTrue(r.verify_views(s,folder))
            s=e.begin_quarter(s)
            with self.assertRaises(ValueError):r.verify_views(s,folder)

    def test_related_modifiers_are_automatic_and_cannot_be_excluded(self):
        s=open_planned(e.fresh_state('modifiers'));p=event_payload(s,s['schedule'][0])
        field=p['field_ids'][0];b=p['choices'][0]['basis']
        baseline=e.basis(s,b,p['field_ids'],person_id=p['choices'][0]['proposer_id'])
        for i in range(7):
            s['modifiers'].append({'id':'extra-'+str(i),'field_id':field,'name':'검증보정','modifier':1})
        e.refresh_views(s)
        yes=e.basis(s,b,p['field_ids'],person_id=p['choices'][0]['proposer_id'])
        self.assertEqual(yes['total']-baseline['total'],7)
        self.assertTrue(set('extra-'+str(i) for i in range(7))<=set(yes['applied_modifier_ids']))
        p['choices'][0]['basis']['modifier_reviews']=[{'id':'extra-0','applies':False,'reason':'임의로 적용 조건을 만들어 제외'}]
        with self.assertRaises(ValueError):e.publish_event(s,p)

    def test_full_year_round_trips_through_one_persisted_ledger(self):
        with tempfile.TemporaryDirectory() as folder:
            path=Path(folder)/'state.json';state=e.fresh_state('round-trip');e.save_state(path,state)
            def commit(next_state):
                current=e.read_state(path)
                e.save_state(path,next_state,expected_revision=current['revision'])
                return e.read_state(path)
            for _ in range(4):
                state=commit(e.begin_quarter(state));state=commit(legacy_plan(state))
                for slot in state['schedule']:
                    payload=event_payload(state,slot)
                    for choice in payload['choices']:choice['growth_targets']=[]
                    state=commit(e.publish_event(state,payload));state=commit(e.resolve_event(state,payload['id'],1))
                state=commit(e.close_quarter(state))
            state=commit(e.begin_quarter(state))
            self.assertEqual(e.totals(state['countries']['조선'])['산업'],D('212.10'))
            self.assertEqual(D(state['cash']),D(25))
            r.write_views(state,folder);self.assertTrue(r.verify_views(state,folder))

    def test_actual_opponent_uses_foreign_national_scores_and_disclosed_attitude(self):
        state=open_planned(e.fresh_state('foreign-opponent'));payload=event_payload(state,state['schedule'][0])
        payload['opponent'].update({'country':'일본','name':'일본 연락 담당자'})
        payload['opponent']['basis']=basis(state,['교육','기술'],payload['field_ids'])
        payload['opponent']['basis']['country']='일본'
        for c,action in zip(payload['choices'],['강경','협상','회피']):c['foreign_action']=action
        payload['situation']['stakeholders'][0]['actor']=payload['opponent']['name']
        payload.update(e.dependency('사건유형검수').prepare_situation(payload['situation']))
        payload['stakeholder_review']=copy.deepcopy(payload['situation']['stakeholders'])
        bad=copy.deepcopy(payload);bad['opponent']['name']='사후 교체한 상대'
        with self.assertRaises(ValueError):e.publish_event(state,bad)
        state=e.publish_event(state,payload)
        self.assertIn('성패와 무관 -1',state['events'][payload['id']]['choices'][0]['disclosure']['attitude'])
        self.assertIn('일본 교육',state['events'][payload['id']]['opponent_bonus']['parts'])
        self.assertIn('성패와 무관 -1',r.render_report(state))
        state=e.resolve_event(state,payload['id'],1)
        self.assertEqual(state['attitudes']['일본'],54)

    def test_modifier_views_and_growth_lifecycle(self):
        s=e.fresh_state()
        m=copy.deepcopy(s['modifiers'][0]);m.update(id='view-test',name='신규 경험 보정',source='test-result')
        s['modifiers'].append(m)
        node_id=next(iter(s['countries']['조선']['nodes']))
        s['effects']=[{'country':'조선','node_id':node_id,'field':'산업','source_id':'검증정책','annual_pp':'2','start':1,'end':41}]
        with tempfile.TemporaryDirectory() as folder:
            r.write_views(s,folder)
            self.assertIn('신규 경험 보정',(Path(folder)/'보정치.md').read_text())
            self.assertTrue(r.verify_views(s,folder))
            (Path(folder)/'보정치.md').write_text('오래된 출력')
            with self.assertRaises(ValueError):r.verify_views(s,folder)
        self.assertEqual(e.active_rate(s,'조선',node_id,'산업',0),D('.01'))
        s['quarter_index']=1
        self.assertEqual(e.active_rate(s,'조선',node_id,'산업',1),D('.03'))
        self.assertIn('3.00%',r.render_scoreboard(s))
        s['quarter_index']=41
        self.assertEqual(e.active_rate(s,'조선',node_id,'산업',41),D('.01'))
        self.assertIn('1.00%',r.render_scoreboard(s))
