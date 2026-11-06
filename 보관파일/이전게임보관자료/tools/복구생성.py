#!/usr/bin/env python3
"""163턴 원본과 대화의 확인된 근거로 246턴 복구본을 만든다.

한 번 실행한 복구본은 덮어쓰지 않는다. 임의 추정/추첨/이미지 생성 없음.
"""
import copy
import hashlib
import json
from pathlib import Path
from 복구근거 import NATIONAL, FACTIONS, ATTITUDES, CARRY, CAPACITIES, GRADES, DECISIONS, DELETED, RENAMES, ADDITIONS, UNRESOLVED, FOREIGN_SNAPSHOTS

ROOT = Path(__file__).resolve().parents[1]
OUT = ROOT / 'outputs'
ACTIVE = OUT / '현재 사용 폴더'
ARCHIVE = OUT / '보관 자료' / '163턴 원본'


def dump(path, value):
    path.parent.mkdir(parents=True, exist_ok=True)
    path.write_text(json.dumps(value, ensure_ascii=False, indent=2) + '\n', encoding='utf-8')


def rules():
    result = {key: value for key, value, source in DECISIONS}
    result.update({
        'language': 'ko', 'choice_count': 3, 'cadence': {'turn':'1분기','foreign_growth':1,'income_production_training':2,'council':3,'overseas':4},
        'difficulty': {'매우 쉬움':7,'쉬움':9,'보통':11,'다소 어려움':13,'어려움':15,'매우 어려움':17,'극한':19},
        'opposed_difficulty': {'매우 쉬움':2,'쉬움':1,'보통':0,'다소 어려움':-1,'어려움':-2,'매우 어려움':-3,'극한':-4},
        'opposed_grade_thresholds': {'effective_from_turn':215,'great':4,'super':8,'tie_success':True},
        'capacity_bonus_system': {'compression':{'enabled':True,'effective_from_turn':243,'component_bands':{'1~2':1,'3~4':2,'5이상':3},'event_cap':5},'component_recovery':'원구성 수 미확인. 확인된 유효값 보존, 구성목록에서 재계산 금지','expected_original_count':30},
        'event_parameter_defaults': {'profiles':{
            'existing':{'difficulty':'보통','type':'즉시','cash':{'min':0,'base':0,'max':0}},
            'paid_trial':{'difficulty':'보통','type':'즉시','cash':{'min':0,'base':1,'max':2}},
            'small_project':{'difficulty':'다소 어려움','type':'장기','cash':{'min':2,'base':3,'max':4},'schedule':{'min':2,'base':3,'max':5}},
            'integrated_project':{'difficulty':'다소 어려움','type':'장기','cash':{'min':3,'base':4,'max':6},'schedule':{'min':3,'base':4,'max':6}},
            'large_project':{'difficulty':'어려움','type':'장기','cash':{'min':5,'base':6,'max':8},'schedule':{'min':4,'base':6,'max':8}}},
            'difficulty_adjustment_limit':2,'verified_method':-1,'external_consent_required':1},
        'improvement13': {
            'national_dice':dict(zip(GRADES,[6,4,2,2,4,6])),
            'relation_dice':dict(zip(GRADES,[3,2,1,1,2,3])),
            'project_start_symmetric':{'version':15,'order':['schedule','cash'],'fixed_adjustments':dict(zip(GRADES,[2,1,0,0,1,2]))},
            'burden_reward_table':None,'long_completion_reward_table':None,
            'recovery_note':'기본 국정·관계 다이스는 확인됨. 부담별 확대표·장기 기간별 보상표는 원문 필요. 임의 D4/D6/D8 표로 대체하지 않음'},
        'additional_budget_bonus': {'enabled':True,'cash_per_bonus':1,'max_extra_cash_per_event':2,'max_bonus_per_event':2,'on_failure':'성패무관 지출','completion_reuse':False,'revenue_allowed':False},
        'foreign_actual_opposition_support': {'country_factions':{'미국':'친미파','영국':'친미파','프랑스':'친미파','소련':'친소파','독일':'친소파','오스만 제국':'친소파','중화민국':'보수당','일본':'친일파'}},
        'interest_group_retirement': {'effective_from_turn':215,'enabled':True},
        'actual_opposition_project_execution': {'effective_from_turn':244,'modes':['not_started','deferred','restricted','conditional','adjusted_start'],'failure_execution_required':True},
        'royal_public_offices': {'general_events_only':True,'parent':'국무회의','offices':{'홍예진':'노동생활정책위원장','이명희':'사회복지위원장','이명서':'문화예술위원장'},'new_experience_awards':False},
        'retention': {'years':10,'interval_turns':40,'last_cleanup':{'turn':245,'period':'1931Q1'},'next_cleanup':{'turn':285,'period':'1941Q1'},'preserve_previous_decade':True},
        'fixed_report_templates': {'columns':['보고자','보고 및 선택지'],'portrait_side':'left','choices_side':'right-below-speech','results':['대사','각 주사위·기본보정','빠진 명시보정 이름만','전→후 결과'],'hide':['효과 추첨식','감쇠·잔여식','보정 이유','자유명령 안내','동점우선·최종상대1회 문구']},
        'workflow_checkpoints': ['전체 사건 구성','사건 내용 검수','선택지 생성·검수','고정 보고 출력','보고 표시 검수'],
        'human_documents': {'active':['보정치.md','왕실.md','점수표.md'],'frozen':['설정집.md'],'static_reference':['규정집.md','보고틀.md','헌법.md','중추원.md','기본 통상조약 공통원칙.md'],'automatic_full_rewrite':False},
    })
    return result


def build_people(base):
    people = copy.deepcopy(base['portraits'])
    def faction(value):
        return {'수구파':'보수당','친중파':'보수당','친러파':'친소파','친일파':'친미파'}.get(value,value)
    explicit = {'조현주':'친미파','강인아':'친미파','최명희':'친미파','박진아':'친미파','김효진':'친미파','서복희':'보수당'}
    for person in people:
        name=person['name']
        person['faction']=explicit.get(name,faction(person.get('faction')))
        if name=='리원징':person['office']='주대한제국 중국공사'
        if name=='나탈리야 페트로브나 로마노바':person['office']='주대한제국 소련공사'
        if name=='최명희':person['office']='전 공정거래감독관'
        if name=='홍예진':
            person.update(office='노동생활정책위원장',faction='친미파',title='황후',trait='노동시간·임금·노사관계·근로자 주거와 생활 여건 담당')
        person['reporter_eligible']=True;person['proposer_eligible']=True
        if person.get('faction') is None:person['faction_status']='최신 국내지지파벌 미확인'
    foreign_links={'엘리너 H. 애덤스':'친미파','샬럿 H. 윌콕스':'친미파','에밀리 뒤부아':'친미파','나탈리야 페트로브나 로마노바':'친소파','클라라 폰 슈타인':'친소파','레일라 케말':'친소파','리원징':'보수당','사토 아야코':'친일파'}
    for person in people:
        if person['name'] in foreign_links:
            person['faction']=None;person['linked_domestic_faction']=foreign_links[person['name']]
    for name,office,trait,title in [
        ('이명희','사회복지위원장','아동·노인·장애인·저소득층의 복지 접근성과 구제 담당','황녀'),
        ('이명서','문화예술위원장','예술·박물관·문화유산·지역 문화활동 담당','황녀'),
        ('서하진','공군국장','교육·정비·비행안전을 중시하고 독립 예산과 지휘 책임을 요구',''),
        ('신유정','공정거래감독관','계약 심사·행정절차 중심','')]:
        person={'name':name,'office':office,'faction':'보수당' if name=='신유정' else '친미파','trait':trait,'reporter_eligible':True,'proposer_eligible':True,'title':title}
        if name=='신유정':person['report_thumbnail']='outputs/portraits/thumbs-180/34-fair-trade-supervisor-choi-myeonghui.png'
        else:person.update(report_thumbnail=None,portrait_status='사용자 첨부 대기·생성/대체 이미지 등록 안 함')
        people.append(person)
    for person in people:
        suffix=person.get('faction') or ('중앙지원 '+person['linked_domestic_faction'] if person.get('linked_domestic_faction') else '')
        person['office_display']='·'.join(x for x in [person.get('title'),person['office'],suffix] if x)
    return people


def build_projects():
    projects=[]
    for ident,name,field in [('tank','표준전차 상시 생산','육군'),('aircraft','전투기·폭격기 상시 생산','공군'),('ships','구축함·순양함·전함 상시 건조','해군')]:
        projects.append({'id':f'recurring-production206-{ident}-project','name':name,'field':field,'project_type':'recurring_production','status':'진행 중','phase':'상시 생산 중 · 생산력144%',
            'production_capacity_percent':144,'annual_cycle':{'paid':True,'start':'1931년2분기','next_settlement':'1932년2분기','last_settlement':'1931년2분기','last_grade':'초성공','production_progress':None},
            'annual_budget_share':'공동8의1/3','baseline_output_per_cash':None,'source':'246턴 정기정산','recovery_status':'현행조건 확정·기본생산량/진척 미확인'})
    saved=[{'keyword':name,'apply':True,'reason':reason} for name,reason in [('군수생산·국산화 역량','새 기종 국내 시험생산·정비공정'),('군 인력양성·동원준비 역량','교관·정비사 전환교육'),('연구·기술개발 역량','기종 적응·연구·비행시험')]]
    projects.append({'id':'air-command-training214','name':'공군 지휘관 순환교육·편대 지휘평가','field':'공군','project_type':'recurring_training','status':'진행 중','due':'1932년2분기','last_evaluation':{'turn':246,'grade':'대성공','air_force':[176,178]},'saved_bonus_assessment':None,'annual_cost':0,'recovery_status':'다음기한 확정·저장보정/교육효과표 미확인'})
    projects.append({'id':'longer-range-aircraft244-option3-project','name':'전투기·폭격기 공통 지원체계와 통합 도입','field':'군','project_type':'technology_acquisition','status':'진행 중','phase':'사업 착수·승인 계획 진행','start':'1930년4분기','start_turn':244,'start_grade':'대성공','base_duration':4,'duration':3,'due':'1931년3분기','paid_cost':5,'project_cost':4,'one_time_lobby_cost':1,'completion_base_dc':17,'completion_difficulty':'매우 어려움',
        'objective':'전투기 전투행동반경300km·폭격기500km 신기종의 합법 도입·국내 시험생산 확보',
        'completion_condition':'귀환·임무·예비연료를 포함한 시험에서 전투기300km·폭격기500km를 확인하고 공급국의 도입·국내 생산권 체결,기존 공장 시험생산·정비·인력전환 검증',
        'completion_automatic_bonus_basis':{'national_fields':['산업·상업','공군'],'political_faction':'친소파','interest_group':None,'cooperating_country':None},
        'effect_plan':{'stage':'project_completion','base_duration':4,'targets':[{'id':x,'domain':'national','target':x} for x in ['공군','산업·상업']],'cash':None,'public_summary':'완료 성공 이상 공군·산업·상업 상승·신기종 반경과 생산권 확보,기존 항공기 일괄 성능변경/자동양산 없음'},
        'player_named_bonuses':[x['keyword'] for x in saved],'saved_bonus_assessment':saved,'saved_capacity_bonus_cap':5,'additional_budget_on_completion':False,'sovereign_on_completion':False,'recovery_status':'완료조건/DC/저장보정 확정·기간별 완료보상 다이스표 미확인'})
    return projects


def make_ledger():
    # 주사위·보정·변경값은 화면에 실제 출력된 것만 저장한다. 없는 선택지 본문을 만들지 않는다.
    def case(ident,field,reporter,choice,grade,die,bonus,opdie,opbonus,changes,**kwargs):
        return dict(id=ident,field=field,reporter=reporter,choice=choice,grade=grade,player_die=die,player_bonus_sum=bonus,player_final=die+bonus+kwargs.get('difficulty_adjustment',0),opponent_die=opdie,opponent_bonus_sum=opbonus,opponent_final=opdie+opbonus,changes=[{'target':k,'before':a,'after':b} for k,a,b in changes],source='해당 턴 도구 출력 및 결과 보고',**kwargs)
    turn243=[
        case('legislator-immunity243','중','이진아',2,'실패',5,15,10,13,[('민심',475,475),('친미파',48,49),('수구파',17,16),('황권',391,391)],excluded_bonuses=['감사·공정감독 역량']),
        case('prison-management243','정','이진아',1,'실패',7,13,9,13,[('교육',336,337),('친미파',49,50),('수구파',16,15)],adopted_choice=3,applied_grade='성공',excluded_bonuses=['국가사업 집행·동원 역량']),
        case('market-stall-transfer243','경','신유정',3,'대성공',6,15,5,11,[('교육',337,339),('수구파',15,17),('친중파',16,14)]),
        case('foreign-trial-observers243','외','이진아',2,'성공',8,13,9,11,[('교육',339,339),('수구파',17,18),('친중파',14,13)]),
        case('longer-range-aircraft243','군','김우린',3,'실패',6,13,9,10,[('공군',178,176),('친중파',13,14),('친소파',19,18)],difficulty_adjustment=-2,execution='원판정 실패 유지. 사용자 정정으로 미착수·사업삭제·착수비4 환불. 완료예정 없음',cash_change={'before':5,'cost':0,'after':5},source_correction='다음 작업공간에서 확인된 사용자 정정·244턴 재논의 예약')]
    turn244=[
        case('public-document-language244','정','민서하',1,'대성공',8,14,8,10,[('교육',339,341),('친중파',14,15),('수구파',18,17)]),
        case('retail-weekly-rest244','경','김서령',2,'실패',5,14,8,13,[('교육',341,342),('친미파',50,51),('친중파',15,14)],adopted_choice=3,applied_grade='성공',cash_change={'before':5,'cost':1,'after':4}),
        case('international-relief-participation244','외','윤태희',1,'실패',8,14,9,14,[('민심',475,475),('친미파',51,52),('친소파',18,17)],adopted_choice=3,applied_grade='성공',excluded_bonuses=['통상·해외민간 지원 역량','공교육·인력양성 역량','의료·보건 역량']),
        case('longer-range-aircraft244-reconsider','군','김우린',3,'대성공',8,18,8,10,[('친소파',17,19),('친중파',14,12)],difficulty_adjustment=-2,cash_change={'before':4,'cost':5,'after':0},reserve_change={'before':3,'withdrawn':1,'after':2},additional_budget_cost=1,schedule_change={'base':4,'duration':3,'due':'1931년3분기'}),
        case('east-africa-port-rights244','해','윤태희',2,'대실패',2,13,7,12,[('민심',475,476),('친미파',52,53),('친소파',19,18)],adopted_choice=3,applied_grade='대성공',excluded_bonuses=['국가사업 집행·동원 역량','행정·권리구제 역량'])]
    turn245=[
        case('national-university-autonomy245','정','한도연',3,'실패',3,18,10,13,[('기술',409,409),('친미파',53,54),('친소파',18,17),('황권',391,390)],adopted_choice=1,applied_grade='성공',excluded_bonuses=['공공정보·통신 역량']),
        case('commercial-advertising245','경','김서령',1,'대실패',3,16,10,13,[('교육',342,344),('친미파',54,55),('친중파',12,11)],adopted_choice=3,applied_grade='대성공',excluded_bonuses=['공공정보·통신 역량']),
        case('japan-salvage-release245','외','윤태희',1,'초성공',8,14,6,7,[('외교',447,448),('일본 태도',0,0),('친소파',17,17),('친일파',0,0)]),
        case('military-research-secrecy245','군','김우린',2,'실패',5,14,7,13,[('기술',409,410),('친미파',55,56),('친소파',17,16)],adopted_choice=1,applied_grade='성공',excluded_bonuses=['연구·기술개발 역량'])]
    turn246=[
        case('china-flood-relief246','역사·외교','윤태희',1,'초성공',5,15,4,4,[('외교',448,450),('중화민국 태도',71,70),('친소파',16,18),('보수당',28,26)]),
        case('strategic-coordination-political-transfer246','정','윤태희',2,'대성공',4,19,6,13,[('교육',344,346),('친소파',18,28),('친미파',56,46)],fixed_faction_transfer=10),
        case('deposit-terms-revision246','경','김서령',1,'실패',4,17,8,14,[('민심',476,476),('친미파',46,47),('보수당',26,25)]),
        case('reserve-officer-training246','군','이진아',2,'대성공',4,16,1,12,[('교육',346,347),('보수당',25,27),('친미파',47,45)])]
    speeches=[
        '중화민국 구호접수기관의 전달확인 없는 일괄인계 요구 철회·기존 민간기부품 접수와 전달확인 합의. 국고원조/새파견 없음.',
        '황권 지지로 전략사업의 부처간 일정·우선순위 조정권 총리부 이관. 공개기준·공동교육,전문집행권·승인예산·기한 유지. 친미→친소10점 이전.',
        '은행의 소액예금 일방 인출제한·지급조건 변경을 저지하지 못함. 국고보증/구제금융 없음.',
        '예비출신만의 참모교육 배제 철회. 적법 자격심사·이유통지·불복과 기존 심사자교육. 정원·사단·진급 자동변경 없음.']
    bases=[(['외교',5,'민심',5,'친소파',1],['중화민국 외교',1,'중화민국 민심',1,'보수당',2]),(['교육',4,'민심',5,'황권',4,'친소파',1],['산업·상업',5,'교육',4,'친미파',4]),(['민심',5,'산업·상업',5,'보수당',2],['산업·상업',5,'민심',5,'친미파',4]),(['교육',4,'민심',5,'보수당',2],['육군',4,'교육',4,'친미파',4])]
    for record,speech,(own,other) in zip(turn246,speeches,bases):
        record.update(speech='폐하, '+speech,player_basic_bonuses=dict(zip(own[::2],own[1::2])),opponent_basic_bonuses=dict(zip(other[::2],other[1::2])),excluded_bonuses=[],cash_change={'before':2,'cost':0,'after':2})
    automatic=[{'id':'air-command-training214-1931','kind':'training','grade':'대성공','changes':[{'target':'공군','before':176,'after':178}]}, {'id':'cash-income1931Q2','kind':'income','cash_change':{'before':0,'income':10,'after':10}}, {'id':'unified-production-1931년2분기','kind':'production','grade':'초성공','deliveries':{'표준전차':34,'전투기':21,'폭격기':7,'구축함':5,'순양함':2,'전함':0},'changes':[{'target':'육군','before':309,'after':311},{'target':'공군','before':178,'after':182},{'target':'해군','before':276,'after':279}]}, {'id':'recurring-funding1931년2분기','kind':'funding','cash_change':{'before':10,'cost':8,'after':2}}]
    return {f'turn{n}':{'turn':n,'status':'판정 완료','judgments':rows,'automatic':automatic if n==246 else [],'recovery_note':'대화에서 확인된 출력 복원. 누락 원장·효과주사위 전체를 재생성하지 않음'} for n,rows in [(243,turn243),(244,turn244),(245,turn245),(246,turn246)]}


def build():
    target=ACTIVE/'판정기준.json'
    if target.exists():raise SystemExit('기존 복구본을 덮어쓰지 않습니다.')
    base=json.loads((ARCHIVE/'판정기준.json').read_text(encoding='utf-8-sig'))
    people=build_people(base)
    catalog={}
    for item in base['explicit_bonuses']:
        name=item['keyword']
        if name in DELETED:continue
        name=RENAMES.get(name,name)
        if name in ['황후의 군 조직 조정']:continue
        catalog.setdefault(name,{'name':name,'source':'163턴 실물+이후 명칭 변경','status':'제도 이력·현행 역량 구성 여부 미확인'})
    for name in ADDITIONS:
        catalog.setdefault(name,{'name':name,'source':'사용자 등록/변경 지시','status':'확정 제도·현행 역량 구성 여부 미확인'})
    capacities=[{'capacity_id':i,'keyword':name,'bonus':bonus,'scope':name.removesuffix(' 역량')+' 활동을 실제 수행하는 명령에만 적용','components':None,'recovered_effective_bonus':bonus,'recovery_status':'유효값 확인·원구성 수 미확인' if bonus is not None else '이름 확인·값 미확인'} for i,name,bonus in CAPACITIES]
    state={
        'schema_version':'recovery-246-v1','period':{'turn':246,'year':1931,'quarter':2,'phase':'판정 완료·대화 기반 복구'},'last_completed_turn':246,'active_ledger_turn':246,'score_ceiling':500,
        'national':NATIONAL,'reserve':{'score':2,'locked':True,'automatic_refill':False},'factions':[{'name':name,'score':value,'kind':'political'} for name,value in FACTIONS],
        'foreign':[{'country':name,'attitude':value,'scores':None,'score_status':'1931년 최신 국정점수 미복구'} for name,value in ATTITUDES.items()],
        'score_change_carry':{'national':CARRY,'foreign_national':None,'foreign_attitudes':{'중화민국':0,'일본':0}},'projects':build_projects(),'portraits':people,'rules':rules(),
        'explicit_bonuses':capacities,'negative_bonuses':[{'keyword':'대일 다자압박 불신','bonus':-2,'active':True,'scope':'일본 대상 실제 다자 강압·공동보장 요청일 때만. 단순 항의/해군 단독지원에는 적용하지 않음','removal_condition':'원인 해소 확인시만 해제'}],
        'ledger':make_ledger(),'current_events':[],'scheduled_events':[],'next_turn_directives':[],
        'annual_context':{'year':1931,'last_q1_year':1931,'growth_allocations':{
            '미국':dict(zip(['농림수산','산업·상업','기술','교육','육군','해군'],[3,5,4,3,2,3])),
            '영국':dict(zip(['농림수산','산업·상업','기술','교육','육군','해군'],[2,5,4,3,2,4])),
            '일본':dict(zip(['농림수산','산업·상업','기술','교육','육군','해군'],[2,5,3,3,4,3])),
            '프랑스':dict(zip(['농림수산','산업·상업','기술','교육','육군','해군'],[2,5,4,3,3,3])),
            '독일':dict(zip(['농림수산','산업·상업','기술','교육','육군','해군'],[2,5,4,3,4,2])),
            **{c:dict(zip(['농림수산','산업·상업','기술','교육','육군','해군'],[3,2,2,2,2,1])) for c in ['소련','중화민국','오스만 제국']}},'air_force_allocation':'기존총량/배분 자동확대 없음'},
        'cash_system':{'last_income_period':'1931Q2','last_income':10,'recurring_income_total':1,'recurring_income_source':'정기수입10과 확인된 산식·다른 조건에서 계산한 반복수입 합계1. 개별 사업명 미복구','trade_adjustment':0,'emergency_burden':0,'formula':'2+min(6,산업//100)+min(3,농림수산//100)+min(2,민심//200)+통상조정+전시부담+승인반복순수입'},
        'production':{'annual_budget':8,'allocation':[1,1,1],'start_factor':1.2,'facility_factor':1.2,'capacity_percent':144,'aircraft_count_ratio':[3,1],'ship_count_ratio':[15,4,1],'stopped_types':['훈련기','경비정','장갑순양함'],'next_settlement':'1932년2분기','paid':True,'baseline_output':None,'fractional_progress':None},
        'military_inventory_report':{'aircraft':{'훈련기':12,'전투기':211,'폭격기':72},'ground_equipment':{'표준전차':None},'navy':{'holdings':{'destroyers':None,'cruisers':None,'battleships':None,'patrol_boats':None,'armored_cruisers':None}},'army':{'active_divisions':None,'active_elite_divisions':None,'reserve_divisions':None,'reserve_elite_divisions':None,'personnel':None,'historical_confirmed':'상비10+추가6개 정예화 사업 지시·예비34개 정예화 완료 보고 존재. 최신 총편제/병력/현배치 미확인'},'marines':{'divisions':None,'personnel':None,'note':'경량정예사단 추가확정은 있으나 최신 전체합계/병력 미확인'},'formation_units':{'tank':None,'fighter':None,'bomber':None},'last_deliveries':{'turn':246,'표준전차':34,'전투기':21,'폭격기':7,'구축함':5,'순양함':2,'전함':0}},
        'aircraft_operations':{'current_fighter_radius_km':200,'current_bomber_radius_km':350,'trainer_combat':False,'distance_basis':'현대도시 대권거리×1.2 계획거리·행동반경은귀환/임무/예비연료포함','improvised_fields':'전투기만','bomber_verified_fields':['선양','창춘','하얼빈'],'new_project_targets':{'fighter':300,'bomber':500},'new_targets_active':False},
        'peace_state':{'status':'평시','ww1':'강화 완료','fengtian':'239턴 군사승리·공식항복/종속정부 수립'},
        'manchurian_client_government239':{'name':'친대한제국 만주정부','type':'대한제국 종속정부·괴뢰정부','capital':'선양','subordination':'대한제국 군사·대외정책 감독 수용·현지 민정','claimed_area':'요녕·길림·흑룡강','effective_control':'확정12단계 군사거점과 연결 수송축. 미접수 군현 전체의 실효지배 아님','international_recognition':'중화민국·외국의 국가승인 미확정','military_agreement240':'기존 현지 치안인력 교육·합법 치안업무 인계 기준 시행·새모집/자동참전없음'},
        'strategic_coordination_policy246':{'authority':'총리부','scope':'전략사업의 부처간 일정·우선순위','method':'공개기준·담당자 공동교육','preserved':['전문부처 집행권','승인 예산','기존 사업기한'],'faction_transfer_applied':{'from':'친미파','to':'친소파','amount':10,'once':True}},
        'china_flood_relief_agreement246':{'policy':'전달확인 없는 일괄인계 요구 철회·기존 민간기부품 접수와 전달확인 합의','state_aid':False,'new_deployment':False},
        'reserve_officer_training_access246':{'policy':'예비출신만의 참모교육 배제 철회·적법 자격심사/이유통지/불복·기존심사자교육','new_divisions_or_ranks':False},
        'recent_policy_results':{'heritage_preservation242':'기존 지역 역사건물 보존·새매입/수용/비용없음','prison_management243':'출소 준비·직업교육 우선안 채택','market_stall_transfer243':'양도대금·명의확인·허위전매감독·교육','foreign_trial_observers243':'영사조력·법정 방청/기밀보호 담당자교육 원칙','public_document_language244':'한글 민원서류·담당자교육·기존문서효력유지','retail_rest244':'한지역 유급휴식·직업교육 시범','international_relief244':'자발적 민간모금·수혜자보호','east_africa244':'현지주권유지·기존항만 위생/선원진료협력','university_autonomy245':'교수회의 연구·교과자치 확대·감사/법정학위기준유지','commercial_advertising245':'소비자 광고·계약판단교육 우선·기존위법시정의무유지','japan_salvage245':'미확인추가구조비·귀항허가보류철회·국고대납/무력충돌없음','military_research245':'연구팀 자료접근/반환책임·보호된 후속연구 우선·민간이전확대미시행'},
        'royal':{'detail_file':'현재 사용 폴더/왕실자료.json','queen':'홍예진','children':[{'name':'이명희','born':'1894년4분기','title':'황녀'},{'name':'이명서','born':'1897년4분기','title':'황녀'}],'participation_index':[{'name':n,'office':o,'faction':'친미파','general_events_only':True} for n,o in [('홍예진','노동생활정책위원장'),('이명희','사회복지위원장'),('이명서','문화예술위원장')]]},
        'resolved_topics':[{'period_start':'1921Q1','turn':205},*['확정: '+v for v in []],{'period_start':'1931Q1','turn':245}],
        'completed_project_records':[{'period_start':'1921Q1','turn':205,'projects':[]},{'period_start':'1931Q1','turn':245,'projects':[]}],
        'processed_special_event_records':[{'period_start':'1921Q1','turn':205,'events':[]},{'period_start':'1931Q1','turn':245,'events':[]}],
        'recovery':{'kind':'대화 기반 부분 복구·원본동일 아님','recovered_through_turn':246,'current_game_turn_advanced':False,'source_files':['보관 자료/163턴 원본/판정기준.json','현재 대화의 사용자 지시·도구 출력·결과 응답'],'no_random_replay':True,'unknown_policy':'None은미확인.0으로치환금지·영향받는계산차단','unresolved':UNRESOLVED,'baseline_sha256':hashlib.sha256((ARCHIVE/'판정기준.json').read_bytes()).hexdigest(),'portraits_generated':False},
    }
    for f in state['foreign']:
        f['last_confirmed_scores_snapshot']={'as_of':'1930년·243턴 시작 원장에 남은 직전 연도 값','scores':FOREIGN_SNAPSHOTS[f['country']],'current':False,'source':'대화의 turn243 before_foreign 출력'}
    state['recovery']['missing_engine']={'status':'미복구','item':'원 prepare→compute→commit 전체 실행부','implementation':'기계식 계산·조회·검수·보고만 재구현','needed':'원 Python 파일 또는 누락 동작을 검토한 새 구현의 별도 승인/검증'}
    state['recovery']['unresolved'].append({'id':'resolved_topics_1921_1931','severity':'사건','item':'1921~1931년 해결주제 전체 목록','reason':'245턴 정리 규칙·최근 주제는 복구했으나 보관돼 있던 주제 전체가 없음','needed':'최신 판정기준.json의 resolved_topics 또는 당시 원장'})
    state['resolved_topics'][1:1]=['국민청원 의회 심의 우선권','공무상 비위 제보자의 신원 보호 접수','의회의 행정부 조사와 증인 출석 의무','평시 현역장교 정치활동 제한','만주정부 공식항복·종속정부 수립 및 현지치안 교육 인계','군수품 수출의 민수 전용 가능 품목 우선','미국 관세 인상의 관세·원산지 증빙/이의신청 지원','런던조약 비가입국의 입항안전 자료 한정 제공','군납업체의 품질보증기간 일방 단축 철회']
    state['resolved_topics'].extend(state['recent_policy_results'].values())
    state['resolved_topics'].extend(['총리부 전략사업 조정권 이관','중화민국 구호품 전달확인 합의','예비출신 참모교육 배제 철회'])
    dump(target,state)
    dump(ACTIVE/'규정변경대조.json',[{'id':i,'topic':k,'final':v,'source':source,'status':'최종'} for i,(k,v,source) in enumerate(DECISIONS,1)])
    dump(ACTIVE/'제도보정_명칭이력.json',{'active_bonus_source':'판정기준.json/explicit_bonuses만','former_items':list(catalog.values()),'renames':RENAMES,'deleted':DELETED,'warning':'원역량 구성 분류 미복구·이 목록을 능력점수 재계산에 사용하지 않음'})
    dump(ACTIVE/'왕실자료.json',{'members':state['royal']['participation_index'],'children':state['royal']['children'],'historical_experience':None,'note':'황실고유성장이벤트중단·일반직무참여·과거 경험값 미확인'})
    quarters=[]
    for year in range(1912,1946):
        for quarter in range(1,5):
            if year==1912 and quarter==1:continue
            known_empty=(year,quarter) in [(1930,3),(1930,4),(1931,1)]
            quarters.append({'year':year,'quarter':quarter,'status':'원자료에서 후보없음 확인' if known_empty else '원자료 미복구','event_ids':[]})
    events=[{'id':'history-1930-Q2-19300422','year':1930,'quarter':2,'date':'1930-04-22','title':'런던 해군조약 서명','source':'https://en.wikipedia.org/wiki/1930','status':'242턴 인용 후보복구'}, {'id':'history-1930-Q2-19300617','year':1930,'quarter':2,'date':'1930-06-17','title':'미국 스무트·홀리 관세법 서명','source':'https://en.wikipedia.org/wiki/1930','status':'242턴 인용 후보복구'}, {'id':'history-1931-Q2-193106','year':1931,'quarter':2,'date':'06','date_precision':'month','title':'중국 대홍수','summary':'양쯔강·화이허 유역 대홍수 시작. 우리 피해·역사 인명손실 그대로 확정하지 않음','source':'https://en.wikipedia.org/wiki/1931','status':'246턴 실제 인용 후보복구'}]
    for q in quarters:
        q['event_ids']=[e['id'] for e in events if (e['year'],e['quarter'])==(q['year'],q['quarter'])]
        if q['event_ids']:q['status']='대화에서 후보복구'
    dump(OUT/'역사사건-1912Q2-1945Q4.json',{'start':'1912Q2','end':'1945Q4','events':events,'quarters':quarters,'recovery_warning':'빈 event_ids라도 원자료 미복구인 분기는 역사사건없음으로 판정하지 않음·웹검색금지'})
    dump(OUT/'1차세계대전-특별역사사전자료.json',{'status':'원본 미복구','period':'1914Q3~1918Q4','events':None,'usage':'과거기록. 현재평시이므로 새 사건편성에 사용하지 않음'})
    print('246턴 상태·최종규칙·근거/미확인자료 생성 완료')


if __name__=='__main__':build()
