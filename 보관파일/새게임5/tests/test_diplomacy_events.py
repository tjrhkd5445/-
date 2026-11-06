import sys as _legacy_sys
from pathlib import Path as _LegacyPath
_legacy_sys.path.insert(0,str(_LegacyPath(__file__).resolve().parents[2]/'tests'))
import legacy_relative_fixture as legacy_fixture
import copy
import importlib.util
from pathlib import Path
import unittest
from unittest.mock import patch

ROOT=Path(__file__).resolve().parents[1]

def module(name):
    spec=importlib.util.spec_from_file_location('diplomacy_test_'+name,ROOT/(name+'.py'))
    m=importlib.util.module_from_spec(spec);spec.loader.exec_module(m);return legacy_fixture.install_v1(m)

class DiplomacyTests(unittest.TestCase):
    def setUp(self):
        self.e=module('표준운영');self.d=self.e.dependency('외교사건')
        self.s=self.e.begin_quarter(self.e.fresh_state('diplomacy-fixture'))
        self.api=self.e.SimpleNamespace(**self.e.__dict__)
    def ids(self,country):return {x['id'] for x in self.d.candidates(self.s,country)['eligible']}
    def configured(self):
        self.s['diplomacy_registry']=self.d.initial_registry(self.s)
        return self.s['diplomacy_registry']
    def test_confirmed_types_and_war_trigger_are_limited_to_war_candidate(self):
        for row in self.d.RULE['candidates']:
            expected='actual_opposition' if row['kind'] in ('pressure','withdrawal','war') else 'policy_competition'
            self.assertEqual(row['judgment_type'],expected)
            if row['id']=='war_outbreak':
                transition=row['state_effects']['war_transition']
                self.assertEqual(transition['trigger_grades'],['실패','대실패','초실패'])
                self.assertEqual(transition['effect'],'automatic_war_start')
                self.assertEqual(transition['on_success'],'no_automatic_war_start')
                self.assertEqual(transition['runtime_status'],'pending_war_engine_connection')
            elif row.get('withdrawal_outcome_rule'):
                self.assertEqual(row['resolution_status'],'confirmed')
                self.assertEqual(row['withdrawal_outcome_rule']['runtime_status'],'connected')
            elif row.get('cooperation_lifecycle_rule'):self.assertEqual(row['resolution_status'],'confirmed')
            else:self.assertIsNone(row['state_effects'])
    def test_band_boundaries_and_unknown(self):
        for value,expected in [(None,'unregistered'),(0,'rupture'),(1,'hostile'),(19.5,'hostile'),(20,'tense'),(39.9,'tense'),(40,'neutral'),(59,'neutral'),(60,'friendly'),(79.9,'friendly'),(80,'close'),(100,'close')]:
            self.assertEqual(self.d.band(value),expected)
        for value in [-1,101,True,'NaN']:
            with self.assertRaises(ValueError):self.d.band(value)
    def test_preview_does_not_mutate_or_create_relations(self):
        before=copy.deepcopy(self.s);view=self.d.preview(self.s)
        self.assertFalse(view['activated']);self.assertIn('미리보기',view['source'])
        self.assertEqual(before,self.s);self.assertTrue(view['pending_candidates'])
        self.assertFalse(self.ids('미국'))
        self.assertNotIn('legation_offer',self.ids('일본'))
    def test_unregistered_attitude_requires_special_event_even_with_known_contact(self):
        data=self.configured();p=data['countries']['미국'];p.update(appeared=True,contact=True,relation='unregistered')
        before=copy.deepcopy(self.s);view=self.d.candidates(self.s,'미국')
        self.assertEqual(view['eligible'],[]);self.assertIn('특별사건',view['blocked_reason'])
        self.assertEqual(self.s,before);self.assertNotIn('미국',self.s['attitudes'])
    def test_registered_attitude_opens_general_relations_candidate_without_forming_relations(self):
        data=self.configured();p=data['countries']['미국'];p.update(appeared=True,contact=True,relation='unregistered')
        for attitude in [40,55,65,90]:
            self.s['attitudes']['미국']=attitude
            self.assertIn('first_contact',self.ids('미국'))
            self.assertEqual(p['relation'],'unregistered')
        p['relation']='established'
        self.assertNotIn('first_contact',self.ids('미국'))
        p['relation']='severed'
        self.assertNotIn('first_contact',self.ids('미국'))
        self.assertIn('reopen_talks',self.ids('미국'))
    def test_existing_initial_attitudes_do_not_require_fabricated_special_history(self):
        self.assertIn('trade_agreement',self.ids('일본'))
        self.s['attitudes']['일본']=0
        self.assertNotIn('blocked_reason',self.d.candidates(self.s,'일본'))
    def test_explicit_absence_is_distinct_from_unknown(self):
        data=self.configured();data['countries']['일본']['legation_present']=False
        self.assertIn('legation_offer',self.ids('일본'))
        data['countries']['일본']['legation_present']=True
        self.assertNotIn('legation_offer',self.ids('일본'))
    def test_expired_treaty_not_renewed_and_active_alliance_required(self):
        data=self.configured();p=data['countries']['일본'];q=self.s['quarter_index']
        p['treaties']=[{'id':'t1','type':'alliance','status':'active','end_quarter':q-1}]
        self.assertNotIn('agreement_renewal',self.ids('일본'))
        p['treaties'][0]['end_quarter']=q
        self.assertIn('agreement_renewal',self.ids('일본'))
        self.s['attitudes']['일본']=90;p['crises']=[{'id':'crisis1','status':'active'}]
        self.assertIn('allied_assistance',self.ids('일본'))
        p['treaties'][0]['end_quarter']=q-1
        self.assertNotIn('allied_assistance',self.ids('일본'))
    def test_pending_excludes_but_completed_allows_repeat(self):
        data=self.configured();ident=next(iter(self.ids('일본')))
        data['active']['일본:'+ident]={'event_id':'pending','quarter':0}
        self.assertNotIn(ident,self.ids('일본'))
        data['active'].clear();data['history'].append({'kind':'outcome','country':'일본','candidate_id':ident,'quarter':self.s['quarter_index']})
        self.assertIn(ident,self.ids('일본'))
    def test_completed_candidate_has_no_wait_in_any_following_quarter(self):
        data=self.configured();ended=self.s['quarter_index'];ident='routine_talks'
        self.assertTrue(all('cooldown_quarters' not in c for c in self.d.RULE['candidates']))
        data['history'].append({'kind':'outcome','country':'일본','candidate_id':ident,'quarter':ended})
        for offset in range(6):
            self.s['quarter_index']=ended+offset
            self.assertIn(ident,self.ids('일본'))
    def test_activation_uses_only_implemented_candidates_without_mutating_input(self):
        before=copy.deepcopy(self.s)
        out=self.d.activate(self.s,{'player_text':'구현 완료 후보만 활성화'},self.api)
        self.assertEqual(before,self.s)
        self.assertTrue(out['diplomacy_registry']['enabled'])
        record=out['diplomacy_registry']['history'][-1]
        ready={c['id'] for c in self.d.RULE['candidates'] if not self.d.runtime_reasons(c)}
        pending={c['id'] for c in self.d.RULE['candidates'] if self.d.runtime_reasons(c)}
        self.assertTrue(ready);self.assertTrue(pending)
        self.assertEqual(set(record['ready_candidates']),ready)
        self.assertEqual(set(record['excluded_candidates']),pending)
        for country in out['diplomacy_registry']['countries']:
            eligible={c['id'] for c in self.d.candidates(out,country)['eligible']}
            self.assertLessEqual(eligible,ready)
            self.assertFalse(eligible & pending)
        for key in ('cash','attitudes','quarter_index','results','draws','projects'):
            self.assertEqual(out[key],before[key])
    def test_confirmation_validates_and_keeps_game_values(self):
        out=self.d.update(self.s,{'country':'일본','facts':{'legation_present':False},'player_text':'일본 공관 없음 확정'},self.api)
        self.assertFalse(out['diplomacy_registry']['countries']['일본']['legation_present'])
        for key in ['cash','attitudes','quarter_index','results']:self.assertEqual(out[key],self.s[key])
        before=copy.deepcopy(self.s)
        with self.assertRaises(ValueError):self.d.update(self.s,{'country':'일본','facts':{'legation_present':'아마 없음'},'player_text':'확정'},self.api)
        self.assertEqual(before,self.s)
    def test_disabled_prepare_leaves_legacy_slot(self):
        slot={'primary_field_id':26,'kind':'central','generation_stage':'awaiting_situation'}
        self.d.prepare_slot(self.s,slot)
        self.assertEqual(slot['generation_stage'],'awaiting_situation')
    def test_draw_locks_country_candidate_and_refuses_reroll(self):
        data=self.configured();data['enabled']=True
        slot={'id':'diplomatic-slot','kind':'central','primary_field_id':26,'generation_version':2,'generation_stage':'awaiting_diplomacy','core_effect':'growth'}
        self.s['schedule']=[slot]
        out=self.d.draw(self.s,{'slot_id':slot['id']},self.api)
        out2=self.d.draw(copy.deepcopy(self.s),{'slot_id':slot['id']},self.api)
        self.assertEqual(out['schedule'][0]['diplomacy_selection'],out2['schedule'][0]['diplomacy_selection'])
        self.assertEqual(out['schedule'][0]['generation_stage'],'awaiting_situation')
        with self.assertRaises(ValueError):self.d.draw(out,{'slot_id':slot['id']},self.api)
        with self.assertRaises(ValueError):self.d.draw(self.s,{'slot_id':slot['id'],'country':'일본'},self.api)
        view=self.e.dependency('운영조회').plan_view(out)['schedule'][0]['diplomacy_selection']
        self.assertNotIn('profile',view);self.assertNotIn('rule',view)
    def test_empty_core_pool_holds_without_reroll(self):
        data=self.configured();data['enabled']=True
        self.s['schedule']=[{'id':'diplomatic-slot','kind':'central','primary_field_id':26,'generation_version':2,'generation_stage':'awaiting_diplomacy','core_effect':'political_influence'}]
        out=self.d.draw(self.s,{'slot_id':'diplomatic-slot'},self.api)
        self.assertEqual(out['schedule'][0]['generation_stage'],'awaiting_player_decision')
        self.assertNotIn('diplomacy_selection',out['schedule'][0]);self.assertEqual(out['draws'],self.s['draws'])
    def test_publication_rejects_tampered_snapshot(self):
        self.s['schedule']=[{'id':'slot','diplomacy_selection':{'country':'일본'},'diplomacy_selection_hash':'wrong'}]
        with self.assertRaisesRegex(ValueError,'変更|변경'):
            self.d.validate_publication(self.s,{'slot_id':'slot'})

if __name__=='__main__':unittest.main()
