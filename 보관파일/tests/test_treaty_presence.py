import copy
import unittest
from types import SimpleNamespace
from test_standard_runtime import e,r,event_payload

m=e.dependency('외교협력')
api=SimpleNamespace(**vars(e))


class TreatyPresenceTests(unittest.TestCase):
    def state(self):
        s=e.fresh_state('treaty-presence');s['diplomacy_registry']=e.dependency('외교사건').initial_registry(s)
        s['attitudes']['영국']=60
        s['diplomacy_registry']['countries']['영국'].update(appeared=True,contact=True,relation='unregistered')
        return s
    def spec(self):
        return {'country':'영국','collection':'treaties','operation':'create','facts':{'relation':'established'},
            'record':{'id':'new-treaty','name':'시험 수교조약','type':'수교·통상','terms':'상호 합의한 수교·통상 조건','end_quarter':None}}
    def test_treaty_defaults_frozen_then_formed_not_on_read(self):
        s=self.state();f=m.validate_spec(s,self.spec(),api)
        self.assertTrue(f['facts']['trade_active']);self.assertTrue(f['facts']['representative_present']);self.assertTrue(f['facts']['legation_present'])
        self.assertIsNone(s['diplomacy_registry']['countries']['영국']['legation_present'])
        m.form(s,f,[],'test',api);p=s['diplomacy_registry']['countries']['영국']
        self.assertTrue(all(p[k] for k in ('trade_active','representative_present','legation_present')))
        self.assertIn('대표: 주재 / 공관: 있음',r.render_diplomacy_status(s))
    def test_explicit_false_is_not_overridden_and_other_cooperation_has_no_defaults(self):
        s=self.state();spec=self.spec();spec['facts']['legation_present']=False
        self.assertFalse(m.validate_spec(s,spec,api)['facts']['legation_present'])
        spec=self.spec();spec.update(collection='cooperations',facts={});spec['record']['type']='교육 교류'
        self.assertEqual(m.validate_spec(s,spec,api)['facts'],{})
    def test_explicit_migration_active_and_pending_preserves_past_and_waits_for_completion(self):
        s=self.state();profile=s['diplomacy_registry']['countries']['영국'];profile['relation']='established'
        active=copy.deepcopy(self.spec()['record']);active.update(status='active',start_quarter=0)
        profile['treaties']=[active]
        # A separate pending treaty must retain its promise until actual completion.
        s['attitudes']['청나라']=65
        spec=self.spec();spec['country']='청나라';spec['record']['id']='pending-treaty'
        spec['facts']={'relation':'established','trade_active':True}
        f=m.validate_spec(s,spec,api)
        for k in ('representative_present','legation_present'):f['facts'].pop(k);f['previous_facts'].pop(k)
        choice=event_payload(s,{'id':'test','node_id':None,'field_ids':[20,1,3]},project=True)['choices'][0]
        choice.update(cooperation_spec=copy.deepcopy(spec),cooperation_frozen=f,cooperation_frozen_hash=m.digest(f))
        s['projects']={'pending':{'id':'pending','status':'active','choice':choice,'source_event':'test'}}
        s['diplomacy_registry']['promises']={'pending':{'status':'promised','spec':copy.deepcopy(f)}}
        before=copy.deepcopy(s)
        out=m.activate_treaty_presence(s,{'player_text':'조약 발효 시 대표·공관 자동 배치'},api)
        p=out['diplomacy_registry']['countries']['영국'];self.assertTrue(p['trade_active'] and p['representative_present'] and p['legation_present'])
        self.assertIsNone(out['diplomacy_registry']['countries']['청나라']['legation_present'])
        for key in ('cash','draws','results','effects'):self.assertEqual(out[key],before[key])
        project=out['projects']['pending'];project['status']='delayed';m.on_completion(out,project,'실패',[],api)
        self.assertIsNone(out['diplomacy_registry']['countries']['청나라']['legation_present'])
        project['status']='completed';m.on_completion(out,project,'성공',[],api)
        self.assertTrue(out['diplomacy_registry']['countries']['청나라']['legation_present'])
        self.assertEqual(out['diplomacy_registry']['promises']['pending']['status'],'formed')
    def test_scoreboard_read_does_not_reverse_explicit_withdrawal(self):
        s=self.state();profile=s['diplomacy_registry']['countries']['영국'];profile.update(relation='established',representative_present=False,legation_present=False,trade_active=False)
        before=copy.deepcopy(s);body=r.render_diplomacy_status(s)
        self.assertIn('대표: 없음 / 공관: 없음',body);self.assertEqual(s,before)


if __name__=='__main__':unittest.main()
