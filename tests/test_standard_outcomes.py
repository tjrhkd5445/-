import copy,json,subprocess,sys,tempfile,unittest
from pathlib import Path
from types import SimpleNamespace
from unittest.mock import patch
from test_standard_runtime import e,event_payload,open_planned,ROOT

class StandardOutcomes(unittest.TestCase):
 def setUp(self):
  self.api=SimpleNamespace(**vars(e));self.m=e.dependency('표준성과표')
  self.s=open_planned(e.fresh_state('standard-outcomes'))
 def civil(self,project=False):
  v=event_payload(self.s,self.s['schedule'][0],project=project)
  c=v['choices'][0];c['effect_review'].update(primary='finance_rule');c['growth_targets']=[]
  c['outcome_profile']={'type':'civil_operating_cost','version':1,'target':'civil_multiplier','base_value':'1','success_step':'0.01'}
  return v
 def negative(self):
  v=event_payload(self.s,self.s['schedule'][0],project=True)
  c=v['choices'][0];c['effect_review'].update(primary='negative_removal')
  c['outcome_profile']={'type':'negative_removal','version':1,'target':'joseon1836-modifier-09'}
  return v
 def test_negative_profile_without_completion_conditions(self):
  v=self.negative();v['choices'][0]['project_spec'].pop('completion_condition')
  out=e.publish_event(self.s,v)
  self.assertIn(v['id'],out['events'])

 def manual(self,v):
  result=copy.deepcopy(v);c=result['choices'][0];p=c.pop('outcome_profile')
  rows={g:[] for g in e.GRADES}
  for g in e.SUCCESS:
   if p['type']=='civil_operating_cost':
    value={'성공':'0.99','대성공':'0.98','초성공':'0.97'}[g]
    rows[g]=[{'kind':'finance_rule','parameter':'civil_multiplier','value':value,'delta':0,'reason':self.m.CIVIL_REASON}]
   else:rows[g]=[{'kind':'retire_negative_modifier','modifier_id':p['target'],'delta':0,'reason':c['effect_review']['reason']}]
  if c['mode']=='project':c['project_spec']['completion_effects_by_grade']=rows
  else:c['effects_by_grade']=rows
  return result
 def test_six_civil_rows_match_existing_preparation_and_are_idempotent(self):
  for project in [False,True]:
   v=self.civil(project);before=copy.deepcopy(v);state=copy.deepcopy(self.s)
   got=self.m.expand(v,self.api,self.s);self.assertEqual(got,self.m.expand(got,self.api,self.s))
   norm=e.dependency('효과선정').prepare(got);manual=e.dependency('효과선정').prepare(self.manual(v))
   key='project_spec' if project else 'effects_by_grade'
   self.assertEqual(norm['choices'][0][key],manual['choices'][0][key])
   self.assertEqual(v,before);self.assertEqual(self.s,state)
 def test_negative_six_rows_and_existing_growth_mapping(self):
  v=self.negative();got=self.m.expand(v,self.api,self.s)['choices'][0]
  self.assertTrue(all(not rows for rows in got['effects_by_grade'].values()))
  for grade in e.GRADES:
   self.assertEqual(bool(got['project_spec']['completion_effects_by_grade'][grade]),grade in e.SUCCESS)
   expected=0 if grade in ('실패','성공') else -1 if grade in ('초실패','대실패') else 1
   self.assertEqual(e.dependency('효과선정').completion_growth(got,grade),('성공',expected))
 def test_publication_disclosure_matches_manual_for_both_types(self):
  for make in [self.civil,self.negative]:
   v=make();auto=e.publish_event(self.s,v);manual=e.publish_event(self.s,self.manual(v))
   a=auto['events'][v['id']]['choices'][0];b=manual['events'][v['id']]['choices'][0]
   self.assertEqual(a['disclosure'],b['disclosure'])
   self.assertEqual(a['execution_by_grade'],b['execution_by_grade'])
 def test_negative_completion_all_six_grades_matches_manual_effects_and_experience(self):
  v=self.negative()
  states=[]
  for payload in [v,self.manual(v)]:
   published=e.publish_event(self.s,payload)
   with patch.object(e,'grade',return_value='성공'):started=e.resolve_event(published,v['id'],1)
   self.assertFalse(started.get('retired_modifiers'))
   states.append(started)
  pid=v['id']+':project'
  for grade in e.GRADES:
   results=[]
   for started in states:
    ready=copy.deepcopy(started);ready['quarter_index']=ready['projects'][pid]['due']
    with patch.object(e,'grade',return_value=grade):done=e.complete_project(ready,pid,condition_met=True,reason='검증용 완료조건 충족')
    results.append(done)
   for key in ['cash','effects','modifiers','retired_modifiers','draws']:
    self.assertEqual(results[0].get(key),results[1].get(key),(grade,key))
   self.assertEqual(results[0]['results'][-1]['changes'],results[1]['results'][-1]['changes'])
 def test_conflicting_partial_or_extra_manual_effects_rejected(self):
  for kind in [self.civil,self.negative]:
   v=kind();c=v['choices'][0];c['effects_by_grade']['성공']=[{'kind':'cash','delta':1}]
   with self.assertRaisesRegex(ValueError,'충돌'):self.m.expand(v,self.api,self.s)
  v=self.negative();v['choices'][0]['project_spec']['completion_effects_by_grade']['실패']=[{'kind':'cash','delta':1}]
  with self.assertRaisesRegex(ValueError,'충돌'):self.m.expand(v,self.api,self.s)
 def test_version_parameters_target_and_mixed_effects_rejected(self):
  for update in [{'version':2},{'version':True},{'base_value':'0.9'},{'success_step':'0.02'},{'target':'base_multiplier'},{'unknown':1}]:
   v=self.civil();v['choices'][0]['outcome_profile'].update(update)
   with self.assertRaises(ValueError):self.m.expand(v,self.api,self.s)
  v=self.civil();v['choices'][0]['effect_review']['secondary']=['cash']
  with self.assertRaises(ValueError):self.m.expand(v,self.api,self.s)
  for target in ['absent','joseon1836-modifier-01']:
   v=self.negative();v['choices'][0]['outcome_profile']['target']=target
   with self.assertRaises(ValueError):self.m.expand(v,self.api,self.s)
 def test_missing_human_conditions_and_wrong_project_type_rejected(self):
  for key in ['cash','duration','completion_dc','result_speech']:
   v=self.negative();del v['choices'][0]['project_spec'][key]
   with self.assertRaises(ValueError):self.m.expand(v,self.api,self.s)
  v=self.negative();v['choices'][0]['project_spec']['project_type']='construction'
  with self.assertRaises(ValueError):self.m.expand(v,self.api,self.s)
 def test_legacy_manual_input_unchanged_and_published_profile_not_regenerated(self):
  v=self.manual(self.civil());v['status']='published';before=copy.deepcopy(v)
  self.assertEqual(self.m.expand(v,self.api,self.s),before)
  v=self.civil();v['status']='published'
  with self.assertRaises(ValueError):self.m.expand(v,self.api,self.s)
 def test_cli_generation_preserves_state_bytes_and_draws(self):
  with tempfile.TemporaryDirectory() as temp:
   state=Path(temp)/'state.json';source=Path(temp)/'input.json'
   e.save_state(state,self.s);before=state.read_bytes();source.write_text(json.dumps(self.civil(),ensure_ascii=False))
   out=subprocess.check_output([sys.executable,str(ROOT/'새게임5/표준운영.py'),'generate-outcomes','--state',str(state),'--input',str(source)],text=True)
   got=json.loads(out);self.assertEqual(got['choices'][0]['effects_by_grade']['초성공'][0]['value'],'0.97')
   self.assertEqual(state.read_bytes(),before)

 def test_draft_wrapper_generated_tables_reach_existing_publish_validation(self):
  from test_event_drafts import EventDrafts
  fixture=EventDrafts();fixture.setUp()
  # 현행 2·3번 성장 배정을 보존하고, 운영비 개선은 허용된 1번 핵심 효과로 생성한다.
  from test_standard_runtime import reviews
  state=e.dependency('인물분야').activate(e.fresh_state('civil-draft'),{'player_text':'입력틀 검증'},fixture.api)
  state=e.plan_quarter(e.begin_quarter(state),reviews(state));fixture.sid=state['schedule'][0]['id']
  # 재정구조 개선의 기편성 v1 입력·정산 호환 검증. 신규 v2 추첨에서는 제외된다.
  state['schedule'][0].pop('choice_opportunity_version',None)
  registry=e.dependency('인물분야')
  fields=[fid for fid in registry.pool(state,'regional') if 'finance_rule' in registry.FIELDS[fid]['effect_types']]
  rows={k:{'eligible':k in ('growth','finance_rule'),'reason':'검증용 실행 가능성'} for k in fixture.g.OPPORTUNITY['weights']}
  rows['finance_rule'].update(target='civil_multiplier',field_ids=fields)
  with patch.object(fixture.g.random,'Random') as rng:
   rng.return_value.randrange.side_effect=[fixture.g.OPPORTUNITY['weights']['growth'],0]
   rng.return_value.choice.side_effect=lambda values:values[0]
   fixture.s=fixture.g.draw_opportunity(state,{'slot_id':fixture.sid,'reviews':rows},fixture.api)
  from generation_concept_fixture import approve
  fixture.s=approve(fixture.s,fixture.sid,e,fixture.api)
  state=fixture.frozen()
  state=fixture.g.draw_responses(state,{'slot_id':fixture.sid},fixture.api)
  drafting=e.dependency('사건입력틀');draft=drafting.build(state,fixture.sid,fixture.api)
  body=draft['payload'];body.update(title='기존 업무 개선',difficulty='보통',type_reason='기존 절차 개선안의 비교',result_speech={g:'업무 추진 결과를 보고합니다.' for g in e.GRADES})
  slot=state['schedule'][0];node=slot['node_id']
  for index,c in enumerate(body['choices']):
   c.update(title='기존 업무 정비 '+str(index+1),speech='기존 담당자와 업무를 정비하겠습니다.',expected_effect='기존 업무의 정확성 개선',mode='immediate',cash_cost='0',reward_kind='무료즉시',extra_burden='1',burden_reason='기존 인력으로 정비')
   c['response']={'action':'기존 업무 조정 '+str(index+1),'burden':'담당자 협의 시간','observable_result':'업무 기록 확인'}
   c['basis']['fields']=[['행정','민심'],['행정','재정'],['교육','기술']][index]
   c['effect_review'].update(primary='finance_rule' if index==0 else 'growth',direct_result='기존 업무 개선',reason='업무 순서 정비',nonduplication='각 담당 업무 개선에 한정')
   c['component_spec'].update(success_name='업무 정비 경험',failure_name='업무 정비 혼선')
   if index==0:c['outcome_profile']={'type':'civil_operating_cost','version':1}
   else:c['growth_targets'][0]['reason']='사전 배정한 국정 분야의 직접 업무 개선'
  before=copy.deepcopy(state)
  prepared=drafting.unwrap(state,draft,'publish',fixture.api)
  self.assertEqual(prepared['choices'][0]['effects_by_grade']['성공'][0]['value'],'0.99')
  # check-event-draft와 같은 사본 검수 경로. 실제 원장은 바뀌지 않는다.
  original_dependency=e.dependency;outcomes=original_dependency('표준성과표')
  dependency=lambda name:outcomes if name=='표준성과표' else original_dependency(name)
  with patch.object(e,'dependency',side_effect=dependency),patch.object(outcomes,'expand',wraps=outcomes.expand) as expand:
   result=e.publish_event(state,draft)
  self.assertEqual(expand.call_count,1)
  self.assertEqual(state,before)
  self.assertEqual(result['events'][body['id']]['choices'][0]['civil_savings_version'],2)
  with patch.object(e,'dependency',side_effect=dependency),patch.object(outcomes,'expand',wraps=outcomes.expand) as expand:
   batch=e.dependency('단계일괄처리').run(state,{'command':'publish','expected_revision':state['revision'],'items':[draft]},fixture.api)
  self.assertEqual(expand.call_count,1);self.assertEqual(batch,result)
  bad=copy.deepcopy(draft);bad['payload']['choices'][1]['proposer_id']='changed'
  with self.assertRaisesRegex(ValueError,'자동 입력'):e.publish_event(state,bad)
  bad=copy.deepcopy(draft);bad['payload']['choices'][0]['outcome_profile']['version']=99
  with self.assertRaisesRegex(ValueError,'성과표 버전'):e.publish_event(state,bad)
  self.assertEqual(state,before)
