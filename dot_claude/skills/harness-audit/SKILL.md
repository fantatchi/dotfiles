---
name: harness-audit
description: '週次点検。CLAUDE.md 監査（モデルが変わったときは指示文の見直しも）・memory の陳腐化・スキルの利用実績・判断メモ圧縮（自動適用）・許可の摩擦を 1 回で回す。`/harness-audit memo` で判断メモ圧縮だけを単独実行。手動 `/harness-audit` 専用（自動起動しない。週次の通知は claude-md-audit-reminder hook が出す）。'
disable-model-invocation: true
argument-hint: "[memo]"
allowed-tools: Read, Edit, Write, Glob, Grep, Bash, Skill
---

# Harness Audit: 週次点検

周期で回す点検をまとめたもの。セッション単位の振り返り（CLAUDE.md への知見の追記・スキルの洗練）は `/session-review` が担当する。

## 起動と実行範囲

| 起動 | 実行するフェーズ | `last_audit` 更新 |
|---|---|---|
| `/harness-audit` | 1〜5 すべて | する（最後に） |
| `/harness-audit memo` | 4 だけ | しない |

引数が `memo` 以外なら、全フェーズで実行してよいか一言確認する。

## 実行順

1. **Phase 4 を先に実行して自動適用し、結果を報告する**（確認は取らない。理由と安全策は `references/memo-compaction.md`）
2. `memo` 指定ならここで終了
3. Phase 1〜3 と 5 の提案を集め、**1 回にまとめて提示**して、適用する項目を選んでもらう（全部 / 一部 / スキップ）
4. 選ばれた項目を適用し、`last_audit` を更新する

## フェーズ

### Phase 1: CLAUDE.md 監査

`/claude-md-management:claude-md-improver` に委譲する。対象は 3 つ:

- グローバル: live の `~/.claude/CLAUDE.md` を編集し、`chezmoi re-add ~/.claude/CLAUDE.md` で source に反映する（スキルと同じ運用。source を直接編集して apply する手順は 2026-09-02 に廃止）
- Codex のグローバル: live の `~/.codex/AGENTS.md`（CLAUDE.md をほぼ写した二重管理。Codex 版 harness-audit は判断メモ圧縮しか持たないので、ここで見る）。CLAUDE.md 側に入れた変更が AGENTS.md に写っているか、ずれも提案に含める。編集後は `chezmoi re-add ~/.codex/AGENTS.md`
- 今いるプロジェクトの `./CLAUDE.md`（あれば）

監査の基準は memory `feedback_claude-md-audit-cant-know`（モデルが知り得ないことだけ残す）。あわせて、暫定・環境依存なのに前提も確認日も無い規則と、確認日から 3 か月以上経った規則を拾い、今も正しいかを 1 行の問いとして出す（判定はユーザー。書き方は `~/.claude/skills/shared/durable-rules.md`、memory 側の同じ観点は `references/memory-staleness.md` の 4）。

あわせて、前回の監査以降に `/insights` が記録したセッションごとの摩擦も材料にする。既存の規約と突き合わせ、手当てが無いものや再発したものだけを提案に足す（手順は `references/insights-friction.md`）。

**モデルが変わったとき**: 今のモデルをまだ監査していなければ、`references/model-fit.md` を読んで、指示文がそのモデルに合っているかも見る。監査済みなら 1 行で済ませる。モデルごとの修正方針は公式の最新版を正とし、本スキルには書き写さない。

### Phase 2: memory の陳腐化

手順は `references/memory-staleness.md`。提案のみで、適用は手順 3 の選択に従う。

### Phase 3: スキルの利用実績

手順は `references/skill-usage.md`。`node ~/.claude/scripts/skill-usage.js` の出力から撤去候補を出す。あわせて、live にだけ残ったスキルと Codex 側にしかないスキル（消し残し）も同ファイルの手順で拾う。提案のみ。

### Phase 4: 判断メモ圧縮（自動適用）

手順は `references/memo-compaction.md`。resolver `~/.claude/skills/shared/integrations.md` の `memory_promotion` が `on` でなければ skip し、「Phase 4 → スキップ（memory_promotion off）」と明示する。

### Phase 5: 許可の摩擦

手順は `references/permission-friction.md`。組み込みの `/fewer-permission-prompts` を書き込みなしで呼び、allowlist に足す案を、settings.json と settings.local.json のどちらに置くかを添えて出す。提案のみ。

## 一括提示の形式

```
Harness Audit

Phase 4: 判断メモ圧縮（適用済み）
  昇格 1（feedback_xxx.md）/ 統合 1 / 退避 2 / 残置 5 → 退避先: 20_log/202611/....md

Phase 1: CLAUDE.md 監査
  - （claude-md-improver の提案）
  - （insights 由来・11-18）古い作業ログを根拠に「未確認」と答えた → 案

Phase 2: memory の陳腐化
  - reference_xxx.md: 本文の `scripts/foo.sh` が存在しない → 削除 or 更新

Phase 3: スキルの利用実績（観測 N 日・M 台分）
  - foo-skill: 0 回 → 撤去候補（参考）
  - 消し残し: .claude/skills/foo → 削除

Phase 5: 許可の摩擦
  - Bash(foo *)（12 回）→ settings.local.json

適用する項目を選んでください（全部 / 一部 / スキップ）
```

## last_audit の更新（全フェーズ実行時のみ）

適用が終わったら（全部スキップでも点検自体は済んだので更新する）、`~/ObsidianVault/00_meta/claude-state.md` の frontmatter を Edit で更新する:

- `last_audit:` を `date +%s` の出力に
- `last_audit_at:` を `date -Iseconds` の出力に
- `audited_models:` は、Phase 1 でモデルの見直しを終えたときだけ、今のモデル ID を足す（`references/model-fit.md`「記録」）

Windows（PowerShell）では `[DateTimeOffset]::UtcNow.ToUnixTimeSeconds()` と `Get-Date -Format 'yyyy-MM-ddTHH:mm:sszzz'` を使う。Vault が無ければ `date +%s > ~/.claude/state/claude-md-audit/last-audit.txt`（そのマシンでだけ有効）。これで claude-md-audit-reminder hook の週次通知が止まる。

## 編集後の反映（MUST）

`~/.claude/` 配下（CLAUDE.md・skills・docs・scripts）を編集したら `chezmoi re-add <path>`（新規ファイルは `chezmoi add`）で source に反映し、`chezmoi diff` で残りが無いことを確かめる。memory ディレクトリ（`~/.claude/projects/*/memory/`）は chezmoi の管理外なので反映は不要。
