---
name: session-save
description: セッションの作業ログ記録とコンテキスト保存をまとめて実行する。「作業を保存して」「セッション終わり」「まとめて保存」といった依頼で使う。
---

# セッション保存

作業ログの記録（obsidian-log）とコンテキスト保存（context-save）をまとめて実行する **orchestrator**。

**設計（orchestrator）**: `obsidian-log` と `context-save` の SKILL.md を読み、各手順をこのセッション内で順番に適用する。書き出し先・フォーマット・競合検出・ローテーション等の正本は各サブスキル側とし、本ファイルでは再記述しない。連携先が無い場合の skip / フォールバックも各サブスキルの規定に従う。

## 実行順序

### ステップ 0: プロジェクト名の確認（context.md が無いときだけ）

`<土台>/.claude/context.md` が無ければ、`~/.claude/skills/shared/project-root.md` の「プロジェクト名」の手順で名前を決めて確認する。ステップ 1 の作業ログが先に名前を使うため、ここで聞いておき、obsidian-log と context-save はこの名前を使う（context-save は再確認しない）。名前は args で渡さず、会話の中で確定した名前を使う（obsidian-log の args はタグになる）。context.md があれば何もしない。手順を持たない orchestrator の唯一の例外で、2 つのサブスキルに同じ名前を使わせるためにここで聞く。

### ステップ 1: 作業ログの記録（obsidian-log）

obsidian-log は Vault を主資源とする「Vault 連携専用」スキルで、Vault が無いと起動しても案内終了するだけなので、ここだけ先読み skip 判定をする:

1. resolver `~/.claude/skills/shared/integrations.md` を Read し `vault` を確認する（path 系キー：`vault` が空・未設定、または指すパスが不在 → 無効）
2. `vault` が有効 → `~/.agents/skills/obsidian-log/SKILL.md` を読み、その手順を実行する（引数はユーザー指定のタグがあれば渡す）
3. `vault` が無効 → このステップを skip し、完了報告で「作業ログ: skip（Vault 未設定/未配置）」と明示する

### ステップ 2: コンテキスト保存（context-save）

`~/.agents/skills/context-save/SKILL.md` を読み、その手順を無条件で実行する。context-save 自身が `.claude/context.md` と `.claude/tasks.md`（作業キュー）の保存で完結し、progress.md 更新・MEMORY 昇格提案などの連携は内部で resolver を見て自己 degradation する。詳細は context-save SKILL.md 側を正本とする。

### ステップ 3: Linear 同期（linear-sync）［参照キー: linear_sync］

context-save が tasks.md を書き終えた後に、resolver の `linear_sync` が `on` なら次を 1 回だけ実行する（off・未設定なら skip）:

```bash
python3 ~/.claude/scripts/linear-sync.py --project-root <土台>
```

- 出力は 1 行（`Linear 同期: …`）。**終了ステータスに関係なく、結果をそのまま完了報告に載せて終わる**。失敗しても再試行・修正をしない（同期はおまけで、保存の成否に含めない。詳細はスクリプトのログ）
- サンドボックスで外部へ通信できない環境では `失敗（…接続失敗…）` が返る。承認を求めて再実行はせず、その 1 行を報告して終える
- 1 行に `Linear 側で完了 N 件: …` が含まれていたら、完了報告でそのタスクを挙げ、tasks.md で `[x]` にするかユーザーに確かめる。自分の判断で tasks.md を書き換えない（tasks.md が正本。`[x]` にした行は次の保存で Done へ移り、Issue は完了のまま対応表から外れる）
- 対応表・API キーが無い環境・プロジェクトでは `skip（…）` を返すだけ。設定方法・同期の規則はスクリプト冒頭の docstring が正本

### ステップ 4: 完了報告

各サブスキルの結果をまとめ、skip があれば内訳も明示して報告する：

```
セッションを保存しました:
- 作業ログ: {ログファイル名}        ← skip した場合は「skip（Vault 未設定/未配置）」
- コンテキスト: .claude/context.md / tasks.md / handoff.md（内訳は context-save の報告のとおり）
- Linear: {linear-sync の 1 行}      ← skip した場合は「skip（linear_sync off）」
```

## 注意事項

- orchestrator はサブスキルの手順を順に適用する。ステップ 1（obsidian-log）が skip / 失敗しても、ステップ 2（context-save）以降は実行する
- ステップ 3（Linear 同期）は context-save の後に置く（更新後の tasks.md を送るため）。失敗しても保存は完了扱い
- 各ステップの詳細な仕様・degradation は個別のサブスキル定義（`obsidian-log` / `context-save`）が正本。本ファイルでは再記述しない
- サブスキルによる共有正本（context.md / progress.md / .claude/tasks.md）への書込みは `~/.claude/skills/shared/multi-writer.md` の複数 writer 書込みプロトコルに従う（規定はサブスキル側 SKILL.md / tasks-format.md が正本。orchestrator は再記述しない）
- 同セッションの作業ログが既に存在する場合に新規作成せず上書き更新するかどうかは obsidian-log 側の責務（本 orchestrator は関与しない）
