"""성공에만 조건부 약정이 생기며 미래 지원은 지금 집행하지 않는다."""
import copy
import sys
import unittest
from pathlib import Path
from unittest.mock import patch
sys.path.insert(0,str(Path(__file__).resolve().parent))
import test_cooperation_runtime as fixtures

class ConditionalTreatyTests(unittest.TestCase):
    setUp=fixtures.CooperationRuntimeTests.setUp
    prepared=fixtures.CooperationRuntimeTests.prepared
    def conditional(self):
        s,event=self.prepared()
        c=event['choices'][0]
        c['growth_targets']=[]
        c['effect_review']={'primary':'dedicated','direct_result':'조건부 조약 체결','reason':'실제 협정','nonduplication':'현재 성장·현금 지급 없음','dedicated_basis':'cooperation_spec 전용'}
        spec=c['cooperation_spec'];spec['success_only']=True
        spec['conditional_commitment']={'id':'secret-obligation','title':'조건부 영청 전쟁 약정','summary':'전쟁 때만 지원','trigger':{'kind':'future_foreign_war','countries':['영국','청나라']},'terms':'미래 실제 영청 전쟁에만 총4 지원·독립 필수 강화조항·종전 철수','cash_cap':'4'}
        spec['record']['terms']=spec['conditional_commitment']['terms']
        return s,event

    def test_each_grade_forms_only_on_success_without_early_payment(self):
        for grade in self.e.GRADES:
            with self.subTest(grade=grade):
                s,event=self.conditional();s=self.e.publish_event(s,event)
                before=copy.deepcopy(s)
                displayed=self.e.dependency('표준출력').compact_effects(s,s['events'][event['id']]['choices'][0])
                self.assertIn('독립 필수 강화조항',displayed)
                self.assertIn('실패계열',displayed)
                with patch.object(self.e,'grade',return_value=grade):out=self.e.resolve_event(s,event['id'],1)
                self.assertEqual(out['cash'],before['cash'])
                self.assertEqual(out['active_wars'],[])
                self.assertEqual(out['effects'],before['effects'])
                self.assertEqual(out['countries']['조선']['nodes'],before['countries']['조선']['nodes'])
                rows=out.get('active_commitments',[])
                if grade in self.e.SUCCESS:
                    item=next(x for x in rows if x['id']=='secret-obligation')
                    self.assertEqual(item['status'],'awaiting_trigger')
                    self.assertFalse(item['triggered'])
                    self.assertEqual(item['cash_paid'],'0')
                    self.assertEqual(item['cash_cap'],'4')
                    self.assertEqual(len([x for x in rows if x['id']=='secret-obligation']),1)
                    treaty=out['diplomacy_registry']['countries']['일본']['cooperations'][0]
                    self.assertEqual(treaty['conditional_commitment'],event['choices'][0]['cooperation_spec']['conditional_commitment'])
                else:
                    self.assertFalse(any(x['id']=='secret-obligation' for x in rows))
                    self.assertNotIn('diplomacy_registry',out)
                self.assertEqual(s,before)
                with self.assertRaises(ValueError):self.e.resolve_event(out,event['id'],1)

    def test_conversion_preserves_original_without_judging(self):
        s,event=self.prepared();s=self.e.publish_event(s,event)
        previous=copy.deepcopy(s['events'][event['id']]);before=copy.deepcopy(s)
        draft={k:copy.deepcopy(event[k]) for k in ('id','slot_id','field_ids','reporter_id','type','type_reason','title','speech','stakeholder_review')}
        draft.update(choices=[],replace_published_event=True,migration_player_text='이 사건을 자유행동으로 전환')
        out=self.e.prepare_free_action(s,draft)
        self.assertEqual(out['free_action_migrations'][-1]['previous'],previous)
        self.assertEqual(out['schedule'][0]['kind'],'central')
        self.assertNotIn(event['id'],out['events'])
        self.assertEqual(out['event_drafts'][-1]['choices'],[])
        self.assertEqual(out['draws'],s['draws'])
        self.assertEqual(out['results'],s['results'])
        self.assertEqual(out['cash'],s['cash'])
        self.assertEqual(s,before)
        self.assertEqual(out['revision'],before['revision']+1)

if __name__=='__main__':unittest.main()
