import sys
sys.path.insert(0,str(__import__('pathlib').Path(__file__).resolve().parents[2]/'tests'))
import isolated_game_fixtures as isolated
import copy
import importlib.util
from pathlib import Path
import sys
import unittest

ROOT=Path(__file__).resolve().parents[1]
sys.path.insert(0,str(ROOT.parent/'tests'))
import test_standard_runtime as fixture


def review(primary,**extra):
    return dict(primary=primary,direct_result='실제 업무 수행의 변화',reason='공개한 행동의 직접 성과',nonduplication='기존 수입·자동 효과와 중복 없음',**extra)


class EffectSelectionTests(unittest.TestCase):
    def setUp(self):
        spec=importlib.util.spec_from_file_location('effect_engine',ROOT/'표준운영.py')
        self.m=importlib.util.module_from_spec(spec);spec.loader.exec_module(self.m);fixture.install_v1(self.m)
        self.s=self.m.begin_quarter(self.m.fresh_state('effect-selection'));self.s['cash']=50
        slot={'id':'effect-test-slot','node_id':next(iter(self.s['countries']['조선']['nodes'])),'field_ids':[20,1,3]}
        self.s['schedule']=[slot];self.slot=slot
        self.event=fixture.event_payload(self.s,slot)
        self.event['opponent'].update(faction='왕권파',faction_basis_reason='검증용 관청 기반')
        for c in self.event['choices']:c['effect_review']=review('growth')
        self.m.roll=lambda state,key,sides:1 if key.endswith(':faction') else 10 if ':choice:' in key else 1

    def single(self,kind):
        e=copy.deepcopy(self.event);e['choices']=e['choices'][:1]
        c=e['choices'][0];c['effect_review']=review(kind)
        if kind!='growth':c['growth_targets']=[]
        return e,c

    def test_new_publish_requires_review_and_preserves_input(self):
        e=copy.deepcopy(self.event);e['choices'][0].pop('effect_review');before=copy.deepcopy(self.s)
        with self.assertRaisesRegex(ValueError,'effect_review'):self.m.publish_event(self.s,e)
        self.assertEqual(self.s,before)
        s=self.m.publish_event(self.s,self.event)
        self.assertEqual(s['events'][self.event['id']]['effect_selection_version'],1)
        self.assertEqual(s['draws'],self.s['draws'])

    def test_cash_paid_once_without_growth_requires_source(self):
        e,c=self.single('cash')
        for g in self.m.SUCCESS:c['effects_by_grade'][g]=[{'kind':'cash','delta':3,'reason':'기존 가용 현금 밖의 회수금'}]
        with self.assertRaisesRegex(ValueError,'현금 재원'):self.m.publish_event(self.s,e)
        c['effect_review'].update(cash_source='별도 보관되어 가용 현금에서 제외된 회수금',cash_not_already_counted=True)
        s=self.m.publish_event(self.s,e);out=self.m.resolve_event(s,e['id'],1)
        self.assertEqual(out['cash'],53);self.assertEqual(out['effects'],[])
        with self.assertRaisesRegex(ValueError,'이미 판정'):self.m.resolve_event(out,e['id'],1)

    def test_negative_routes_to_objective_completion_not_start(self):
        e=fixture.event_payload(self.s,self.slot,project=True)
        e['opponent'].update(self.event['opponent']);e['choices']=e['choices'][:1]
        c=e['choices'][0];c.update(mode='immediate',effect_review=review('negative_removal'))
        ident='joseon1836-modifier-14'
        for g in self.m.SUCCESS:c['effects_by_grade'][g]=[{'kind':'retire_negative_modifier','modifier_id':ident,'delta':0,'reason':'경비 심사 정착'}]
        c['project_spec'].update(project_type='construction',completion_condition='연간 심사·납부·감사의 실제 정착 확인',completion_dc=11)
        s=self.m.publish_event(self.s,e);stored=s['events'][e['id']]['choices'][0]
        self.assertEqual(stored['mode'],'project');self.assertEqual(stored['project_spec']['project_type'],'objective')
        self.assertTrue(all(not x for x in stored['effects_by_grade'].values()))
        out=self.m.resolve_event(s,e['id'],1)
        self.assertTrue(any(x['id']==ident for x in out['modifiers']))
        project=next(iter(out['projects'].values()))
        self.assertEqual(project['choice']['project_spec']['completion_effects_by_grade']['성공'][0]['modifier_id'],ident)
        self.assertFalse(out['effects'])

    def test_negative_completion_growth_is_symmetric_and_legacy_is_preserved(self):
        from decimal import Decimal
        c=copy.deepcopy(self.event['choices'][0])
        c.update(mode='project',reward_duration=4)
        c['project_spec']={'duration':{'base':4},'negative_removal_reward_version':1}
        self.m.roll=lambda *args: 2
        values={}
        for grade in self.m.GRADES:
            state=copy.deepcopy(self.s);changes=[]
            self.m.apply_growth(state,c,grade,'test:'+grade,changes,[])
            values[grade]=sum((Decimal(e['annual_pp']) for e in state['effects']),Decimal(0))
            for effect in state['effects']:
                self.assertEqual(effect['end']-effect['start'],40)
        self.assertEqual(values['성공'],0);self.assertEqual(values['실패'],0)
        self.assertGreater(values['대성공'],0)
        self.assertEqual(values['대성공'],values['초성공'])
        self.assertEqual(values['대실패'],-values['대성공'])
        self.assertEqual(values['초실패'],values['대실패'])
        del c['project_spec']['negative_removal_reward_version']
        state=copy.deepcopy(self.s)
        self.m.apply_growth(state,c,'성공','legacy',[],[])
        self.assertGreater(Decimal(state['effects'][0]['annual_pp']),0)

    def test_grade_royal_foreign_and_civil_savings(self):
        from decimal import Decimal
        engine=self.m.dependency('효과선정')
        for grade in self.m.GRADES:
            amount=3 if grade.startswith('초') else 2 if grade.startswith('대') else 1
            success=grade in self.m.SUCCESS
            state=copy.deepcopy(self.s);before=state['countries']['조선']['central']['왕권']
            self.m.apply_royal_outcome(state,grade,[],opposed=True)
            self.assertEqual(state['countries']['조선']['central']['왕권'],max(0,self.m.num(before)*(1+Decimal(amount if success else -amount)/100)))
            state=copy.deepcopy(self.s)
            self.m.apply_royal_outcome(state,grade,[],opposed=False)
            self.assertEqual(state['countries']['조선']['central']['왕권'],self.m.num(before)*(1+Decimal(amount if success else 0)/100))
            self.assertEqual(engine.foreign_attitude_delta('협상',grade),amount if success else -amount)
            self.assertEqual(engine.foreign_attitude_delta('강경',grade),-amount)
            self.assertEqual(engine.foreign_attitude_delta('회피',grade),0)
            self.assertEqual(engine.foreign_attitude_delta('강경',grade,1),-1)
        e,c=self.single('finance_rule')
        for grade in self.m.GRADES:
            c['effects_by_grade'][grade]=[dict(kind='finance_rule',parameter='civil_multiplier',value='0.99',delta=0,reason='중복 집행 절감')]
        before=copy.deepcopy(e)
        state=self.m.publish_event(self.s,e);stored=state['events'][e['id']]['choices'][0]
        self.assertEqual(e,before)
        for grade in self.m.GRADES:
            rows=stored['effects_by_grade'][grade]
            if grade in self.m.SUCCESS:
                self.assertEqual(Decimal(rows[0]['value']),Decimal(1)-Decimal('0.01')*engine.grade_magnitude(grade))
                self.assertEqual(rows[0]['stacking'],'multiply')
                self.assertEqual(stored['civil_savings_version'],2)
            else:self.assertEqual(rows,[])
        self.assertEqual(c['effects_by_grade']['초성공'][0]['value'],'0.99')

    def test_civil_savings_multiply_and_preserve_legacy_effects(self):
        from decimal import Decimal
        state=copy.deepcopy(self.s)
        state['fiscal_policy']={'civil_multiplier':Decimal('0.97')}
        effect=dict(kind='finance_rule',parameter='civil_multiplier',value='0.98',delta=0,reason='별도 개선',stacking='multiply')
        self.m.change_direct(state,effect,[],[])
        self.assertEqual(state['fiscal_policy']['civil_multiplier'],Decimal('0.9506'))
        for _ in range(10):self.m.change_direct(state,effect,[],[])
        self.assertLess(state['fiscal_policy']['civil_multiplier'],Decimal('0.9'))
        before=state['fiscal_policy']['civil_multiplier']
        del effect['stacking']
        self.m.change_direct(state,effect,[],[])
        self.assertEqual(state['fiscal_policy']['civil_multiplier'],before)

    def test_missing_terms_and_unsupported_candidates_rejected(self):
        e,c=self.single('negative_removal')
        with self.assertRaisesRegex(ValueError,'장기 목표형'):self.m.publish_event(self.s,e)
        for kind in ('information','prerequisite','positive_capacity','foreign_attitude'):
            e,c=self.single(kind)
            with self.assertRaisesRegex(ValueError,'지원되지 않는 효과'):self.m.publish_event(self.s,e)

    def test_facility_reserves_capacity_until_completion(self):
        ev=fixture.event_payload(self.s,self.slot,project=True);ev['opponent'].update(self.event['opponent']);ev['choices']=ev['choices'][:1]
        c=ev['choices'][0];c['effect_review']=review('facility')
        c['project_spec'].update(project_type='construction',facility_location='한성',facility_scale='기존 기술 공방',facility_technology='목재 건물과 수공 도구',facility_operation='기존 운영 인력·운영비 범위',facility_capacity={'name':'시험 공방','country':'조선','field_id':16,'field_name':'산업·자원·에너지','kind':'facility','modifier':1})
        s=self.m.publish_event(self.s,ev);s=self.m.resolve_event(s,ev['id'],1)
        reservation=s['facility_modifier_reservations'][0];ident=reservation['modifier']['id']
        self.assertEqual(reservation['status'],'pending');self.assertFalse(any(x['id']==ident for x in s['modifiers']))
        project=next(iter(s['projects'].values()));s['quarter_index']=project['due']
        self.m.roll=lambda state,key,sides:min(15,sides)
        out=self.m.complete_project(s,project['id'],condition_met=True,reason='시설 인수 완료')
        self.assertEqual(out['facility_modifier_reservations'][0]['status'],'activated')
        self.assertEqual(sum(x['id']==ident for x in out['modifiers']),1);self.assertTrue(out['effects'])

    def test_attitude_only_improves_registered_country_on_success(self):
        ev,c=self.single('diplomatic_attitude');c['effect_review'].update(country='일본',contact_basis='기존 연락 경로')
        for g in self.m.SUCCESS:c['effects_by_grade'][g]=[{'kind':'attitude','country':'일본','delta':1,'reason':'상대와의 교섭 성과'}]
        s=self.m.publish_event(self.s,ev);out=self.m.resolve_event(s,ev['id'],1)
        self.assertEqual(out['attitudes']['일본'],self.s['attitudes']['일본']+1);self.assertFalse(out['effects'])
        bad=copy.deepcopy(ev);bad['choices'][0]['effects_by_grade']['실패']=[{'kind':'attitude','country':'일본','delta':1,'reason':'실패 개선'}]
        with self.assertRaises(ValueError):self.m.publish_event(self.s,bad)

    def test_foreign_negotiation_replaces_automatic_attitude(self):
        ev=copy.deepcopy(self.event);ev['opponent'].update(country='일본',name='일본 연락 담당자')
        ev['opponent'].pop('faction',None);ev['opponent'].pop('faction_basis_reason',None)
        ev['opponent']['basis']['country']='일본'
        ev['situation']['stakeholders'][0]['actor']=ev['opponent']['name']
        ev.update(self.m.dependency('사건유형검수').prepare_situation(ev['situation']))
        ev['stakeholder_review']=copy.deepcopy(ev['situation']['stakeholders'])
        for c,action in zip(ev['choices'],['협상','강경','회피']):c['foreign_action']=action
        c=ev['choices'][0];c['growth_targets']=[]
        c['effect_review']=review('diplomatic_attitude',country='일본',contact_basis='기존 연락')
        for g in self.m.SUCCESS:c['effects_by_grade'][g]=[{'kind':'attitude','country':'일본','delta':2,'reason':'교섭 성과'}]
        s=self.m.publish_event(self.s,ev);out=self.m.resolve_event(s,ev['id'],1)
        self.assertEqual(out['attitudes']['일본'],self.s['attitudes']['일본']+2)

    def test_double_transfer_all_grades_limits_and_legacy(self):
        e,c=self.single('political_influence');s=self.m.publish_event(self.s,e);event=s['events'][e['id']];c=event['choices'][0]
        for grade in self.m.GRADES:
            for balance in (0,1,20):
                for marked,factor in ((True,2),(False,1)):
                    test=copy.deepcopy(s);test['factions']={f:balance for f in s['factions']}
                    ev=copy.deepcopy(event)
                    if not marked:ev.pop('effect_selection_version')
                    self.m.roll=lambda state,key,sides:sides
                    changes=[];self.m.actual_faction_transfer(test,ev,c,grade,changes)
                    donor='왕권파' if grade in self.m.SUCCESS else '풍양조씨파'
                    sides=3 if grade.startswith('초') else 2 if grade.startswith('대') else 1
                    self.assertEqual(changes[0]['amount'],min(balance,sides*factor))
                    self.assertEqual(changes[0]['from'],donor)
                    self.assertEqual(sum(map(self.m.num,test['factions'].values())),balance*3)
        same=copy.deepcopy(event);same['opponent']['faction']='풍양조씨파';changes=[]
        self.m.roll=lambda *args:self.fail('같은 파벌은 추첨 없음')
        self.m.actual_faction_transfer(copy.deepcopy(s),same,c,'성공',changes);self.assertEqual(changes,[])

    def test_legacy_rules_hash_and_current_state_preserved(self):
        current,_=isolated.published(self.m);before=copy.deepcopy(current)
        old=copy.deepcopy(self.m.GROWTH.RULE)
        old['direct_change']='일반 개발은 성장률만;전쟁 파괴/영토 편입 등 기반 자체 변화는 직접 증감·동일 효과 이중 지급 금지'
        legacy_royal='직접 선택 최초판정 성공이상 왕권+1·D10 실제대항/정책대항 패배−1·비대항/D20착수 실패0·원점수 하한0·감쇠없음·장기착수포함·자동정산/자동착수/완료제외·소급없음'
        old['other_benefits']['royal']=legacy_royal
        old['other_benefits']['foreign_attitude']='협상성공이상+1·강경선택-1·회피0·미수교관계자동생성금지'
        central=copy.deepcopy(self.m.GROWTH.CENTRAL_RULE)
        central['royal_success_flat_bonus_rule']=legacy_royal
        central['royal_success_flat_bonus']=True
        central['royal_outcome']['version']=1
        central['royal_outcome'].pop('mode',None)
        central['royal_outcome'].pop('success_by_grade',None)
        central['royal_outcome'].pop('opposed_failure_by_grade',None)
        expected=self.m.digest([self.m.POLICY,old,self.m.LINKS.CATALOG,self.m.COST_POLICY,central,self.m.load('외국중앙성장률.json')])
        self.assertEqual(self.m.rules_hash(),expected)
        for e in current['events'].values():
            if e['status']=='published':self.assertEqual(e['rules_hash'],expected)
        self.assertEqual(current,before)

    def test_policy_competition_uses_selected_political_stakes_on_defeat(self):
        e=copy.deepcopy(self.event);e['type']='policy_competition';e.pop('opponent')
        for c in e['choices']:
            c['execution_by_grade']={g:'winner' if g not in self.m.SUCCESS else 'choice' for g in self.m.GRADES}
            c['response']['action']='서로 다른 집행 방안 '+str(c['number'])
        first,second,third=e['choices']
        first.update(growth_targets=[],effect_review=review('political_influence'))
        second.update(growth_targets=[],effect_review=review('cash',cash_source='별도 회수금',cash_not_already_counted=True))
        for g in self.m.SUCCESS:second['effects_by_grade'][g]=[{'kind':'cash','delta':3,'reason':'별도 회수금'}]
        self.m.roll=lambda state,key,sides:1 if key.endswith(':faction') or key.endswith(':choice:1') else 10
        s=self.m.publish_event(self.s,e);stored=s['events'][e['id']];stored.pop('numbered_policy');stored.pop('baseline_bonus')
        stored['choices'][0]['execution_by_grade']=copy.deepcopy(e['choices'][0]['execution_by_grade'])
        stored['disclosure_hash']=self.m.digest({k:v for k,v in stored.items() if k not in ('status','disclosure_hash')})
        out=self.m.resolve_event(s,e['id'],1);r=out['results'][-1]
        self.assertNotIn(r['grade'],self.m.SUCCESS);self.assertNotEqual(r['adopted'],1)
        transfer=next(x for x in r['changes'] if x['label']=='파벌 이전')
        self.assertEqual(transfer['amount'],2)
        self.assertEqual(transfer['from'],'풍양조씨파')

    def test_agreed_project_uses_review_without_faction_effect(self):
        e=fixture.event_payload(self.s,self.slot,project=True);e['choices']=e['choices'][:1]
        e['choices'][0]['effect_review']=review('growth')
        e.update(type='project_start',agreed_project=True,start_dc=11,difficulty='보통')
        e.pop('opponent')
        s=self.m.publish_event(self.s,e)
        self.assertEqual(s['events'][e['id']]['effect_selection_version'],1)
        e['choices'][0]['effect_review']=review('political_influence');e['choices'][0]['growth_targets']=[]
        with self.assertRaisesRegex(ValueError,'국내 D10'):self.m.publish_event(self.s,e)


if __name__=='__main__':unittest.main()
