"""사용자가 직접 합의한 휴전 서명·후속 일정. 전투 결과/주사위 재작성 없음."""
import copy


def sign(state,event_id):
    ident='china-armistice1936'
    if ident in state.get('armistice_agreements',{}):return state['armistice_agreements'][ident]
    if state.get('runtime',{}).get('pending') or state.get('runtime',{}).get('preview'):raise ValueError('진행 중인 다른 판정 입력을 먼저 보존해야 합니다')
    event=next(e for e in state['current_events'] if e['id']==event_id)
    project=next(p for p in state['projects'] if p['id']==event['war_project_id'])
    now=state['period'];year=now['year'];turn=now['turn']
    if now['quarter']!=2:raise ValueError('승인된1936년2분기 휴전 일정 확인 필요')
    treaty={'id':ident,'name':'대한제국·중화민국 휴전협정','status':'발효 중','parties':['대한제국','중화민국'],
        'signed':copy.deepcopy(now),'effective':'서명 즉시','expires':{'year':year,'quarter':4,'turn':turn+2,'timing':'분기 말'},
        'war_project_id':project['id'],'replaces_event_id':event_id,'authority':'황제와 중화민국 전권대사 간 직접 합의·양측 서명',
        'clauses':[
            '서명 즉시 전 전선에서 사격·폭격·진격 등 적대행위를 중지한다.',
            '현 접촉선을 유지하고 새 거점을 점령하지 않는다. 양측 군 대표가 지도와 현장 확인으로 휴전선을 획정한다.',
            '점령지 즉각 반환은 요구하지 않는다. 휴전선은 국경이 아니며 영토의 최종 귀속과 주권 주장은 별도 협상에 유보한다.',
            f'포로 명부를 교환하고 {year}년3분기에 상호 송환한다. 장소·일정을 협의하며 부상자·환자를 우선 송환하고 인도 전까지 보호한다.',
            '이번 협정에 따른 배상금 지급 의무는 없다. 양측의 향후 청구권 포기를 뜻하지 않으며 최종 처리는 유보한다.',
            '양측 연락장교로 공동위원회를 설치해 휴전선 확인·포로 송환·위반 조사를 담당한다.',
            '위반 주장은 연락창구로 제기하고 시정을 요구하며 현장 지휘관이 독단으로 전면전을 재개하지 않는다.',
            f'{year}년4분기 말까지 유지하며 그 전에 연장·정식 강화를 협의한다. 연장 없이 만료하면 전투 중지 의무는 종료하나 자동 선전포고·전투 재개로 처리하지 않는다.'],
        'frontline_snapshot':[{'front_id':f['id'],'label':f['label'],'secured_objectives':[s['objective'] for s in f['stages'] if s['number'] in f['completed_stages']]} for f in project.get('fronts',[])],
        'border_coordinates':None,'prisoner_counts':{'대한제국':None,'중화민국':None},'exchange_status':'다음 분기 이행 예정','military_result_preserved':True}
    state.setdefault('armistice_agreements',{})[ident]=treaty
    project['armistice_agreement_id']=ident
    state['peace_state'].update(status='휴전 중',armistice_agreement_id=ident)
    state['scheduled_events']=[e for e in state['scheduled_events'] if e['id']!=event_id]
    state['scheduled_events'] +=[
        {'id':ident+'-exchange','turn':turn+1,'field':'외','event_kind':'special','title':'중화민국과 포로 상호 송환 이행',
         'agreement_id':ident,'war_project_id':project['id'],'implementation_locked':True,'scope':'합의된 상호송환의 명부·장소·일정과 실제 인도 확인. 인원 미확인·완료 자동 추정 금지'},
        {'id':ident+'-expiry','turn':turn+2,'field':'외','event_kind':'special','title':'중화민국 휴전 만료 전 연장·강화 협의',
         'agreement_id':ident,'war_project_id':project['id'],'scope':'이번 분기 말 만료 전 연장 또는 정식 강화 협의. 서명 없는 자동연장·자동선전포고 금지'}]
    state['current_events']=[e for e in state['current_events'] if e['id']!=event_id]
    ledger=state['ledger']['turn'+str(turn)]
    archived=copy.deepcopy(event);archived['resolution']={'kind':'signed_armistice','agreement_id':ident,'no_roll':True}
    ledger['events'].append(archived)
    ledger.setdefault('direct_agreements',[]).append({'event_id':event_id,'agreement_id':ident,'kind':'signed_armistice','no_roll':True})
    minister=next(p['name'] for p in state['portraits'] if p.get('office')=='외무대신')
    ledger['automatic'].append({'id':ident,'kind':'armistice','reporter':minister,'title':treaty['name'],
        'speech':'폐하, 중화민국 전권대사와 휴전협정에 서명했습니다. 각 전선의 적대행위를 중지하고 현 접촉선을 유지하겠습니다.',
        'agreement_id':ident,'clauses':copy.deepcopy(treaty['clauses'])})
    state['runtime']['work_items']['scheduled']=[e for e in state['runtime']['work_items'].get('scheduled',[]) if e['id']!=event_id]
    return treaty


def end_quarter(state):
    expired=[]
    for treaty in state.get('armistice_agreements',{}).values():
        if treaty['status']!='발효 중' or state['period']['turn']<treaty['expires']['turn']:continue
        treaty.update(status='기간 만료',expired_turn=state['period']['turn'])
        if state['peace_state'].get('armistice_agreement_id')==treaty['id']:state['peace_state']['status']='휴전 만료·외교협의 대기'
        expired.append({'agreement_id':treaty['id'],'status':'기간 만료','automatic_war':False})
    return expired
