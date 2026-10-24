"""실패 미착수와 실제 지출을 구분한다."""
from 수치효과 import SUCCESS,project_start_adjustment

def validate(state,event,display):
    if event.get('interaction_type')!='actual_opposition' or display['effect_plan'].get('stage')!='project_start':return
    f=display.get('failure_execution')
    if not f or f.get('mode') not in ['not_started','deferred','restricted','conditional','adjusted_start'] or type(f.get('starts')) is not bool or not f.get('basis') or not f.get('summary'):
        raise ValueError('실제대항 장기안의 공개 실패집행 필요')
    if not f['starts'] and (f['mode'] not in ['not_started','deferred','conditional'] or type(f.get('spent_cash')) is not int):raise ValueError('미착수 실제 지출액 필요')

def resolve(state,event,display,plan,grade):
    validate(state,event,display)
    if grade not in SUCCESS:
        f=display['failure_execution']
        if not f['starts']:return {'starts':False,'cost':f['spent_cash'],'duration':None,'due':None}
        if f['mode']!='adjusted_start':raise ValueError('제한/조건부의 실제 범위·비용·완료조건을 별도로 검토해야 합니다')
    values=project_start_adjustment(plan['cash'],plan['schedule'],grade)
    return {'starts':True,'cost':values['cash'],'duration':values['schedule']}

def check_result(j,project=None):
    f=j.get('failure_execution')
    if f and not f['starts'] and (project or j.get('schedule_change')):raise ValueError('미착수 사업/완료일 등록 금지')
