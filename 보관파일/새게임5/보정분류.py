"""초등급 보정의 공개 분류. 분류 자체는 자산/인력/현금 생성 명령이 아니다."""
LABELS={'experience':'경험','facility':'시설','institution':'제도','organization':'조직·인력','network':'협력망','reference':'자료·표준'}


def category(spec,positive):
    prefix='success' if positive else 'failure'
    value=spec.get(prefix+'_category','experience')
    if value not in LABELS:raise ValueError('보정 분류는 경험/시설/제도/조직·인력/협력망/자료·표준만 허용')
    basis=spec.get(prefix+'_basis')
    if value!='experience' and (not isinstance(basis,str) or not basis.strip()):
        raise ValueError('비경험 초등급 보정은 확보/결함의 구체 근거 필요')
    return value


def label(item):
    value=item.get('category')
    if value in LABELS:return LABELS[value]
    return {'field_experience':'경험','facility':'시설'}.get(item.get('kind'),'기초 보정')
