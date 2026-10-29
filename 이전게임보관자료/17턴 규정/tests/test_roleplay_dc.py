import copy
import unittest
from types import SimpleNamespace
from test_standard_runtime import e, r
import test_generation_stages as generation

m=e.dependency('역할극난이도');api=SimpleNamespace(**vars(e))

class RoleplayDCTests(unittest.TestCase):
    def ready(self):
        f=generation.GenerationStages();s,sid=f.ready();p=f.payload(s);s=e.publish_event(s,p)
        return s,p['id']
    def begin(self,s,ident):
        return m.review(s,{'event_id':ident,'issues':[{'id':str(i),'actor':name,'obstacle':'집행 권한과 부담 미조정','major':True} for i,name in enumerate(['담당 관청','현장 담당자'])]},api)
    def finalize(self,s,ident,delta,status='resolved',critical=False):
        return m.review(s,{'event_id':ident,'findings':[{'id':str(i),'status':status,'evidence':'담당자와 책임·실행 범위를 구체적으로 합의' if status=='resolved' else '협력 철회를 명시' if status=='worsened' else '이해만 표하고 조건은 유지','capacity_field_ids':[],'critical':critical} for i in range(2)],'delta':delta,'reason':'실제 권한·부담의 변화 검토'},api,final=True)
    def test_base_and_issues_fixed_without_game_effects(self):
        s,ident=self.ready();before=copy.deepcopy(s);out=self.begin(s,ident)
        for key in ['cash','draws','results','events','projects','factions']:self.assertEqual(out[key],before[key])
        with self.assertRaises(ValueError):self.begin(out,ident)
        with self.assertRaises(ValueError):e.resolve_event(out,ident,1)
    def test_all_five_adjustments_affect_actual_margin_and_report(self):
        for delta in range(-2,3):
            s,ident=self.ready();base=e.resolve_event(s,ident,1)['results'][-1]
            out=self.begin(s,ident);out=self.finalize(out,ident,delta,'worsened' if delta>0 else 'resolved' if delta<0 else 'unresolved',delta==2)
            self.assertEqual(out['draws'],s['draws'])
            view=e.dependency('운영조회').event_view(out,ident)
            self.assertEqual(view['roleplay_dc_review']['final_dc'],base['dc']+delta)
            self.assertIn('최종 DC',r.event_block(out,out['events'][ident]))
            result=e.resolve_event(out,ident,1);record=result['results'][-1]
            self.assertEqual(record['dc'],base['dc']+delta)
            self.assertEqual(record['margin'],base['margin']-delta)
            self.assertEqual(record['player_die'],base['player_die'])
            self.assertIn('역할극 기준 DC',r.result_block(record,result))
    def test_invalid_evidence_delta_and_double_finalization(self):
        s,ident=self.ready();s=self.begin(s,ident)
        for delta,status,critical in [(-3,'resolved',False),(-1,'unresolved',False),(1,'resolved',False),(2,'worsened',False)]:
            with self.assertRaises(ValueError):self.finalize(s,ident,delta,status,critical)
        out=self.finalize(s,ident,-1)
        with self.assertRaises(ValueError):self.finalize(out,ident,-1)
    def test_actual_opposition_and_finished_event_rejected(self):
        s,ident=self.ready();bad=copy.deepcopy(s);bad['events'][ident]['type']='actual_opposition'
        with self.assertRaises(ValueError):self.begin(bad,ident)
        out=e.resolve_event(s,ident,1)
        with self.assertRaises(ValueError):self.begin(out,ident)
    def test_capacity_overlap_and_changed_snapshot_rejected(self):
        s,ident=self.ready();s=self.begin(s,ident)
        payload={'event_id':ident,'findings':[{'id':str(i),'status':'resolved','evidence':'실제 협의 내용','capacity_field_ids':[1]} for i in range(2)],'delta':-1,'reason':'검토'}
        s['events'][ident]['bonuses']['1']['applied_capacity_field_ids']=[1]
        event=s['events'][ident];event['disclosure_hash']=e.digest({k:v for k,v in event.items() if k not in ('status','disclosure_hash')})
        with self.assertRaises(ValueError):m.review(s,payload,api,final=True)
        s['roleplay_dc_reviews'][ident]['event_hash']=event['disclosure_hash']
        with self.assertRaisesRegex(ValueError,'중복'):m.review(s,payload,api,final=True)
    def test_opposed_alternative_gets_no_dc_adjustment(self):
        s,ident=self.ready();s=self.begin(s,ident)
        self.assertIsNone(m.adjustment(s,s['events'][ident],2,api))
        out=e.resolve_event(s,ident,2)
        self.assertNotIn('roleplay_dc_review',out['results'][-1])

if __name__=='__main__':unittest.main()
