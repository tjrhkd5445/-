param(
    [string]$Root = $PSScriptRoot,
    [switch]$ImportInitial,
    [string[]]$Documents = @(),
    [switch]$AllowArchivedDocuments
)
$ErrorActionPreference = 'Stop'
$utf8 = [System.Text.UTF8Encoding]::new($false)
$statePath = Join-Path $Root '판정기준.json'
$state = Get-Content -LiteralPath $statePath -Raw -Encoding UTF8 | ConvertFrom-Json
$compactMode = $null -eq $state.knowledge -and $state.schema_version -ge 3
if ($compactMode) {
    $exportPath = Join-Path $Root '사람용자료보관.json'
    $exportData = Get-Content -LiteralPath $exportPath -Raw -Encoding UTF8 | ConvertFrom-Json
    $state | Add-Member -NotePropertyName knowledge -NotePropertyValue $exportData.knowledge
}
$documentMap = [ordered]@{
    rules = '규정집.md'
    settings = '설정집.md'
    infrastructure = '인프라.md'
    long_modifiers = '장기보정치.md'
    modifiers = '보정치.md'
    constitution = '헌법.md'
    royal = '왕실.md'
    council = '중추원.md'
    reporting = '보고틀.md'
    scores = '점수표.md'
}
$Documents = @($Documents | ForEach-Object {
    if ($documentMap.Contains($_)) { $documentMap[$_] } else { $_ }
})
function Put-Property($Object, [string]$Name, $Value) {
    $Object | Add-Member -MemberType NoteProperty -Name $Name -Value $Value -Force
}
function Join-Sections($Document) {
    return (($Document.sections | ForEach-Object { $_.text }) -join '')
}
if ($ImportInitial) {
    if ($null -ne $state.game_data_policy) { throw '이미 통합된 자료입니다. 사람용 문서를 재수입하지 마십시오.' }
    $knowledge = [ordered]@{}
    foreach ($entry in $documentMap.GetEnumerator()) {
        $body = Get-Content -LiteralPath (Join-Path $Root $entry.Value) -Raw -Encoding UTF8
        # 기존 상세 문서 조회 지시를 JSON 내부 상세 항목 조회로 통일합니다.
        $replacements = [ordered]@{
            '요약과 현행 수치를 먼저 확인하고 상세 문서는 불명확하거나 변경된 관련 부분만 읽는다. 충돌 시 최신 확정 규칙을 확인하여 요약을 수정한다.' = '판정기준.json의 요약과 현행 수치를 먼저 확인하고, 상세 내용은 같은 JSON의 knowledge에서 필요한 항목만 조회한다. 사람용 문서는 게임 진행 자료로 읽지 않는다. 내부 요약과 상세 내용이 충돌하면 최신 사용자 확정 지시와 JSON에 보관된 변경 기록을 기준으로 바로잡는다.'
            '문서 편집은 최신 본문을 읽은 뒤 정확한 해당 구간만 갱신한다.' = '규칙·설정·인프라·보정·헌법·왕실·중추원·초상화·보고 형식의 변경은 판정기준.json에서 먼저 확정한 뒤 해당 knowledge 항목과 portraits를 갱신하고 사람용 문서를 출력한다.'
            '불명확하거나 변경된 원문의 해당 부분만 읽으며, 확정 원장은 재사용합니다.' = '불명확하거나 변경된 상세 내용은 판정기준.json의 knowledge에서 해당 부분만 조회하며, 확정 원장은 재사용합니다. 다른 문서는 사람이 읽는 출력물로만 유지합니다.'
        }
        foreach ($item in $replacements.GetEnumerator()) { $body = $body.Replace($item.Key, $item.Value) }
        if ($entry.Key -eq 'rules') {
            $body += "`n### 진행자료 단일화 — 제116턴 선택 판정부터 적용`n`n- 게임 진행은 판정기준.json만 읽는다. 이 파일의 현행 수치·원장·운영 요약·knowledge·portraits를 사용한다.`n- 규정집·설정집·연표·인프라·장기보정치·헌법·왕실·중추원·초상화목록·보고틀은 사람이 읽는 출력물로 유지하며 게임 진행의 입력으로 읽지 않는다.`n- 변경 사항은 JSON에 먼저 반영한 뒤 진행자료동기화.ps1로 관련 사람용 문서를 출력한다. 이전 상세 문서 조회 지시보다 이 규정을 우선한다.`n- JSON 전체를 매번 대화에 출력하지 않고 현행 수치·요약을 먼저 조회한 뒤 항목 색인으로 필요한 상세 구간만 조회한다.`n- 해당 분기의 실제 역사 사건은 웹으로 검증하며 검증 근거를 JSON에 보관한다.`n"
        }
        $headings = [regex]::Matches($body, '(?m)^#{1,6} .+$')
        $starts = [System.Collections.Generic.List[int]]::new()
        $starts.Add(0)
        foreach ($heading in $headings) { if ($heading.Index -gt 0) { $starts.Add($heading.Index) } }
        $sections = @()
        for ($i = 0; $i -lt $starts.Count; $i++) {
            $end = if ($i + 1 -lt $starts.Count) { $starts[$i + 1] } else { $body.Length }
            $part = $body.Substring($starts[$i], $end - $starts[$i])
            $match = [regex]::Match($part, '^([#]{1,6}) (.+)')
            $sections += [pscustomobject]@{
                id = ('{0}-{1:D3}' -f $entry.Key, $i)
                title = $(if ($match.Success) { $match.Groups[2].Value.Trim() } else { '문서 머리말' })
                heading_level = $(if ($match.Success) { $match.Groups[1].Value.Length } else { 0 })
                text = $part
            }
        }
        $document = [pscustomobject]@{ human_file = $entry.Value; sections = $sections }
        if ((Join-Sections $document) -cne $body) { throw "본문 보존 검사 실패: $($entry.Value)" }
        $knowledge[$entry.Key] = $document
    }
    Put-Property $state 'knowledge' ([pscustomobject]$knowledge)
    Put-Property $state 'portraits' @(Get-Content -LiteralPath (Join-Path $Root '초상화목록.json') -Raw -Encoding UTF8 | ConvertFrom-Json)
    Put-Property $state 'schema_version' 2
    Put-Property $state 'game_data_policy' ([pscustomobject]@{
        effective_from_turn = 116
        authoritative_file = '판정기준.json'
        game_read_files = @('판정기준.json')
        human_only_exports = @($documentMap.Values) + @('초상화목록.json')
        precedence = '최신 사용자 확정 지시 > JSON 현행 수치·확정 원장·현행 상세 설정 > 운영 요약 > 과거 사건 기록. 과거 사건 기록은 현행 설정을 덮어쓰지 않는다.'
        read_policy = '현행 수치와 operational_summary를 먼저 조회하고 knowledge의 제목·ID 색인으로 필요한 구간만 조회한다. JSON 전체를 대화에 출력하지 않는다. 사람용 출력 문서를 게임 입력으로 읽지 않는다.'
        update_policy = 'JSON에서 관련 현행 수치·원장·요약·knowledge 항목·portraits를 같은 변경에 갱신한다. 사람용 문서는 진행자료동기화.ps1 -Documents로 변경 문서만 출력한다. 출력 오류로 판정을 다시 굴리지 않는다.'
        history_policy = '해당 분기 교과서급 역사 사건은 별도 웹 검증하고 출처와 검증 결과를 JSON에 기록한다.'
        export_command = "& ./outputs/진행자료동기화.ps1 -Documents @('설정집.md','연표.md')"
        migration = '9개 마크다운 문서의 전체 본문을 제목별 섹션으로 무손실 편입하고 초상화목록 전체를 portraits로 편입했다. 최신 단일화 지시를 규정과 요약에 반영했다.'
    })
    Put-Property $state 'knowledge_index' @(
        foreach ($key in $knowledge.Keys) {
            foreach ($section in $knowledge[$key].sections) {
                [pscustomobject]@{ document = $key; id = $section.id; title = $section.title }
            }
        }
    )
    $state.operational_summary.authoritative_rule = '판정기준.json 단일 기준. 상세 규칙은 knowledge.rules, 현행 설정은 knowledge.settings와 분야별 knowledge, 초상화는 portraits. 최신 사용자 확정 지시가 우선한다.'
    $state.operational_summary.resolved_coverage = 'resolved_topics는 빠른 조회용이다. 과거 중복 가능성이 있으면 같은 JSON의 knowledge.chronology 및 knowledge.infrastructure의 관련 구간만 확인하고 요약을 보강한다.'
    $state.operational_summary.refresh = '판정 확정·사건 편성·사업 변경·규칙 변경 때 현행 수치·원장·관련 knowledge·portraits·요약을 함께 갱신한다. 상세 내용과 요약의 충돌은 최신 사용자 확정 지시로 해결한다.'
    $state.operational_summary.rules.documents = '판정기준.json만 게임 입력으로 읽고 모든 현행 수치·원장·규칙·설정·사건 이력·인프라·장기보정·헌법·왕실·중추원·초상화·보고틀을 이 파일에서 관리한다. 다른 문서는 사람이 읽는 출력물이다. JSON 확정 후 변경 문서만 출력한다. 연표에는 사건과 서술형 결과만 기록하며 게임 점수·판정값은 기록하지 않는다. 턴별 시작·결과·사전검수 MD는 만들지 않는다.'
    $state.modifier_review.order[2] = '조건 증거를 판정기준.json의 해당 knowledge 상세 항목에서 확인'
    foreach ($source in $state.modifier_review.dynamic_sources) {
        if ($source.kind -eq '인프라·제도') { $source.source = 'knowledge.infrastructure·knowledge.constitution·knowledge.settings' }
        if ($source.kind -eq '인재·전략·부담') { $source.source = 'knowledge.settings·knowledge.royal·현재 선택 묶음' }
    }
    $state.optimization.detail_read_policy = '판정기준.json의 knowledge·portraits만 필요한 항목별로 조회. 사람용 파일 읽기 금지. 운영 요약에 없는 상세 규칙도 JSON에서 확인.'
    [System.IO.File]::WriteAllText($statePath, ($state | ConvertTo-Json -Depth 100), $utf8)
}
if ($null -eq $state.knowledge -or $null -eq $state.portraits) { throw '통합 자료가 없습니다. 최초 편입만 -ImportInitial로 실행하십시오.' }
# 점수 현황은 설정집이 아닌 별도 사람용 점수표에 출력합니다.
if ($null -ne $state.rules.PSObject.Properties['scoreboard']) {
    function Score-Cell($Current, $Previous) {
        if ($null -eq $Previous) { return "$Current 신규" }
        $difference = [int]$Current - [int]$Previous
        $arrow = if ($difference -gt 0) { "↑$difference" } elseif ($difference -lt 0) { "↓$([Math]::Abs($difference))" } else { '→0' }
        return "$Current $arrow"
    }
    $body = "# 점수표`n`n제$($state.period.turn)턴 · $($state.period.year)년 $($state.period.quarter)분기 · $($state.period.phase)`n`n변동은 직전 완료 턴과 비교합니다. 실제 계산은 판정기준.json이 기준이며, 이 문서는 사람용 출력물입니다.`n`n## 대한제국 국정표`n`n| 분야 | 현재·전 턴 대비 |`n|---|---:|`n"
    foreach ($field in $state.national.PSObject.Properties) {
        $body += "| $($field.Name) | $(Score-Cell $field.Value $state.display_previous.national.($field.Name)) |`n"
    }
    $body += "| 비상준비금 | $($state.reserve.score) · 잠금: $($state.reserve.locked) |`n"
    if ($null -ne $state.cash_system) {
        $body += "`n현금은 정수 구매력 단위이며 국정 구간 보정·성장 감쇠·국정 상한을 적용하지 않습니다. 전환 시점에는 과거 재정점수와 현금의 증감률을 비교하지 않습니다.`n`n## 연간 순수입·현금 보유`n`n| 국가 | 현금·비교 | 연간 순수입 예상 | 무역 조정 | 전시·비상 부담 |`n|---|---:|---:|---:|---:|`n"
        foreach ($entry in @([pscustomobject]@{country='대한제국';scores=$state.national}) + @($state.foreign)) {
            $trade = $state.cash_system.trade_adjustments.($entry.country)
            $burden = $state.cash_system.emergency_burdens.($entry.country)
            $income = & (Join-Path $Root '판정표자동처리.ps1') -Mode CashIncome -Industry $entry.scores.산업 -Agriculture $entry.scores.농업 -Civic $entry.scores.민심 -TradeAdjustment $trade -EmergencyBurden $burden
            $previous = if($entry.country -eq '대한제국'){$state.display_previous.national.현금}else{($state.display_previous.foreign | Where-Object country -eq $entry.country).scores.현금}
            $body += "| $($entry.country) | $(Score-Cell $entry.scores.현금 $previous) | +$($income.income) | $trade | $burden |`n"
        }
        $body += "`n2분기에 그때의 산업·농업·민심과 확인된 무역상태로 산정합니다. 위 값은 재투자 공제 전 예상이며 매턴 지급하지 않습니다. 첫 신규 지급은 1910년2분기입니다. 기본 운영비·기존 세금·배당은 순수입에 통합됩니다.`n"
        if ($null -ne $state.optimization9.reinvestment) {
            $body += "`n외국은 평년75%·투자확대100%·긴축50%를 자동 재투자한 잔액만 현금에 더합니다. 소수 지출은 국가별로 누적합니다. 재투자 자체의 추가 국정점수는 없으며 대한제국에는 적용하지 않습니다.`n`n### 최근 2분기 지급·재투자 정산`n`n| 국가 | 수입 전 | 순수입 | 재투자 | 현금 순증 | 정산 직후 | 투자 소수잔여 |`n|---|---:|---:|---:|---:|---:|---:|`n"
            foreach ($record in @($state.cash_system.income_records)) {
                $spent = if($null -ne $record.reinvestment){$record.reinvestment.investment}else{0}
                $carry = if($null -ne $record.reinvestment){$record.reinvestment.carry_after}else{0}
                $retained = $record.income-$spent
                $body += "| $($record.country) | $($record.before) | $($record.income) | $spent | +$retained | $($record.after) | $carry |`n"
            }
            $body += "`n정산 직후는 해당 연도 정기 지급 시점의 잔액이며, 이후 선택지 지출까지 반영한 현재 현금은 위 국정표를 따릅니다.`n"
        }
    }
    $body += "`n## 정치세력`n`n| 파벌 | 현재·전 턴 대비 |`n|---|---:|`n"
    $politicalNames = @('수구파','친러파','친미파','친일파','친중파')
    foreach ($group in @($state.factions | Where-Object name -in $politicalNames)) {
        $old = $state.display_previous.factions | Where-Object name -eq $group.name
        $body += "| $($group.name) | $(Score-Cell $group.score $old.score) |`n"
    }
    $body += "`n## 이해집단`n`n| 집단 | 현재·전 턴 대비 |`n|---|---:|`n"
    foreach ($group in @($state.factions | Where-Object name -notin $politicalNames)) {
        $old = $state.display_previous.factions | Where-Object name -eq $group.name
        $body += "| $($group.name) | $(Score-Cell $group.score $old.score) |`n"
    }
    $cashLabel=if($null -ne $state.cash_system){'현금'}else{'재정'}
    $tableFields=@($cashLabel,'농업','육군','기술','산업','민심','왕권','교육','외교','해군')
    $body += "`n## 외국 세력 국정표·대조선 태도`n`n매년 1분기 국정 정기 변동과 사건에 따른 태도 변동을 반영합니다. 현금은 1분기 국정 변동 대상이 아니며 2분기 순수입·실제 지출에 따라 바뀝니다.`n`n| 국가 | $cashLabel | 농업 | 육군 | 기술 | 산업 | 민심 | 왕권 | 교육 | 외교 | 해군 | 대조선 태도 |`n|---|---:|---:|---:|---:|---:|---:|---:|---:|---:|---:|---:|`n"
    foreach ($country in $state.foreign) {
        $old = $state.display_previous.foreign | Where-Object country -eq $country.country
        $cells = foreach ($field in $tableFields) { Score-Cell $country.scores.$field $old.scores.$field }
        $body += '| ' + $country.country + ' | ' + ($cells -join ' | ') + ' | ' + (Score-Cell $country.attitude $old.attitude) + " |`n"
    }
    $cells = foreach ($field in $tableFields) { Score-Cell $state.national.$field $state.display_previous.national.$field }
    $body += '| 대한제국 | ' + ($cells -join ' | ') + " | — |`n"
    if ($null -ne $state.mobilization_inventory) {
        $army=$state.mobilization_inventory.army
        $navy=$state.mobilization_inventory.navy
        $body += "`n## 육군 상비·예비 편제`n`n| 구분 | 사단 | 병력 | 상태 |`n|---|---:|---:|---|`n"
        $body += "| 정예 상비사단 | $($army.elite_divisions) | $($army.elite_divisions*$army.elite_division_personnel) | 일반 상비사단과 별도, 전체 상비군의 부분집합 |`n"
        $body += "| 일반 상비사단 | $($army.general_active_divisions) | $($army.general_active_divisions*$army.general_division_personnel) | 유지 |`n"
        $body += "| 상비군 합계 | $($army.elite_divisions+$army.general_active_divisions) | $($army.standing_total) | 사단 외 지원 $($army.standing_nondivisional_support)명 포함 |`n"
        $body += "| 예비군 | $($army.reserve_divisions_possible)개 | $($army.reserve_personnel) | $($army.readiness) |`n"
        $body += "| 상비군+예비군 | $($army.mobilized_divisions_possible)개 | $($army.mobilized_total_personnel) | 상비·예비·후방 포함, 정예 중복합산 없음 |`n"
        if ($null -ne $army.wartime_expansion_target) {
            $goal = $army.wartime_expansion_target
            $body += "| 전시 총동원 — $($goal.label) | 약 **$($goal.divisions)개** | 약 **$($goal.personnel / 10000)만 명** | $($goal.requirements) |`n"
            $body += "`n전시 총동원 행은 확대 목표이며 현재 확보 병력이 아닙니다. 기존 상비군·예비군을 포함한 총량으로, 위 합계에 추가 합산하지 않습니다.`n"
        }
        $body += "`n## 해군 상비·예비 편제`n`n해군은 사단이 아닌 함대 단위입니다.`n`n| 구분 | 함대·함선 | 병력 | 상태 |`n|---|---|---:|---|`n"
        $body += "| 상비 정예함대 | $($navy.active_fleets)개·군함 $($navy.combat_ship_total)척 | $($navy.active_personnel_estimate) | 경비정$($navy.holdings.patrol_boats)·구축함$($navy.holdings.destroyers)·순양함$($navy.holdings.cruisers)·장갑순양함$($navy.holdings.armored_cruisers)·전함$([int]$navy.holdings.battleships) |`n"
        $body += "| 추가 예비 전투함대 | $($navy.additional_reserve_combat_fleets)개·추가 군함 $($navy.additional_reserve_combat_ships)척 | $($navy.reserve_personnel_estimate) | 예비 승조원은 기존 함대 보충용 |`n"
        $body += "| 전시 총동원 | $($navy.mobilized_combat_fleets)개 함대 | $($navy.mobilized_personnel_estimate) | 민간 보조선 후보20척은 전투함에 미포함 |`n"
        $body += "`n### 해군 함정 보유·가동 구분`n`n| 함종 | 보유 | 즉응 | 통합운용 대기 | 수리 |`n|---|---:|---:|---:|---:|`n"
        foreach($kind in @('patrol_boats','destroyers','cruisers','armored_cruisers','battleships')){
            $label=@{patrol_boats='경비정';destroyers='구축함';cruisers='순양함';armored_cruisers='장갑순양함';battleships='전함'}[$kind]
            $repair=if($null -eq $navy.repair.$kind){0}else{$navy.repair.$kind}
            $body += "| $label | $([int]$navy.holdings.$kind) | $([int]$navy.immediate.$kind) | $([int]$navy.integration_pending.$kind) | $repair |`n"
        }
        $body += "| 합계 | $($navy.combat_ship_total) | $($navy.immediate.total) | $([int]$navy.integration_pending.total) | $($navy.repair.total) |`n`n$($navy.status)`n`n해군 현역·예비 인원은 조사모형 추정치이며 실제 병적 검증과 구분합니다.`n"
        if ($null -ne $state.marine_inventory.active_personnel_estimate) {
            $marine=$state.marine_inventory
            $body += "`n### 해병 임무 인력 추정`n`n| 구분 | 인원 | 해군 총원과 관계 |`n|---|---:|---|`n"
            $body += "| 현역 해병 임무 인력 | $($marine.active_personnel_estimate) | 해군 현역 $($navy.active_personnel_estimate)명에 포함 |`n"
            $body += "| 예비 해병 임무 인력 | $($marine.reserve_personnel_estimate) | 해군 예비 $($navy.reserve_personnel_estimate)명에 포함 |`n"
            $body += "| 전시 해병 임무 인력 | $($marine.mobilized_personnel_estimate) | 해군 총동원 $($navy.mobilized_personnel_estimate)명에 포함·중복 합산 금지 |`n`n$($marine.note)`n"
        } else {
            $body += "`n해병의 별도 병력·부대 편제는 미등록이며 0명으로 취급하지 않습니다.`n"
        }
        $body += "`n확충사업의 목표 병력·미인도 함정은 위 현역·예비 재고에 합산하지 않습니다.`n"
    }
    Put-Property $state.knowledge 'scores' ([pscustomobject]@{human_file='점수표.md';sections=@([pscustomobject]@{id='scores-current';title='현행 점수표';text=$body})})
}
# 설정집에 남아 있는 비점수 설정은 보존합니다.
foreach ($section in $state.knowledge.settings.sections) {
    foreach ($field in $state.national.PSObject.Properties) {
        $pattern = '(?m)^(\| ' + [regex]::Escape($field.Name) + ' \| )[^|]+(\|.*)$'
        $value = [string]$field.Value
        $section.text = [regex]::Replace($section.text, $pattern, [System.Text.RegularExpressions.MatchEvaluator]{ param($match) $match.Groups[1].Value + $value + ' ' + $match.Groups[2].Value })
    }
    $reserveValue = [string]$state.reserve.score
    $section.text = [regex]::Replace($section.text, '(?m)^(\| 비상준비금 \| )[^|]+(\|.*)$', [System.Text.RegularExpressions.MatchEvaluator]{ param($match) $match.Groups[1].Value + $reserveValue + ' ' + $match.Groups[2].Value })
    foreach ($faction in $state.factions) {
        if ($null -ne $state.rules.PSObject.Properties['scoreboard']) { continue }
        $pattern = '(?m)^\| ' + [regex]::Escape($faction.name) + ' \| [^|]+\| [^|]+\|'
        $row = '| ' + $faction.name + ' | ' + $faction.representative + ' | ' + $faction.score + ' |'
        $section.text = [regex]::Replace($section.text, $pattern, [System.Text.RegularExpressions.MatchEvaluator]{ param($match) $row })
    }
    foreach ($country in $state.foreign) {
        $pattern = '(?m)^\| ' + [regex]::Escape($country.country) + ' \|(?: [^|]*\|){11}[^\r\n]*$'
        $values = @($country.scores.PSObject.Properties | ForEach-Object { $_.Value }) + @($country.attitude)
        $row = '| ' + $country.country + ' | ' + ($values -join ' | ') + ' |'
        $section.text = [regex]::Replace($section.text, $pattern, [System.Text.RegularExpressions.MatchEvaluator]{ param($match) $row })
    }
    $row = '| 대한제국 | ' + (@($state.national.PSObject.Properties | ForEach-Object { $_.Value }) -join ' | ') + ' | — |'
    $section.text = [regex]::Replace($section.text, '(?m)^\| 대한제국 \|(?: [^|]*\|){11}[^\r\n]*$', [System.Text.RegularExpressions.MatchEvaluator]{ param($match) $row })
    foreach ($project in $state.projects) {
        $pattern = '(?m)^\| ' + [regex]::Escape($project.name) + ' \|[^\r\n]*$'
        $row = '| ' + $project.name + ' | ' + $project.phase + ' | ' + $project.due + ' | ' + $project.note + ' |'
        $section.text = [regex]::Replace($section.text, $pattern, [System.Text.RegularExpressions.MatchEvaluator]{ param($match) $row })
    }
}
Put-Property $state 'knowledge_index' @(
    foreach ($entry in $state.knowledge.PSObject.Properties) {
        foreach ($section in $entry.Value.sections) {
            [pscustomobject]@{ document = $entry.Name; id = $section.id; title = $section.title }
        }
    }
)
if ($compactMode) {
    $exportData.knowledge = $state.knowledge
    [System.IO.File]::WriteAllText($exportPath, ($exportData | ConvertTo-Json -Depth 100), $utf8)
} else {
    [System.IO.File]::WriteAllText($statePath, ($state | ConvertTo-Json -Depth 100), $utf8)
}
# 출력은 JSON만 읽으며 기존 사람용 문서 내용은 읽지 않습니다.
foreach ($entry in $documentMap.GetEnumerator()) {
    if (-not $AllowArchivedDocuments -and $entry.Value -in @('헌법.md', '중추원.md')) { continue }
    if ($Documents.Count -gt 0 -and $entry.Value -notin $Documents) { continue }
    if ($null -eq $state.knowledge.PSObject.Properties[$entry.Key]) { continue }
    $document = $state.knowledge.PSObject.Properties[$entry.Key].Value
    [System.IO.File]::WriteAllText((Join-Path $Root $entry.Value), (Join-Sections $document), $utf8)
}
if ($Documents.Count -eq 0 -or '초상화목록.json' -in $Documents) {
    $outputPortraits = if ($compactMode) { $exportData.portraits } else { $state.portraits }
    [System.IO.File]::WriteAllText((Join-Path $Root '초상화목록.json'), (ConvertTo-Json -InputObject @($outputPortraits) -Depth 100), $utf8)
}
Write-Output ('진행자료 통합·출력 완료: 문서 {0}종, 상세 항목 {1}개, 초상화 {2}명' -f $documentMap.Count, $state.knowledge_index.Count, $state.portraits.Count)
