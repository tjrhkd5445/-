param(
    [string]$Root = $PSScriptRoot,
    [switch]$Full,
    [switch]$ChangedOnly,
    [string[]]$Fields = @(),
    [string[]]$FactionNames = @(),
    [string[]]$CountryNames = @(),
    [string[]]$JudgementNames = @(),
    [string[]]$Documents = @(),
    [string[]]$ReporterNames = @(),
    [switch]$CheckProjects,
    [switch]$CheckReserve,
    [switch]$CheckCash
)
$timer = [System.Diagnostics.Stopwatch]::StartNew()
$all = $Full -or -not $ChangedOnly
$ErrorActionPreference = 'Stop'
$state = Get-Content -Raw -Encoding UTF8 (Join-Path $Root '판정기준.json') | ConvertFrom-Json
if ($CheckCash) {
    if ($null -eq $state.cash_system) { throw '현금체계 누락' }
    foreach ($entry in @([pscustomobject]@{country='대한제국';scores=$state.national}) + @($state.foreign)) {
        $cash=$entry.scores.현금
        if ($null -eq $cash -or $cash -lt 0 -or $cash -ne [Math]::Floor($cash)) { throw "현금 범위 오류: $($entry.country)" }
        if ($entry.scores.PSObject.Properties.Name -contains '재정') { throw "옛 재정역량 중복: $($entry.country)" }
        $income=& (Join-Path $Root '판정표자동처리.ps1') -Mode CashIncome -Industry $entry.scores.산업 -Agriculture $entry.scores.농업 -Civic $entry.scores.민심 -TradeAdjustment $state.cash_system.trade_adjustments.($entry.country) -EmergencyBurden $state.cash_system.emergency_burdens.($entry.country)
        if ($income.income -lt 0 -or $income.income -gt 14) { throw "연간순수입 범위 오류: $($entry.country)" }
    }
    if ($state.reserve.score -ne 5 -or -not $state.reserve.locked) { throw '준비금 잠금 오류' }
    $scoreText=Get-Content (Join-Path $Root '점수표.md') -Raw -Encoding UTF8
    if (-not $scoreText.Contains('| 현금 |') -or $scoreText.Contains('| 국가 | 재정 |')) { throw '현금 점수표 오류' }
    '개선방안6 현금·연간순수입·준비금·점수표 검수 완료'
    return
}
if ($null -eq $state.knowledge -and $state.schema_version -ge 3) {
    $exportData = Get-Content -Raw -Encoding UTF8 (Join-Path $Root '사람용자료보관.json') | ConvertFrom-Json
    $state | Add-Member -NotePropertyName knowledge -NotePropertyValue $exportData.knowledge
    $state.portraits = $exportData.portraits
}
$manifest = @($state.portraits)
if ($null -eq $state.knowledge -or $manifest.Count -eq 0) { throw '판정기준.json의 통합 상세 자료 또는 초상화 목록이 없습니다.' }
$settings = ($state.knowledge.settings.sections | ForEach-Object { $_.text }) -join ''
$errors = [System.Collections.Generic.List[string]]::new()
function Require([bool]$Condition, [string]$Message) { if (-not $Condition) { $errors.Add($Message) } }
function Sum-Fields($Object) { $total = 0; foreach ($p in $Object.PSObject.Properties) { $total += [int]$p.Value }; return $total }
foreach ($p in $state.national.PSObject.Properties) {
    if (-not $all -and $p.Name -notin $Fields) { continue }
    $field = [regex]::Escape($p.Name)
    Require ($settings -match "(?m)^\| $field \| $($p.Value) \|") "국정 불일치: $($p.Name)"
    Require ([int]$p.Value -ge 0 -and [int]$p.Value -le [int]$state.score_ceiling) "점수 범위: $($p.Name)"
}
if ($all -or $CheckReserve) { Require ($settings -match "(?m)^\| 비상준비금 \| $($state.reserve.score) \|") '준비금 불일치' }
foreach ($f in $state.factions) {
    if (-not $all -and $f.name -notin $FactionNames) { continue }
    $name = [regex]::Escape($f.name); $rep = [regex]::Escape($f.representative)
    Require ($settings -match "(?m)^\| $name \| $rep \| $($f.score) \|") "세력 불일치: $($f.name)"
    Require ($f.score -ge 0 -and $f.score -le 100) "세력 범위: $($f.name)"
}
foreach ($country in $state.foreign) {
    if (-not $all -and $country.country -notin $CountryNames) { continue }
    $values = @($country.scores.PSObject.Properties | ForEach-Object { $_.Value }) + @($country.attitude)
    $row = '| ' + $country.country + ' | ' + ($values -join ' | ') + ' |'
    Require ($settings.Contains($row)) "외국표 불일치: $($country.country)"
    Require ($country.attitude -ge 0 -and $country.attitude -le 100) "태도 범위: $($country.country)"
}
$domesticRow = '| 대한제국 | ' + (@($state.national.PSObject.Properties | ForEach-Object { $_.Value }) -join ' | ') + ' | — |'
if ($all -or $Fields.Count) { Require ($settings.Contains($domesticRow)) '외국표 마지막 조선 행 불일치' }
foreach ($project in $state.projects) {
    if (-not $all -and -not $CheckProjects) { continue }
    Require ($settings.Contains('| ' + $project.name + ' | ' + $project.phase + ' | ' + $project.due + ' |')) "사업 불일치: $($project.name)"
}
$ledgerTurn = if ($null -ne $state.active_ledger_turn) { $state.active_ledger_turn } else { $state.last_completed_turn }
$ledgerName = 'turn' + $ledgerTurn
$ledger = $state.ledger.PSObject.Properties[$ledgerName].Value
if ($null -eq $ledger) { throw "현재 턴 판정 원장 없음: $ledgerName" }
foreach ($p in $ledger.judgements.PSObject.Properties) {
    if (-not $all -and $p.Name -notin $JudgementNames) { continue }
    $j = $p.Value
    if ($j.mode -eq 'dc') {
        Require ((Sum-Fields $j.mods) -eq $j.modifier_total) "보정합 불일치: $($p.Name)"
        Require (($j.roll + $j.modifier_total) -eq $j.total) "최종값 불일치: $($p.Name)"
        Require (($j.total - $j.dc) -eq $j.margin) "DC 차이 불일치: $($p.Name)"
        Require ($j.roll -ge 1 -and $j.roll -le 20) "주사위 범위: $($p.Name)"
    } elseif ($j.mode -eq 'opposed') {
        if ($ledgerTurn -ge 116) {
            Require ($j.player_roll -ge 1 -and $j.player_roll -le 10) "조선 D10 범위: $($p.Name)"
            Require ($j.opponent_roll -ge 1 -and $j.opponent_roll -le 10) "상대 D10 범위: $($p.Name)"
            Require ((Sum-Fields $j.player) -eq $j.player_modifier_total) "조선 보정합 불일치: $($p.Name)"
            Require ((Sum-Fields $j.opponent) -eq $j.opponent_modifier_total) "상대 보정합 불일치: $($p.Name)"
            Require (($j.player_roll + $j.player_modifier_total) -eq $j.player_total) "조선 최종값 불일치: $($p.Name)"
            Require (($j.opponent_roll + $j.opponent_modifier_total) -eq $j.opponent_total) "상대 최종값 불일치: $($p.Name)"
        } else {
            Require ($null -eq $j.roll) "구 규정 대항판정에 주사위 발견: $($p.Name)"
            Require ((Sum-Fields $j.player) -eq $j.player_total) "조선 보정합 불일치: $($p.Name)"
            Require ((Sum-Fields $j.opponent) -eq $j.opponent_total) "상대 보정합 불일치: $($p.Name)"
        }
        Require (($j.player_total - $j.opponent_total) -eq $j.margin) "대항 차이 불일치: $($p.Name)"
    } elseif ($j.mode -eq 'confirmed') {
        Require ($j.result -eq '확정') "확정사건 결과 오류: $($p.Name)"
        continue
    } else {
        Require $false "알 수 없는 판정 방식: $($p.Name)"
        continue
    }
    $tier = if ($j.margin -ge 10) {'초성공'} elseif ($j.margin -ge 5) {'대성공'} elseif ($j.margin -ge 1) {'성공'} elseif ($j.margin -ge -4) {'실패'} elseif ($j.margin -ge -9) {'대실패'} else {'초실패'}
    Require ($tier -eq $j.result) "등급 불일치: $($p.Name)"
}
foreach ($p in $ledger.baseline.PSObject.Properties) {
    if (-not $all -and $p.Name -notin $Fields) { continue }
    $value = [int]$p.Value
    foreach ($j in $ledger.judgements.PSObject.Properties) {
        $delta = $j.Value.national_delta.PSObject.Properties[$p.Name]
        if ($null -ne $delta) { $value += [int]$delta.Value }
    }
    Require ($value -eq $state.national.PSObject.Properties[$p.Name].Value) "원장 점수 불일치: $($p.Name)"
}
Add-Type -AssemblyName System.Drawing
foreach ($portrait in $manifest) {
    if (-not $all -and $portrait.name -notin $ReporterNames) { continue }
    foreach ($kind in @('original','settings_thumbnail','report_thumbnail')) {
        Require (Test-Path -LiteralPath (Join-Path $Root $portrait.$kind)) "초상화 없음: $($portrait.name) / $kind"
    }
    $reportPath = Join-Path $Root $portrait.report_thumbnail
    if (Test-Path -LiteralPath $reportPath) {
        $bitmap = [System.Drawing.Image]::FromFile($reportPath)
        try { Require ($bitmap.Width -eq 180 -and $bitmap.Height -eq 180) "보고자 이미지 크기 오류: $($portrait.name)" } finally { $bitmap.Dispose() }
    }
}
foreach ($entry in $state.knowledge.PSObject.Properties) {
    $doc = $entry.Value
    if (-not $all -and $doc.human_file -notin $Documents) { continue }
    $body = ($doc.sections | ForEach-Object { $_.text }) -join ''
    foreach ($match in [regex]::Matches($body, '\]\(([^)]+)\)')) {
        $target = $match.Groups[1].Value
        if ($target -match '^(https?://|#)' -or $target.Contains('{')) { continue }
        $target = $target.Split('#')[0]
        if ($target -match '^/[A-Za-z]:/') { $target = $target.Substring(1) }
        if (-not [System.IO.Path]::IsPathRooted($target)) { $target = Join-Path $Root $target }
        Require (Test-Path -LiteralPath $target) "문서 링크 없음: $($doc.human_file) -> $target"
    }
}
foreach ($requested in $ReporterNames) { Require ($requested -in @($manifest | ForEach-Object { $_.name })) "초상화 미등록: $requested" }
foreach ($requested in $Documents) { Require (Test-Path -LiteralPath (Join-Path $Root $requested)) "검수 문서 없음: $requested" }
if ($errors.Count) { $errors | ForEach-Object { Write-Output $_ }; exit 1 }
$timer.Stop()
$mode = if ($all) { '전체' } else { '변경 항목' }
Write-Output "검수 통과: 제$ledgerTurn 턴 / $mode 검수 / 실제 소요 $($timer.ElapsedMilliseconds)ms"
