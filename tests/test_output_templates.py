import copy,sys,unittest
from pathlib import Path
sys.path.insert(0,str(Path(__file__).resolve().parents[1]/'outputs'))
from 게임자료 import load,digest
from 출력틀 import fill
from 보고출력 import render_events,render_completion,render_start,render_periodic

class OutputTemplates(unittest.TestCase):
    def setUp(self):
        self.s=load();self.name=self.s['portraits'][0]['name']
    def event(self):
        c={'proposer_name':self.name,'title':'제안','speech':'폐하, 제안합니다.','bonus_basis':{'national_fields':['교육','민심'],'political_faction':self.s['portraits'][0]['faction']},'reward_kind':'immediate_free','dc':11,'effect_plan':{'targets':[{'target':'교육'}]}}
        return {'reporter':self.name,'title':'사건','speech':'폐하, 보고드립니다.','interaction_type':'nonopposed','choices':[copy.deepcopy(c) for _ in range(3)]}
    def test_choices_under_report_in_fixed_order(self):
        before=digest(self.s);report=render_events(self.s,[self.event()])
        self.assertIn('| 보고자 | 보고 및 선택지 |',report)
        self.assertLess(report.index('보고드립니다'),report.index('1. '+self.name))
        self.assertLess(report.index('[즉시'),report.index('제안합니다'))
        self.assertIn('3. '+self.name,report);self.assertNotIn('자유명령',report)
        self.assertEqual(digest(self.s),before)
        from 선택지표시 import validate_choice_heading
        p=self.s['portraits'][0]
        heading='**1. '+self.name+' '+p['office_display']+' — 제안**<br>'
        self.assertIn(heading,report)
        validate_choice_heading(self.s,self.event()['choices'][0],1,heading)
        with self.assertRaises(ValueError):
            validate_choice_heading(self.s,self.event()['choices'][0],1,'**1. '+self.name+' — 제안**<br>')
    def test_missing_fields_not_filled_with_invention(self):
        e=self.event();del e['choices'][0]['bonus_basis']
        with self.assertRaises(KeyError):render_events(self.s,[e])
        with self.assertRaises(KeyError):fill('notice',title='안내')
    def test_reporter_first_choice_enforced_at_input_and_output_from_251(self):
        from 턴공통 import validate_events
        e=self.event();e.update(id='reporter-first-choice-test',field='정')
        self.s['period']['turn']=251
        validate_events(self.s,[e]);render_events(self.s,[e])
        e['reporter']=next(p['name'] for p in self.s['portraits'] if p['name']!=self.name)
        before=digest(self.s);event_before=digest(e)
        for check in (validate_events,render_events):
            with self.subTest(check=check.__name__):
                with self.assertRaisesRegex(ValueError,'1번 선택지 제안자는 보고자와 같아야'):
                    check(self.s,[e])
        self.assertEqual(digest(self.s),before);self.assertEqual(digest(e),event_before)

    def test_current_250_choices_remain_usable_without_rewriting(self):
        from 턴공통 import validate_events
        e=self.event();e.update(id='reporter-first-choice-test',field='정')
        e['reporter']=next(p['name'] for p in self.s['portraits'] if p['name']!=self.name)
        self.s['period']['turn']=250
        before=digest(self.s);event_before=digest(e)
        validate_events(self.s,[e]);render_events(self.s,[e])
        self.assertEqual(digest(self.s),before);self.assertEqual(digest(e),event_before)

    def test_reporter_first_choice_uses_configured_effective_turn(self):
        from 선택지표시 import validate_reporter_first_choice
        e=self.event();e['reporter']='다른 보고자'
        self.s['rules']['reporter_first_choice']['effective_from_turn']=252
        self.s['period']['turn']=251
        validate_reporter_first_choice(self.s,e)
        self.s['period']['turn']=252
        with self.assertRaisesRegex(ValueError,'1번 선택지 제안자는 보고자와 같아야'):
            validate_reporter_first_choice(self.s,e)
    def test_expected_effect_is_single_line_and_only_applicable(self):
        from 선택지표시 import choice_display
        e=self.event();c=e['choices'][0];view=choice_display(self.s,e,c)
        self.assertEqual(view['expected_effect'],'교육 증가(실패 시 감소) / 현금 0 소모')
        self.assertNotIn('태도',view['expected_effect']);self.assertNotIn('파벌',view['expected_effect'])
        c['difficulty']='잘못된 중복 문구';c['basis']='잘못된 중복 문구'
        report=render_events(self.s,[e]);self.assertNotIn('잘못된 중복 문구',report)
        self.assertEqual(report.count('**예상효과:**'),3)
        self.assertNotIn('수치효과',report)
    def test_foreign_attitude_and_achievement_follow_actual_plan(self):
        from 선택지표시 import expected_effect
        e=self.event();e['interaction_type']='actual_opposition';e['actual_opponent']={'country':'영국','bonus_basis':{'political_faction':'친미파'}}
        c=e['choices'][0];c['stance']='negotiate';c['effect_plan']['state_updates']=[{'path':'peace_state.test','value':True,'achievement':'협정 체결'}]
        result=expected_effect(self.s,e,c)
        self.assertIn('영국 태도 +1',result);self.assertIn('협정 체결 달성',result)
        c['stance']='avoid';self.assertNotIn('태도',expected_effect(self.s,e,c))

    def test_faction_effect_displays_transfer_pair(self):
        from 선택지표시 import expected_effect
        e=self.event();e['interaction_type']='policy_competition'
        e['choices'][0]['bonus_basis']['political_faction']='친미파'
        for c in e['choices'][1:]:c['bonus_basis']['political_faction']='친중파'
        result=expected_effect(self.s,e,e['choices'][0])
        self.assertIn('친미파↔친중파',result)
        self.assertNotIn('친미파 증가',result)
        for c in e['choices']:c['bonus_basis']['political_faction']='친미파'
        self.assertNotIn('↔',expected_effect(self.s,e,e['choices'][0]))

    def test_actual_opponent_name_does_not_conflict_with_template_name(self):
        result=fill('actual_opponent',name='상대 기관',action='요구',failure_effect='상대 요구 수용',bonuses='외교·민심',bonus_values='+7 +8',bonus_total='+15점')
        self.assertIn('상대 기관',result)

    def test_actual_opponent_total_uses_calculation_not_saved_prose(self):
        from 선택지표시 import actual_opponent_bonus
        from 판정지원 import mechanical_basis
        e=self.event();e['interaction_type']='actual_opposition'
        e['actual_opponent']={'name':'상대 기관','action':'조건 수용 요구','failure_effect':'조건 양보','bonuses':'오래된 문구 +999','bonus_basis':{'national_fields':['외교','민심'],'political_faction':'보수당'}}
        before=digest(self.s);summary=actual_opponent_bonus(self.s,e)
        self.assertEqual(summary['total'],sum(mechanical_basis(self.s,e['actual_opponent']['bonus_basis'],e).values()))
        report=render_events(self.s,[e])
        self.assertIn(summary['total_text'],report);self.assertIn('상대 보정 기준',report)
        self.assertNotIn('오래된 문구',report);self.assertEqual(digest(self.s),before)
        self.assertLess(report.index('보고드립니다'),report.index('실제 상대:'))
        self.assertLess(report.index('실제 상대:'),report.index('1. '+self.name))
        self.assertNotIn('조건 수용 요구',report)
        self.assertIn(summary['values_text'],report)
        self.assertNotIn('행동:',report)

    def test_standard_result_keeps_reporter_speech_and_scores(self):
        from 보고출력 import render_results
        s=copy.deepcopy(self.s);name=self.name
        s['ledger']['turn999']={'judgments':[{'id':'표준보고','field':'정','choice':1,'grade':'성공','reporter':name,'speech':'폐하, 채택되었습니다.','player_die':4,'player_bonus_sum':16,'player_final':20,'player_basic_bonuses':{'교육':4,'민심':5,'보수당':2},'opponent_die':1,'opponent_bonus_sum':12,'opponent_final':13,'opponent_basic_bonuses':{'육군':4,'교육':4,'친미파':4},'excluded_bonuses':[],'changes':[{'target':'교육','before':347,'after':348}]}]}
        before=digest(s);report=render_results(s,turn=999)
        self.assertIn(name,report);self.assertIn('폐하, 채택되었습니다.',report)
        self.assertIn('347→348',report);self.assertIn('초상화',report)
        self.assertEqual(digest(s),before)

    def test_detailed_comparison_explains_stored_grade(self):
        from 보고출력 import comparison_line
        j={'player_die':4,'player_bonus_sum':16,'player_final':20,'opponent_die':1,'opponent_bonus_sum':12,'opponent_final':13,'grade':'대성공'}
        self.assertEqual(comparison_line(j),'우리 D10 4+보정16=20 / 상대 D10 1+보정12=13 · 차이+7 → 대성공')
        j.update(player_final=19,difficulty_adjustment=-1)
        self.assertIn('난이도-1=19',comparison_line(j))

    def test_standard_result_layout_rejects_omitted_or_reordered_blocks(self):
        from 보고출력 import validate_result_layout
        valid='우리 D10 4+보정16=20 · 차이+7 → 대성공<br>**우리 기본 보정**<br>**빠진 명시 보정**<br>**수치·상태 결과**'
        validate_result_layout(valid)
        with self.assertRaises(ValueError):validate_result_layout(valid.replace('**우리 기본 보정**',''))
        with self.assertRaises(ValueError):validate_result_layout('**수치·상태 결과**'+valid.replace('**수치·상태 결과**',''))
    def test_only_one_standard_result_template_remains(self):
        from 출력틀 import TEMPLATES
        self.assertIn('result',TEMPLATES);self.assertNotIn('result_compact',TEMPLATES)

    def test_completion_portrait_and_read_only(self):
        before=digest(self.s)
        r={'reporter':self.name,'project':'시험사업','grade':'성공','speech':'폐하, 완료했습니다.','judgment':'우리 D20 12 · 최종값 17','status':'완료','changes':'기술 410→411'}
        report=render_completion(self.s,r)
        self.assertIn('완료 결과 보고',report);self.assertIn(self.name,report)
        self.assertIn('기술 410→411',report);self.assertEqual(digest(self.s),before)
    def test_optional_blocks_and_compact_periodic(self):
        s=copy.deepcopy(self.s);s['projects']=[];s['current_events']=[]
        report=render_start(s)
        self.assertNotIn('| 사업 |',report);self.assertNotIn('정기정산',report)
        records=[{'kind':'production','reporter':self.name,'speech':'폐하, 장비를 인수했습니다.','quantities':'전차 3대 · 전투기 2대','changes':'육군 311→312'}, {'kind':'foreign_growth','reporter':self.name,'speech':'폐하, 외국이 성장했습니다.'}]
        report=render_periodic(s,records)
        self.assertEqual(report.count('| 보고자 | 정기정산 |'),1)
        self.assertIn('점수표에 반영했습니다.',report);self.assertNotIn('명시 보정',report)

if __name__=='__main__':unittest.main()
