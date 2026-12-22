---
name: context-load
description: '保存済みのプロジェクトコンテキスト（`.claude/context.md` / `progress.md` / `tasks.md` / `handoff.md`）を読み込み、git 状態と比較して前回の作業状態を復帰する。セッション開始時や Codex から作業を引き継ぐときに使う。読み込み専用（PR 状態の実査に gh を使う）。'
allowed-tools: Read, Glob, Grep, Bash(git:*), Bash(gh pr view:*), Bash(echo:*), Bash(basename:*), Bash(pwd)
---

# コンテキスト読み込み

`.claude/` 配下（context.md / progress.md / tasks.md / handoff.md）だけを読む project-local スキル。参照先パスの配線のみ `~/.claude/skills/shared/integrations.md`（resolver）で解決する。

起動時と compact 直後は SessionStart hook（`scripts/context-inject`）が tasks.md の Next・進行中の作業・判断メモ・保存後の git 変化を自動注入する。本スキルは PR 実査・progress.md・handoff.md まで見る詳細版。

## 手順

プロジェクトルートは `~/.claude/skills/shared/project-root.md` の規則で決める（worktree の中でも土台 = main checkout。git 外なら CWD）。git の状態の比較（2 節）は今の作業場所で行う。`{project-root}/.claude/context.md` が無ければ「コンテキストが保存されていません。`/context-save` で保存してください。」と案内して終了。

### 1. コンテキストファイルの読み込み

### 2. 現在の git 状態との比較

保存時と現在の状態を比較し、差分があれば警告する：

- **比較の前に `git fetch -q` を実行する**（読取のみで working tree は変えない）。fetch しないとローカルの追跡ブランチ同士の比較になり、cron などがリモートに積んだコミットが見えない（2026-11-05 に toto-predictor で、27 日ぶりの復帰時に origin が 9 コミット先行していたことが fetch するまで出なかった）。オフライン等で失敗したら「リモート未取得」と 1 行添えて続行し、`HEAD..@{u}` の件数を表示する
- ブランチが異なる場合: 「保存時のブランチ: `xxx` → 現在: `yyy`」（今の作業場所が土台と別の worktree なら、ブランチが違うのは当然なので警告せず「worktree `<name>`（`yyy`）で作業中」と 1 行出す）
- 未コミットの変更がある場合: 注意喚起
- 保存時以降に新しいコミットがある場合: その旨を表示
- **context.md に PR 番号が出てくる場合は、提示前に `gh pr view <番号> --json state,isDraft,reviewDecision,mergeable` で実査する**（PR の状態は他人の操作で変わる）。実査できない場合は「保存時点の記述」と明示して提示する
  - **実査するのは OPEN / 未決と読める PR だけに絞る**。「MERGED」「クローズ済み」と明記された PR は再実査しない（PR 番号が 20 件以上出るプロジェクトがある）
- **context.md・tasks.md に「未着手」「方針コメント済み」など未完了と読める Issue 番号が出てくる場合も、提示前に `gh issue view <番号> --json state,closedByPullRequestsReferences` で実査する**（実装は別の作業フォルダや他の人の手で進み、記録が追いつかないことがある。2026-11-17 に cloud-cmp のレビュー用 worktree で、PR 作成済み・クローズ済みの Issue が「未着手」のまま提示された）
  - 紐付いた PR があれば番号と状態を添えて提示する（例: `#1273 → PR #1701 OPEN`）
  - **複数件は 1 回の Bash でまとめて同時に問い合わせる**（`for n in …; do gh issue view $n … & done; wait`）。1 件約 3 秒かかり、順に問い合わせると件数に比例して遅くなる（同時なら 3 件でも約 3 秒。2026-11-17 に Windows の Git Bash で実測）。PR の実査も同じ Bash に入れてよい
  - Redmine の番号（`#97124` など）は GitHub の Issue ではないので対象外。gh が見つけられない番号は黙って飛ばす

### 3. 進捗マップの読み込み

`{project-root}/.claude/progress.md` を読み込み、進捗マップとして扱う（project-local のため外部依存なし）。

- ファイルが存在しない場合はスキップ
- 抽出した内容は提示（ステップ 6）に含める
- **8KB を超える場合は全文を出さない**。`最終更新` の最新 1 行と `## 現在地` の要点だけを要約して提示し、`⚠️ progress.md が N KB あります（全文は省略）。最終更新行の積み上がり・完了済み経緯の滞留を確認してください` を 1 行添える。**省略したことを必ず明示する**
- 後方互換: `.claude/progress.md` がなく、かつ `{project-root}/CLAUDE.md` に `## 進捗マップ` セクションがある場合は、そこから抽出する（旧形式）

### 4. 作業キューの読み込み

resolver の `project_task_store`（既定 `<project-root>/.claude/tasks.md`）を読み、`## Next` / `## Waiting` / `## Someday` のタスクを抽出する。これは `context-save` が前回セッションで保存した「次にやること」で、セッション開始時に即座に見えるようにするのが目的。

- `project_task_store` が空 / ファイルが存在しない場合はスキップする（スキップした旨も出さない）
- `## Waiting`（返事・投稿待ち）は 3 件まで出し、超えたら「ほか N 件」と添える。見出しが無ければ何も言わない
- `## Someday`（条件待ち・保留）のタスクには 💤 マーカーを付けて Next と区別する
- ファイルはあるが Next / Someday が 0 件で handoff の次の一手も無い場合は「次にやること: なし」と表示する
- **Next は上位 3 件まで出し、超える分は総件数だけ出す**（`（ほか N 件）`）。Someday は条件待ちのものだけ「待ち・未解決」に出す。tasks-format.md の件数目安を超える場合は、末尾の警告に `⚠️ Next が N 件あります。タスクでない行が混ざっていないか棚卸しを検討してください` を 1 行添える
- `## Next` / `## Waiting` / `## Someday` で `@added:` が tasks-format.md「登録日と期間」の期間より前の行を数え、0 件でなければ同節の文言で 1 行添える（Someday の分も含む）
- フォーマット規約は `~/.claude/skills/shared/tasks-format.md`（context-save と同じ SSOT）

### 5. 引き継ぎメモの読み込み（handoff.md）

`{project-root}/.claude/handoff.md` を読む。これは `context-save` が毎回書き出す「他のエージェントへ作業を渡すとしたら何を伝えるか」のメモで、Claude ↔ Codex の往復（agent handoff）の受け取り口にあたる。

- ファイルが存在しない場合はスキップし、提示の該当セクションごと省略する
- **`from` が自分と異なる場合**（Claude が読んでいて `from: codex` 等）は「**⚠️ codex からの引き継ぎ**」として提示の**冒頭**に出す。相手が残した negative results を読まずに作業を始めると同じ轍を踏むため、他のどのセクションより先に見せる
- **`from` が自分と同じ場合**は独立セクションにせず、「次の一手」「未解決」だけを提示の「次にやること」「待ち・未解決」に混ぜる（相手からの指示と誤読させないため、codex の見出しは付けない）
- `## 未解決・詰まっている点` が `なし` 以外なら「待ち・未解決」に出す
- **`at` が 7 日より古い場合**は `（N 日前の引き継ぎです）` と添える。揮発情報なので古いものは前提が変わっている可能性が高い
- **整合チェック**: `handoff.md` の `at` と `context.md` の `updated` が **10 分以上**離れている場合だけ、`⚠️ context.md と引き継ぎメモの保存時刻が N 分ずれています（新しいのは <ファイル名>）。古い側の記述が実態とずれている可能性があります` と 1 行添える。両者は `context-save` が続けて書くので、数分の差は正常。大きくずれるのは片方だけが手で書かれた・保存が途中で止まった場合など

### 6. コンテキストの提示

**端的に出すのが既定**（ユーザー判断 2026-11-17）。詳細はユーザーが聞いたときに context.md 等から該当部分を出す。読んだ内容をすべて並べるのではなく、「次に何をするか」が一目で分かることを優先する。

```
## 前回のコンテキスト（YYYY-MM-DD HH:mm / <ブランチ>）

### ⚠️ codex からの引き継ぎ（from が自分と異なる場合のみ・最上部）
- **topic**: （1 行）
- **未解決**: （1 行ずつ）
- **試して駄目だったこと**: （1 行ずつ。相手の negative results なので省かない）
- **次の一手**: （1 行）

**次にやること**: （1〜2 行。tasks.md の Next と handoff の「次の一手」をまとめる）

**待ち・未解決**
- （tasks.md の Waiting・handoff の未解決・Someday の条件待ち。1 行ずつ、3 件まで、超えたら「ほか N 件」）

**PR**: #番号 状態（実査 / 保存時点の記述）
**変化**: なし / （保存後のコミット・ブランチ差・未コミット・リモート先行を 1 行で）

⚠️ （警告。1 件 1 行、末尾にまとめる）
```

- **出さないもの**: 空・該当なしのセクション（「progress.md なし（スキップ）」のような報告もしない）、自分が書いた handoff の「試して駄目だったこと」「仮説」「再現手順」、完了済みの作業、プロジェクト概要、コミットハッシュ・計画ファイルのパス・Issue コメント ID（次の作業に必須なものを除く）
- **各項目は 1 行**。経緯・理由は書かない（聞かれたら出す）
- progress.md がある場合は `## 現在地` の要点を「次にやること」に 1 行で織り込む
- PR が複数あるときは「PR」行に `#A 状態 / #B 状態` と並べる。0 件なら行ごと省く
- 自分が書いた handoff は独立したセクションにせず、「次にやること」「待ち・未解決」に混ぜる
- 間引いた（「ほか N 件」）ことは必ず明示する

## 注意事項

- **読み込み専用**。context.md・progress.md・tasks.md・handoff.md を変更しない（タスクの追加・`[x]` の整理・引き継ぎメモの更新はいずれも `/context-save` の担当）
- **handoff.md の消化状態は記録しない**。読んだことを示す `status: consumed` のようなフィールドは持たない設計で、次に `/context-save` が走ったときの上書きで自然に入れ替わる（読み込み専用の本スキルは書き戻せないため、状態を持たせると必ず腐る）
- **複数 writer 前提で読む**（`~/.claude/skills/shared/multi-writer.md`）。未知の frontmatter キー・見出しは提示から黙って落とさず、末尾で「その他のセクション」として言及する。`tags: claude-context` が無いファイルも正常として読む
