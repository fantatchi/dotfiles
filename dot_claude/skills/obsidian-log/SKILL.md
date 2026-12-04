---
name: obsidian-log
description: 'セッション中の作業内容を Obsidian Vault に単発で記録する。「作業ログだけ残して」「単発でログ記録」「Obsidian に作業メモ追記」といった依頼で使う。作業ログ + コンテキスト保存をまとめて行うなら `/session-save`、「今日のまとめ」は obsidian-daily。'
argument-hint: '[タグ...]'
allowed-tools: Read, Write, Glob, Bash(echo:*), Bash(mkdir:*), Bash(date:*), Bash(git:*), Bash(basename:*)
---

# 作業履歴の記録

**主資源と連携**: Vault パスは resolver `~/.claude/skills/shared/integrations.md` の `vault` から `vault-init.md` 経由で解決する。Vault が無い環境では `vault-init.md` 1 節の案内で終了する（standalone フォールバックは無い）。

## 書き出し先・ファイル名

`~/.claude/skills/shared/vault-init.md` の手順に従うこと（サブディレクトリ名は resolver `vault_dirs.log`、既定 `20_log`）。タイトル部分は「簡潔な作業概要」にする。

## 引数の扱い

$ARGUMENTS が渡される。

- スペース区切りでそれぞれを tags に追加する
- 例: `/obsidian-log backend auth` → tags: claude-log, backend, auth, ...
- 引数が空の場合は `claude-log` のみ＋自動生成タグ

## タグの自動生成

引数のタグに加え、作業内容から関連タグを自動生成して追加する。

- 使用した言語・フレームワーク（例: typescript, react, python）
- 作業の種類（例: bugfix, refactor, feature, docs, config）
- 対象領域（例: api, ui, db, auth, test）

ルール：
- `claude-log` は常に含める
- 引数タグ＋自動生成タグの合計が最大5個になるようにする（claude-log は数に含めない）
- 引数タグを優先し、残り枠を自動生成で埋める

## 出力フォーマット

`./template.md` のフォーマットに従って書き出すこと。

### 対話記録の書き方ルール

- ユーザーの指示は `> **指示**:` で始め、ブロック引用で囲む
- 指示は正確な原文でなくてよい。意図が伝わる要約で十分
- 1つの指示とそれに対する対応を1つの `### #N` にまとめる
- 各ペアのタイトルは「何についてのやり取りか」を簡潔に
- 「方針」は判断を伴う場合のみ。単純作業では省略可
- 「判断メモ」は後から読んで理由がわかるように書く
- ペア間は水平線（---）で区切る
- 雑談や短い確認のやり取りは1つのペアにまとめてよい
- エラーや試行錯誤もそのまま書く

## 注意事項

- **同一セッションのログが既にある場合は、新規作成せず既存ファイルへ追記する**。判定は「その日の `<vault>/<vault_dirs.log>/YYYYMM/` に、同じセッションで自分が書いたログがあるか」。**同じ日でも別セッションのログは対象外**で、frontmatter の `project` と `## 概要` で見分ける。迷ったら新規作成する（別セッションの記録に混ぜる方が復元しづらい）。**同じセッションでも日付が変わったら新規作成する**（ログは日付のフォルダとデイリーサマリーで日ごとに読まれるため。前日のファイルに追記すると、その日の作業として拾われない）。追記は新しい `### #N` の対話ペアで、あわせて `## 残課題`・`## 概要` を現時点の内容に更新する。ファイル名（タイムスタンプ）は変えない
- 見出しの時刻（`### #N HH:MM —`）は、その時刻が確かなとき（`date` で取った今の時刻など）だけ付ける。過去のやり取りの時刻は推測で埋めない
- `## 残課題` はチェックボックス（`- [ ]`）にしない。次にやることの正本は `.claude/tasks.md`（context-save が書く）で、ログ側は閉じる手段がなく溜まるだけになるため（2026-11-06 時点で未完了 1,523 個）
- 対話記録のうち「判断メモ」と試行錯誤は削らない。context-save が「削除した経緯の正本は作業ログ」として当てにしている
- frontmatter の `source: claude-log` / `generation: 0` は固定（再帰要約劣化対策のメタ。セッション原文に近い記録なので一次情報扱い）
- `<プロジェクト名>` は土台（`~/.claude/skills/shared/project-root.md` の「規則」）の `.claude/context.md` の `project:` を使う。context.md が無ければ `~/.claude/skills/shared/project-root.md` の「プロジェクト名」の規則で出した名前を確認なしで使う（session-save 経由なら、そこで確認済みの名前）
- frontmatter の `project` は `"[[<プロジェクト名>]]"` の **wiki-link 形式** で書くこと。Graph View は frontmatter のリンクプロパティだけをエッジとして認識し、ダブルクォートは YAML の flow sequence 誤解を防ぐため。複数プロジェクトに跨る場合も 1 つの link にしてよい
