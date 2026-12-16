---
project: <shared/project-root.md の「プロジェクト名」で決めた名前>
git_remote: https://github.com/user/repo.git
branch: feature/xxx
updated: YYYY-MM-DDTHH:mm:ss
tags:
  - shared-context
---

## プロジェクト概要

（プロジェクトの簡潔な説明。既存があれば引き継ぐ）

## 現在の状態

- **ブランチ**: `feature/xxx`
- **直近のコミット**:
  - `abc1234` コミットメッセージ1
  - `def5678` コミットメッセージ2
- **未コミットの変更**: あり/なし（概要）

## 進行中の作業

各 entry は `- YYYY-MM-DD（任意の補足）: 内容` 形式で書く（日付プレフィックスが退避の基準）。完了したら括弧に `完了` を入れる（例: `- 2026-12-03（記事の公開、完了）: …`）。完了した entry は翌日以降の保存で、完了マークが無い entry も 30 日を超えると、原文のまま `.claude/context-archive.md` へ移る。未消化の `残:` は `（退避済み）` の 1 行としてここに残る（詳細は SKILL.md の「完了 entry の退避」）。

- YYYY-MM-DD: 補足なしの例。現在取り組んでいるタスクや作業の説明
- YYYY-MM-DD（午後・完了）: 補足ありの例。完了状態や時間帯を併記したいとき
- YYYY-MM-DD（記事の公開、完了）: 完了した例。残: 未消化項目（詳細: 作業ログ <パス> / commit `abc1234`）

## 判断メモ

- セッション中に行った重要な判断とその理由
- 「なぜそうしたか」が後からわかるように記録
- 環境依存・暫定の判断には、前提（確認日）と **再検討トリガー** を添える（`~/.claude/skills/shared/durable-rules.md`）
- （判断がなければこのセクションごと省略）

## 関連リポジトリ

（ホームワークスペース等、CWD の直接 git 管轄外だが関連するリポジトリを記録する。不要なら省略）

- **dotfiles (chezmoi)**: `git@host:user/repo.git`
  - source path: `/path/to/chezmoi/source`
  - 直近のコミット:
    - `abc1234` メッセージ1
    - `def5678` メッセージ2

## 重要ファイル

| ファイル | 役割 |
|---|---|
| `path/to/file` | 説明 |

## メモ

（その他、次回セッションで知っておくべきこと。なければ省略）
