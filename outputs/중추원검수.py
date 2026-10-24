def validate_council_reporter(state,event):
    if event.get('field')!='중':return
    chairs=[p['name'] for p in state['portraits'] if p.get('office')=='중추원 의장']
    choices=event.get('choices',[])
    if len(chairs)!=1 or event.get('reporter')!=chairs[0] or not choices or choices[0].get('proposer_name',choices[0].get('proposer'))!=chairs[0]:
        raise ValueError('중추원 보고자·1번 제안자는 현직 중추원 의장이어야 합니다')
