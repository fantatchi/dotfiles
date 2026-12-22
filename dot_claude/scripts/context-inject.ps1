# context-inject.ps1 - SessionStart hook (Windows, matcher: startup|compact)
#
# 起動時と compact 直後に、「保存後の git 変化」「handoff.md の要約」と .claude/context.md / tasks.md の要点を
# plain stdout で出力する。仕様・意図は context-inject.sh のヘッダを参照（.sh が SSOT）。
# stdin を UTF-8 で読む理由は context-save-reminder.ps1 のヘッダ参照（PS 5.1 の cp932 罠）。

$ErrorActionPreference = 'SilentlyContinue'
$ProgressPreference = 'SilentlyContinue'
[Console]::OutputEncoding = [System.Text.UTF8Encoding]::new()

$maxChars = 5800
# セクションごとの上限（字）。値と意図は context-inject.sh を参照
$nextChars = 1200
$wipChars = 2000
$decisionChars = 1500
$scriptDir = $PSScriptRoot
if (-not $scriptDir) { $scriptDir = Join-Path $env:USERPROFILE '.claude\scripts' }
$tools = Join-Path $scriptDir 'context-tools.js'
# node の有無は 1 回だけ調べる（Get-Command の検索失敗はモジュール探索で遅いため。2026-12-03 のレビューで実測）
$useTools = [bool](Get-Command node -ErrorAction SilentlyContinue) -and (Test-Path -LiteralPath $tools)

$source = ''
try {
    $reader = New-Object System.IO.StreamReader([Console]::OpenStandardInput(), (New-Object System.Text.UTF8Encoding($false)))
    $stdinText = $reader.ReadToEnd()
    if ($stdinText) {
        $json = $stdinText | ConvertFrom-Json -ErrorAction Stop
        if ($json.PSObject.Properties.Match('source').Count -gt 0) { $source = [string]$json.source }
    }
} catch {}

$repoRoot = (& git rev-parse --show-toplevel 2>$null)
$inGit = [bool]$repoRoot
if (-not $inGit) { $repoRoot = (Get-Location).Path }
# .claude/ の正本は土台（main checkout）に置く（skills/shared/project-root.md）。git の比較は今の作業場所で行う
$workRoot = $repoRoot
if ($inGit) {
    $wt = @(& git worktree list --porcelain 2>$null)
    if ($wt.Count -ge 1 -and $wt[0] -like 'worktree *' -and -not ($wt.Count -ge 2 -and $wt[1] -eq 'bare')) {
        $hub = $wt[0].Substring(9)
        if (Test-Path -LiteralPath $hub) { $repoRoot = $hub }
    }
}
$contextFile = Join-Path $repoRoot '.claude/context.md'
$tasksFile = Join-Path $repoRoot '.claude/tasks.md'
$handoffFile = Join-Path $repoRoot '.claude/handoff.md'
if (-not (Test-Path -LiteralPath $contextFile)) { exit 0 }

# `## <name>` 見出しから次の `## ` 見出しの直前までを返す（見出し行は含めない。大文字小文字も区別する）
function Get-Section([string]$file, [string]$name) {
    $lines = Get-Content -LiteralPath $file -Encoding UTF8
    $on = $false
    $buf = New-Object System.Collections.Generic.List[string]
    foreach ($l in $lines) {
        if ($l -match '^## ') {
            if ($on) { break }
            if ($l -ceq "## $name") { $on = $true; continue }
        }
        if ($on) { $buf.Add($l) }
    }
    return ($buf -join "`n").Trim("`r", "`n", ' ')
}

# セクションを entry 単位で上限まで返す（context-tools.js excerpt）。node が無い・失敗したら Get-Section の全文に戻す
function Get-Excerpt([string]$file, [string]$name, [int]$max) {
    if ($useTools) {
        # node の起動自体に失敗すると $LASTEXITCODE は更新されず、直前の git の 0 が残る。先に 1 を入れて全文へ戻す
        $global:LASTEXITCODE = 1
        $r = @(& node $tools excerpt $file $name $max 2>$null)
        if ($LASTEXITCODE -eq 0) { return ($r -join "`n").Trim("`r", "`n", ' ') }
    }
    return Get-Section $file $name
}

# 先頭行が --- の frontmatter から key の値を返す（引用符は外す。値が空なら空文字）
function Get-Frontmatter([string]$file, [string]$key) {
    $lines = @(Get-Content -LiteralPath $file -Encoding UTF8)
    if ($lines.Count -eq 0 -or $lines[0].TrimStart([char]0xFEFF) -ne '---') { return '' }
    for ($i = 1; $i -lt $lines.Count; $i++) {
        if ($lines[$i] -eq '---') { break }
        if ($lines[$i].StartsWith("${key}:")) {
            return $lines[$i].Substring($key.Length + 1).Trim().Trim('"', "'")
        }
    }
    return ''
}

$updatedStr = Get-Frontmatter $contextFile 'updated'
$shownUpdated = if ($updatedStr) { $updatedStr } else { '不明' }

$sb = New-Object System.Text.StringBuilder
if ($source -eq 'compact') {
    [void]$sb.AppendLine("## compact 後の再注入（.claude/context.md 最終保存: $shownUpdated）")
    [void]$sb.AppendLine('compact の要約で落ちた作業状態を補うため、保存済みの要点を再掲する。保存後の作業は要約側が正。')
} else {
    [void]$sb.AppendLine("## 前回の作業状態（.claude/context.md 最終保存: $shownUpdated）")
    [void]$sb.AppendLine('SessionStart hook による自動注入。PR の実査・progress.md・handoff.md の全文まで見るなら context-load スキル。')
}

[void]$sb.AppendLine("`n### 保存後の git 変化")
if (-not $inGit) {
    [void]$sb.AppendLine('- git 管理外')
} else {
    if ($updatedStr) {
        try {
            $updatedEpoch = ([DateTimeOffset][DateTime]::Parse($updatedStr)).ToUnixTimeSeconds()
            $commits = @(& git -c core.quotepath=false log --since="@$updatedEpoch" --oneline 2>$null)
            if ($commits.Count -gt 0) {
                [void]$sb.AppendLine("- 保存後のコミット: $($commits.Count) 件")
                foreach ($c in ($commits | Select-Object -First 5)) { [void]$sb.AppendLine("  - $c") }
            } else {
                [void]$sb.AppendLine('- 保存後のコミット: なし')
            }
        } catch {}
    }
    if (& git -C $workRoot status --porcelain -- . ':!.claude/context.md' ':!.claude/tasks.md' ':!.claude/handoff.md' ':!.claude/progress.md' ':!.claude/context-archive.md' 2>$null) {
        [void]$sb.AppendLine('- 未コミットの変更: あり')
    } else {
        [void]$sb.AppendLine('- 未コミットの変更: なし')
    }
}

if (Test-Path -LiteralPath $handoffFile) {
    $hFrom = Get-Frontmatter $handoffFile 'from'
    $hAt = Get-Frontmatter $handoffFile 'at'
    $hTopic = Get-Frontmatter $handoffFile 'topic'
    # 見出しに「未解決」「未確認」「詰ま」を含むセクションの、なし 以外の先頭 2 行と、残りの件数（見出し名は書き手で揺れる）
    $open = New-Object System.Collections.Generic.List[string]
    $on = $false
    $more = 0
    foreach ($l in (Get-Content -LiteralPath $handoffFile -Encoding UTF8)) {
        if ($l -match '^## ') { $on = ($l -match '未解決|未確認|詰ま'); continue }
        if ($on -and $l.Trim() -and $l -notmatch '^-\s*なし\s*$') {
            if ($open.Count -lt 2) { $open.Add($l) } elseif ($l.StartsWith('- ')) { $more++ }
        }
    }
    $shown = { param($v) if ($v) { $v } else { '不明' } }
    [void]$sb.AppendLine("`n### 引き継ぎメモ（handoff.md）")
    [void]$sb.AppendLine("- 書き手: $(& $shown $hFrom)（$(& $shown $hAt)）／topic: $(& $shown $hTopic)")
    if ($open.Count -gt 0) {
        [void]$sb.AppendLine('- 未解決:')
        foreach ($l in $open) { [void]$sb.AppendLine("  $l") }
        if ($more -gt 0) { [void]$sb.AppendLine("  （ほか $more 件）") }
    } else {
        [void]$sb.AppendLine('- 未解決: なし')
    }
    [void]$sb.AppendLine('- 試して駄目だったこと・仮説などの全文は /context-load で読む')
}

if (Test-Path -LiteralPath $tasksFile) {
    $next = Get-Excerpt $tasksFile 'Next' $nextChars
    if ($next) { [void]$sb.AppendLine("`n### 次にやること（tasks.md の Next）`n$next") }
    # 返事・投稿待ち。先頭 3 件と総件数だけ出す
    $waiting = @((Get-Section $tasksFile 'Waiting') -split "`n" | Where-Object { $_ -match '^- \[ \]' })
    if ($waiting.Count -gt 0) {
        [void]$sb.AppendLine("`n### 返事待ち（tasks.md の Waiting、$($waiting.Count) 件）`n$(($waiting | Select-Object -First 3) -join "`n")")
    }
}
$wip = Get-Excerpt $contextFile '進行中の作業' $wipChars
if ($wip) { [void]$sb.AppendLine("`n### 進行中の作業`n$wip") }
$decisions = Get-Excerpt $contextFile '判断メモ' $decisionChars
if ($decisions) { [void]$sb.AppendLine("`n### 判断メモ`n$decisions") }

$out = $sb.ToString().TrimEnd()
if ($out.Length -gt $maxChars) {
    $out = $out.Substring(0, $maxChars) + "`n…（$maxChars 字で打ち切り。全文は .claude/context.md / tasks.md を読む）"
}
Write-Output $out
exit 0
