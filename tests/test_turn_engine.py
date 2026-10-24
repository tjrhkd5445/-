import copy,json,sys,tempfile,unittest
from concurrent.futures import ThreadPoolExecutor
from pathlib import Path
from unittest.mock import patch
sys.path.insert(0,str(Path(__file__).resolve().parents[1]/'outputs'))
from 게임자료 import load,save,digest
from 턴처리 import TurnProcessor
from 턴공통 import Draws
from war_fixture import stage as war_stage
from game_fixture import baseline_state

class TurnEngine(unittest.TestCase):
    def setUp(self):
        self.tmp=tempfile.TemporaryDirectory();self.root=Path(self.tmp.name)
        (self.root/'현재 사용 폴더').mkdir();self.actual_before=digest(load());self.base=baseline_state()
        save(self.base,self.root/'현재 사용 폴더'/'판정기준.json');self.t=TurnProcessor(self.root)
    def tearDown(self):
        self.assertEqual(digest(load()),self.actual_before);self.tmp.cleanup()
    def start(self):
        with patch('턴처리.secrets.token_hex',return_value='시험용 고정 시드'):return self.t.start()
    def events(self,fields=None):
        s=self.t.load();turn=s['period']['turn'];fields=fields or s['runtime']['work_items']['required_fields'];out=[]
        names=['정유진','윤태희','김서령'];people={p['name']:p for p in s['portraits']}
        for field in fields:
            if field=='중':names=[next(p['name'] for p in s['portraits'] if p.get('office')=='중추원 의장'),'윤태희','김서령']
            else:names=['정유진','윤태희','김서령']
            choices=[]
            for i,name in enumerate(names,1):
                party=people[name]['faction'];title=f'정책안{i}'
                choices.append({'proposer':name+' '+people[name]['office_display'],'proposer_name':name,'title':title,'mode':'즉시','difficulty':'보통·DC11','opposition':'비대항','speech':'폐하, 이 정책을 제안합니다.','numeric_effect':'교육 상승/하락','basis':'교육·민심 / '+party,
                                'bonus_basis':{'national_fields':['교육','민심'],'political_faction':party},'reward_kind':'immediate_free','dc':11,'effect_plan':{'stage':'immediate','targets':[{'domain':'national','target':'교육'}]}})
            out.append({'id':f't{turn}-{field}','field':field,'event_kind':'general','title':f'시험 정책 {turn}-{field}','speech':'폐하, 정책을 보고합니다.','reporter':names[0],'interaction_type':'nonopposed','user_type_override':True,'user_instruction':'시험용 원장에서 비대항 유형 명시','choices':choices})
        return out
    def publish(self,events=None):
        return self.t.prepare({'turn':self.t.load()['period']['turn'],'events':events or self.events(),'cash_reward_considered':True,'history_assessment':'이미 개입한 만주 등과의 충돌 검토는 시험 범위에서 별도 처리'})
    def actions(self,events=None):
        return [{'event_id':e['id'],'choice':1,'named_bonuses':[],'bonus_review':[]} for e in (events or self.t.load()['current_events'])]
    def batch(self,actions):
        self.t.prepare({'turn':self.t.load()['period']['turn'],'actions':actions});self.t.compute();return self.t.commit()
    def war_project(self,event):
        s=self.t.load();ident='시험-전쟁프로젝트'
        s['projects'].append({'id':ident,'name':'시험 전쟁','field':'전','project_type':'war_campaign','status':'진행 중','enemy':'일본','airfields':[],'fixed_enemy_bonus_review':[],'stages':[war_stage(i,str(i)) for i in range(1,6)],'completed_stages':[]})
        event['stage_number']=1
        for c in event['choices']:c['effect_plan']['war_project_id']=ident
        self.t.save(s)

    def test_full_start_prepare_compute_commit_and_replay(self):
        start=self.start();s=self.t.load();self.assertEqual(s['period']['turn'],247);self.assertEqual(s['last_completed_turn'],246)
        self.assertEqual(start['automatic_count'],1);self.assertFalse(any(p['id'].startswith('longer-range') for p in s['projects']))
        before=digest(s);self.t.start();self.assertEqual(digest(self.t.load()),before)
        self.publish();actions=self.actions();self.t.prepare({'turn':247,'actions':actions});preview=self.t.compute()
        with patch('턴처리.evaluate_case',side_effect=AssertionError('중복 계산 금지')):self.assertEqual(self.t.compute(),preview)
        result=self.t.commit({'speeches':{actions[0]['event_id']:'폐하, 확정된 결과를 보고합니다.'}})
        self.assertTrue(result['turn_complete']);s=self.t.load();self.assertEqual(s['last_completed_turn'],247)
        self.assertEqual(len(s['ledger']['turn247']['judgments']),5);self.assertEqual(len(s['ledger']['turn247']['events']),5)
        before=digest(s);self.t.commit();self.t.prepare({'turn':247,'actions':actions});self.assertEqual(digest(self.t.load()),before)
        report=self.t.report();self.assertIn('247턴 결과',report);self.assertIn('우리 D20',report);self.assertIn('/ DC 11',report);self.assertNotIn('상대 D10',report)
    def test_used_capacity_change_blocks_stale_commit_and_reuses_roll(self):
        self.start();self.publish();actions=self.actions()[:1]
        name=self.t.load()['explicit_bonuses'][0]['keyword']
        actions[0].update(named_bonuses=[name],bonus_review=[{'keyword':name,'apply':True,'reason':'시험용 관련성 확인'}])
        self.t.prepare({'turn':247,'actions':actions});first=self.t.compute()
        s=self.t.load();s['explicit_bonuses'][0]['bonus']+=1;self.t.save(s)
        with self.assertRaises(ValueError):self.t.commit()
        self.t.prepare({'turn':247,'actions':actions,'revalidate':True,'assessment':'저장점수 변경 확인·적용 판단 유지'})
        second=self.t.compute()
        self.assertEqual(first['rolls'],second['rolls'])
        self.assertEqual(first['judgments'][0]['player_final']+1,second['judgments'][0]['player_final'])

    def test_partial_commit_and_sovereign_limit(self):
        self.start();self.publish();actions=self.actions();actions[0]['sovereign']=True
        self.batch(actions[:2]);self.assertEqual(len(self.t.load()['current_events']),3)
        report=self.t.report();self.assertNotIn(actions[2]['event_id'],report)
        bad=copy.deepcopy(actions[2:]);bad[0]['sovereign']=True
        with self.assertRaises(ValueError):self.t.prepare({'turn':247,'actions':bad})
        self.batch(actions[2:]);self.assertEqual(self.t.load()['last_completed_turn'],247)
    def test_stale_preview_and_failed_compute_do_not_apply_changes(self):
        self.start();events=self.events();events[0]['choices'][0]['effect_plan']['cash_cost']=10000
        self.publish(events);actions=self.actions()[:1];self.t.prepare({'turn':247,'actions':actions});before=digest(self.t.load())
        with self.assertRaises(ValueError):self.t.compute()
        self.assertEqual(digest(self.t.load()),before)
        # 재원 허용만 바꿔도 고정 시드의 판정 주사위는 그대로다.
        actions[0]['debt_authorized']=True;self.t.prepare({'turn':247,'actions':actions});self.t.compute()
        s=self.t.load();s['national']['현금']+=1;self.t.save(s)
        with self.assertRaises(ValueError):self.t.commit()
    def test_policy_defeat_both_effects_and_individual_opponents(self):
        self.start();events=self.events();e=next(e for e in events if e['field']=='정');e['interaction_type']='policy_competition'
        for c in e['choices']:c['opposition']='개별대항'
        e['choices'][1]['effect_plan']['targets'][0]['target']='민심'
        self.publish(events);self.t.prepare({'turn':247,'actions':[a for a in self.actions() if a['event_id']==e['id']]})
        before=self.t.load()
        def forced(draws,key,sides):return min(10,sides) if ':opponent:' in key else 1
        with patch('턴공통.Draws.roll',forced):preview=self.t.compute()
        j=preview['judgments'][0];self.assertEqual(j['grade'],'대실패');self.assertEqual(j['adopted_choice'],2)
        self.assertTrue(j['player_loss_applied']);self.assertEqual(len(j['opponents']),2)
        self.t.commit();s=self.t.load()
        self.assertAlmostEqual(s['score_change_carry']['national']['교육'],before['score_change_carry']['national']['교육']-.5)
        self.assertAlmostEqual(s['score_change_carry']['national']['민심'],before['score_change_carry']['national']['민심']+.25)
        report=self.t.report();self.assertIn('윤태희 기본 보정',report);self.assertIn('김서령 기본 보정',report)
    def test_run_to_next_annual_settlement_and_formations(self):
        for turn in [247,248,249,250]:
            self.start();self.publish();self.batch(self.actions())
            self.assertEqual(self.t.load()['last_completed_turn'],turn)
        s=self.t.load();rows=s['ledger']['turn250']['automatic'];production=[r for r in rows if r['kind']=='production']
        self.assertEqual(len(production),1);self.assertEqual(s['production']['next_settlement'],'1933년2분기');self.assertTrue(s['production']['paid'])
        self.assertEqual(s['national']['현금'],4)
        m=s['military_inventory_report'];self.assertGreater(m['ground_equipment']['표준전차'],360)
        self.assertEqual(m['formations']['fighter']['assigned_equipment']+m['formations']['fighter']['unassigned_equipment'],m['aircraft']['전투기'])
        for p in s['projects']:
            if p['project_type']=='recurring_production':
                from 상시생산 import project_view
                self.assertEqual(project_view(s,p)['due'],s['production']['next_settlement'])
                self.assertNotIn('annual_cycle',p)
        report=self.t.report(start_report=True);self.assertEqual(report.count('| 보고자 | 정기정산 |'),1)
    def test_no_other_md_access_or_write(self):
        read=Path.read_text;write=Path.write_text
        def check(path):
            if path.suffix=='.md' and path.name not in ['점수표.md','보정치.md']:raise AssertionError('금지 MD 접근: '+str(path))
        def guarded_read(path,*a,**k):check(path);return read(path,*a,**k)
        def guarded_write(path,*a,**k):check(path);return write(path,*a,**k)
        with patch.object(Path,'read_text',guarded_read),patch.object(Path,'write_text',guarded_write):
            self.start();self.publish();self.batch(self.actions());self.t.report();self.t.report(start_report=True)
    def test_missing_fields_and_country_scope_rejected_before_roll(self):
        self.start()
        with self.assertRaises(ValueError):self.publish(self.events()[:-1])
        e=self.events();e[0]['choices'][0]['bonus_basis'].update(cooperating_countries=['영국','영국'],cooperating_country_count=2)
        with self.assertRaises(ValueError):self.publish(e)
    def test_parallel_commit_is_once(self):
        self.start();self.publish();self.t.prepare({'turn':247,'actions':self.actions()});self.t.compute()
        with ThreadPoolExecutor(max_workers=2) as pool:results=list(pool.map(lambda _:self.t.commit(),range(2)))
        self.assertEqual(sum(r['status']=='저장 완료' for r in results),1)
        self.assertEqual(len(self.t.load()['ledger']['turn247']['judgments']),5)
    def test_failed_start_keeps_seed_and_old_period(self):
        seen=[]
        def fail(s,draws):seen.append(draws.roll('고정키',20));raise ValueError('정산 중단 시험')
        with patch('턴처리.automatic_settlements',fail):
            for _ in range(2):
                with self.assertRaises(ValueError):self.start()
        self.assertEqual(seen[0],seen[1]);self.assertEqual(self.t.load()['period']['turn'],246)
    def test_actual_opposition_and_war_bonus_paths(self):
        self.start();events=self.events();e=events[-1];e['interaction_type']='actual_opposition'
        e['actual_opponent']={'name':'일본 상대기관','country':'일본','action':'거래를 중단한다','failure_effect':'교육 손실','bonuses':'일본 교육·민심 / 친일파','bonus_basis':{'national_country':'일본','national_fields':['교육','민심'],'political_faction':'친일파'}}
        for c in e['choices']:c.update(opposition='실제대항',stance='avoid')
        self.publish(events);self.t.prepare({'turn':247,'actions':[self.actions()[-1]]});j=self.t.compute()['judgments'][0]
        self.assertEqual(j['die_sides'],10);self.assertEqual(len(j['opponents']),1);self.assertNotIn('dc',j)
        self.t.commit()
    def test_project_start_and_completion_common_path(self):
        self.start();events=self.events();c=events[-1]['choices'][0]
        spec={'id':'test-new-project','name':'시험 장기사업','field':'군','objective':'공통 장기사업 시험','completion_condition':'정기 완료검증','completion_base_dc':11,
              'cash':{'min':2,'base':3,'max':4},'schedule':{'min':2,'base':3,'max':5},'completion_effect_plan':{'targets':[{'domain':'national','target':'교육'}]}}
        c['mode']='장기';c['dc']=7;c['difficulty']='매우 쉬움·DC7';c['effect_plan']={'stage':'project_start','project_spec':spec};self.publish(events)
        action=self.actions()[-1];action['reserve_authorized']=True;self.batch([action]);self.batch(self.actions())
        p=next(p for p in self.t.load()['projects'] if p['id']=='test-new-project');self.assertEqual(p['due'],'1932년1분기');self.assertEqual(p['duration'],2)
        self.start();self.publish();self.batch(self.actions());self.start()
        self.assertFalse(any(p['id']=='test-new-project' for p in self.t.load()['projects']))
        report=self.t.report(start_report=True);self.assertIn('시험 장기사업',report);self.assertIn('완료 결과 보고',report)
    def test_history_and_duplicate_field_guards(self):
        self.start();events=self.events()
        with self.assertRaises(ValueError):self.t.prepare({'turn':247,'events':events})
        events.append(copy.deepcopy(events[0]));events[-1]['id']='중복분야'
        with self.assertRaises(ValueError):self.publish(events)
    def test_war_uses_only_national_and_named_bonuses(self):
        self.start();s=self.t.load();s['peace_state']['status']='전쟁 중';self.t.save(s)
        events=self.events();e=events[3];e.update(event_kind='war',interaction_type='actual_opposition');self.war_project(e)
        e['actual_opponent']={'name':'일본군','country':'일본','action':'전선을 방어한다','failure_effect':'진출 저지','bonuses':'일본 육군·공군','bonus_basis':{'national_country':'일본','national_fields':['육군','공군'],'political_faction':'친일파'}}
        for c in e['choices']:
            c['opposition']='실제대항';c['bonus_basis']['national_fields']=['육군','공군'];c['bonus_basis']['cooperating_country']='영국'
        self.publish(events);self.t.prepare({'turn':247,'actions':[self.actions()[3]]})
        j=self.t.compute()['judgments'][0]
        self.assertEqual(j['player_basic_bonuses'],{})
        self.assertEqual(j['opponent_basic_bonuses'],{})
    def test_war_budget_and_difficulty_are_applied(self):
        self.start();s=self.t.load();s['peace_state']['status']='전쟁 중';s['national']['현금']=20;self.t.save(s)
        events=self.events();e=events[3];e.update(event_kind='war',interaction_type='actual_opposition');self.war_project(e)
        e['actual_opponent']={'name':'일본군','country':'일본','action':'방어','failure_effect':'진출 저지','bonuses':'육군·공군','bonus_basis':{'national_country':'일본','national_fields':['육군','공군']}}
        for c in e['choices']:c['opposition']='실제대항'
        e['choices'][0].update(difficulty_adjustment=-2,difficulty_reason='공개된 보급 차질',difficulty_category='supply')
        self.publish(events);a=self.actions()[3];a['extra_cash']=2
        self.t.prepare({'turn':247,'actions':[a]});j=self.t.compute()['judgments'][0]
        self.assertEqual(j['difficulty_adjustment'],-2)
        self.assertEqual(j['player_final'],j['player_die']+sum(j['player_basic_bonuses'].values())+j['operation_modifier']['total'])
        self.assertEqual(j['cash_change']['before']-j['cash_change']['after'],2)
    def test_player_war_plan_registration_and_victory_queue(self):
        from 전쟁계획 import complete_stages
        self.start();self.publish()
        self.t.declare_war({'enemy':'일본','final_goal':'시험 최종 목표'})
        payload={'campaign_id':'war-247','final_goal':'시험 최종 목표','critical_objectives':['베이징','청두'],'route':['베이징','청두'],'user_instruction':'대신들과 협의한 확정 단계표','stages':[war_stage(1,'베이징 점령',['베이징']),war_stage(2,'청두 점령',['청두'])]}
        bad=copy.deepcopy(payload);bad['stages'][1]['number']=3
        with self.assertRaises(ValueError):self.t.register_war_plan(bad)
        registered=self.t.register_war_plan(payload);s=self.t.load();ident=registered['project_id']
        complete_stages(s,ident,[1]);self.assertEqual(s['peace_state']['status'],'전쟁 중');self.assertFalse(any(x.get('war_project_id')==ident for x in s['scheduled_events']))
        complete_stages(s,ident,[2]);complete_stages(s,ident,[2])
        queued=[x for x in s['scheduled_events'] if x.get('war_project_id')==ident]
        self.assertEqual(len(queued),1);self.assertEqual(queued[0]['turn'],248)
        self.assertEqual(queued[0]['topics'],['점령지','포로','배상금'])
        self.assertEqual(next(p for p in s['projects'] if p['id']==ident)['status'],'승리')
    def test_combat_success_completes_registered_war_project(self):
        from 전쟁계획 import declare,register_plan
        from 턴공통 import evaluate_case
        self.start();s=self.t.load();declare(s,{'enemy':'일본','final_goal':'시험 점령'})
        p=register_plan(s,{'campaign_id':'war-247','final_goal':'시험 점령','critical_objectives':['목표도시'],'route':['목표도시'],'user_instruction':'확정 단계표','stages':[war_stage(1,'목표도시 점령',['목표도시'])]})
        e=self.events(['전'])[0];e.update(event_kind='war',interaction_type='actual_opposition',stage_number=1)
        e['actual_opponent']={'name':'일본군','bonus_basis':{'national_country':'일본','national_fields':['육군','공군']}}
        e['choices'][0]['effect_plan'].update(war_project_id=p['id'],completed_war_stages=[1])
        class Fixed:
            def roll(self,key,sides):return sides if key.endswith(':player') else 1
        national_before=copy.deepcopy(s['national']);factions_before=copy.deepcopy(s['factions'])
        result,j=evaluate_case(s,e,{'event_id':e['id'],'choice':1,'named_bonuses':[],'bonus_review':[]},Fixed())
        self.assertIn(j['grade'],['성공','대성공'])
        self.assertEqual(result['national'],national_before)
        self.assertEqual(result['factions'],factions_before)
        self.assertEqual(j['changes'][0]['target'],'전쟁 단계')
        self.assertEqual(result['peace_state']['status'],'전투 종료·강화협상 대기')
        self.assertEqual(result['scheduled_events'][-1]['turn'],248)

    def test_peace_event_is_actual_opposition_with_locked_winner(self):
        from 턴공통 import validate_events
        self.start();s=self.t.load();e=self.events(['외'])[0]
        s['scheduled_events'].append({'id':e['id'],'war_result_locked':True,'war_project_id':'전쟁시험','peace_winner':'enemy','demanding_side':'enemy','topics':['점령지','포로','배상금']})
        e.update(event_kind='special',interaction_type='actual_opposition',war_project_id='전쟁시험',peace_winner='enemy',demanding_side='enemy',negotiation_topics=['점령지','포로','배상금'])
        e['actual_opponent']={'name':'일본 대표','country':'일본','action':'강화조건 요구','failure_effect':'상대 강화조건 수용','bonuses':'일본 외교·민심','bonus_basis':{'national_country':'일본','national_fields':['외교','민심'],'political_faction':'친일파'}}
        for c in e['choices']:c['opposition']='실제대항'
        validate_events(s,[e])
        bad=copy.deepcopy(e);bad['demanding_side']='player'
        with self.assertRaises(ValueError):validate_events(s,[bad])
        bad=copy.deepcopy(e);bad['negotiation_topics']=['배상금']
        with self.assertRaises(ValueError):validate_events(s,[bad])
        bad=copy.deepcopy(e);bad['interaction_type']='policy_competition'
        with self.assertRaises(ValueError):validate_events(s,[bad])

    def test_unregistered_plan_does_not_force_policy_event(self):
        self.start();self.publish();self.t.declare_war({'enemy':'일본','final_goal':'시험 최종 목표'})
        self.batch(self.actions());self.assertEqual(self.t.load()['last_completed_turn'],247)
        self.t.start();self.assertEqual(self.t.load()['period']['turn'],248)

    def test_preselected_type_cannot_be_silently_changed(self):
        self.start();events=self.events();planned=self.t.load()['runtime']['work_items']['event_types'][events[0]['field']]
        events[0].pop('user_type_override');events[0].pop('user_instruction')
        events[0]['interaction_type']='actual_opposition' if planned=='policy_competition' else 'policy_competition'
        with self.assertRaises(ValueError):self.publish(events)

if __name__=='__main__':unittest.main()

class StorageDependencies(unittest.TestCase):
    def test_used_bonus_only_and_no_portrait_dependency(self):
        from 턴공통 import state_fingerprint
        s=load();name=s['explicit_bonuses'][0]['keyword'];actions=[{'named_bonuses':[name]}]
        before=state_fingerprint(s,actions);changed=copy.deepcopy(s)
        changed['explicit_bonuses'][0]['bonus']+=1
        self.assertNotEqual(before,state_fingerprint(changed,actions))
        changed=copy.deepcopy(s);changed['explicit_bonuses'][0]['components'].append('검증용 구성')
        changed['portraits'][0]['report_thumbnail']='검증용.png'
        self.assertEqual(before,state_fingerprint(changed,actions))
        unused=next(x for x in changed['explicit_bonuses'] if x['keyword']!=name and x['keyword'] not in str(s['projects']))
        unused['bonus']+=1
        self.assertEqual(before,state_fingerprint(changed,actions))
    def test_production_views_follow_single_source(self):
        from 상시생산 import project_view,apply_capacity_upgrade
        s=load();p=next(x for x in s['projects'] if x['project_type']=='recurring_production')
        apply_capacity_upgrade(s,150,True);s['production']['next_settlement']='검증일'
        self.assertIn('150%',project_view(s,p)['phase'])
        self.assertEqual(project_view(s,p)['due'],'검증일')
        self.assertNotIn('production_capacity_percent',p)
    def test_rule_references_resolve(self):
        s=load()
        for paths in s['rules']['canonical_rule_sources'].values():
            for path in paths:
                item=s
                for key in path.split('.'):item=item[key]
                self.assertIsNotNone(item)
