# Claude Code 設定ファイルの使い分け

`~/.claude/settings.json` と `~/.claude/settings.local.json` は Claude Code がマージして読む。新しい permission や設定を追加するときはどちらに書くかを必ず判断する。

- **settings.json（chezmoi 管理、全マシン共通）**: hooks（すべて `run-hook.js` ラッパー経由）・プラグイン有効化・UI / 挙動の共通設定・全マシンで必要な permissions（基本 Bash 系、`deny` の secrets 系）
- **settings.local.json（chezmoi 管理外、マシン固有）**: `model` / `modelSettings` 指定（`/model` や effort 変更は settings.json 側に書き戻すので、見つけたら local へ移す）・プロジェクト固有 permissions・マシン固有の MCP / WebFetch permissions・特定 PC のパスを含む permissions・マシン固有の `env`
- 迷ったら settings.local.json。後で全マシンで必要と分かったら settings.json に昇格させる（local から削除 → settings.json に追記 → `chezmoi re-add`）

## secrets を設定ファイルに書かない理由

会話に貼った値は入力履歴 `~/.claude/history.jsonl` と会話記録 `~/.claude/projects/*/*.jsonl` に残る。`settings.local.json`（`~/.claude/` と `<project>/.claude/` のどちらも）の `env` に素のリテラルで書いた値も同じ経路で残りうるうえ、バックアップ・同期経路で漏れる。secrets は OS の資格情報マネージャ / 環境変数経由で渡し、設定ファイルにはキー名のみ書く。

## AGENTS.md を読ませない設定

Claude Code が AGENTS.md（Codex・agy 用）を CLAUDE.md と二重に読まないよう、settings.json の `pluginConfigs` で内蔵プラグイン `cc-plugin-agents-md@builtin` の `instructionFiles` を `claude-md` にしている（2026-12-05）。既定の `claude-md-or-agents-md` だと、CLAUDE.md が無いフォルダ（`~` 自身など）で AGENTS.md がプロジェクト指示として読まれる。AGENTS.md しか持たないリポジトリを扱うようになったら見直す。

`~/AGENTS.md`（`~/.gemini/AGENTS.md` へのリンク）は 2026-12-05 に削除した。agy は `~/.gemini/AGENTS.md` を全体ルールとして直接読み、Codex は `~/.codex/AGENTS.md` を読むので不要で、`~` で起動すると同じ規約が二重に入っていた。
