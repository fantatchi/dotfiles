---
name: session-save
description: 'セッションの作業ログ記録とコンテキスト保存をまとめて実行する。「作業を保存して」「セッション終わり」「まとめて保存」といった依頼で使う。'
allowed-tools: Read, Skill, Write, Edit, Glob, Bash(git:*), Bash(echo:*), Bash(mkdir:*), Bash(basename:*), Bash(date:*), Bash(pwd), Bash(chezmoi source-path), Bash(node ~/.claude/scripts/context-tools.js archive:*), Bash(python3 ~/.claude/scripts/linear-sync.py:*)
---

# セッション保存

作業ログの記録（obsidian-log）とコンテキスト保存（context-save）をまとめて実行する **orchestrator**。

**設計（orchestrator）**: 各処理の手順は持たず、`Skill` ツールでサブスキルを順に起動するだけ。書き出し先・フォーマット・ローテーション等の詳細はサブスキル側 SKILL.md が唯一の正本で、本ファイルでは再記述しない（齟齬防止）。**degradation（連携先が無いときの skip / フォールバック）は各サブスキルが内部で持つため、orchestrator は基本無条件で起動する**。例外は「起動自体が無意味になるキー」を持つサブスキルだけで、その場合のみ resolver を先読みして skip する（ここでは obsidian-log に対する `vault`）。

> `allowed-tools` はサブスキル（obsidian-log / context-save）が要求するツールの和集合。入れ子時に親の `allowed-tools` へ絞られるかはドキュメント非明示のため、権限プロンプトを抑える保険として維持する。

## 実行順序

### ステップ 0: プロジェクト名の確認（context.md が無いときだけ）

`<土台>/.claude/context.md` が無ければ、`~/.claude/skills/shared/project-root.md` の「プロジェクト名」の手順で名前を決めて確認する。ステップ 1 の作業ログが先に名前を使うため、ここで聞いておき、obsidian-log と context-save はこの名前を使う（context-save は再確認しない）。名前は args で渡さず、会話の中で確定した名前を使う（obsidian-log の args はタグになる）。context.md があれば何もしない。手順を持たない orchestrator の唯一の例外で、2 つのサブスキルに同じ名前を使わせるためにここで聞く。

### ステップ 1: 作業ログの記録（obsidian-log）

obsidian-log は Vault を主資源とする「Vault 連携専用」スキルで、Vault が無いと起動しても案内終了するだけなので、ここだけ先読み skip 判定をする:

1. resolver `~/.claude/skills/shared/integrations.md` を Read し `vault` を確認する（path 系キー：`vault` が空・未設定、または指すパスが不在 → 無効）
2. `vault` が有効 → `Skill` ツールで **obsidian-log** を起動する（引数はユーザー指定のタグがあれば渡す）
3. `vault` が無効 → このステップを skip し、完了報告で「作業ログ: skip（Vault 未設定/未配置）」と明示する

### ステップ 2: コンテキスト保存（context-save）

`Skill` ツールで **context-save** を起動する（無条件。連携の degradation は context-save が内部で行う）。

### ステップ 3: Linear 同期（linear-sync）［参照キー: linear_sync］

context-save が tasks.md を書き終えた後に、resolver の `linear_sync` が `on` なら次を 1 回だけ実行する（off・未設定なら skip）:

```bash
python3 ~/.claude/scripts/linear-sync.py --project-root <土台>
```

- 出力は 1 行（`Linear 同期: …`）。**終了ステータスに関係なく、結果をそのまま完了報告に載せて終わる**。失敗しても再試行・修正をしない（同期はおまけで、保存の成否に含めない。詳細はスクリプトのログ）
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

- ステップ 1（obsidian-log）が skip / 失敗しても、ステップ 2（context-save）以降は実行する
- ステップ 3（Linear 同期）は context-save の後に置く（更新後の tasks.md を送るため）。失敗しても保存は完了扱い
