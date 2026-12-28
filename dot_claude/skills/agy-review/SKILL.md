---
name: agy-review
description: 'Antigravity CLI（agy）の Gemini に、差分の外との整合（呼び出し元・同じ処理を持つ別箇所・PR / Issue の仕様・テスト）を読取専用でレビューさせ、Claude が裏取りして提示する。`/codex:adversarial-review`（差分そのものを攻撃的に見る）とは別の角度。`/agy-review [<base-ref> | PR 番号]` で明示呼び出しする（自動発火しない）。'
argument-hint: '[<base-ref> | PR 番号]'
disable-model-invocation: true
allowed-tools: Read, Grep, Bash(git:*), Bash(gh:*), Bash(bash:*), AskUserQuestion
---

# agy-review — Gemini による「差分の外との整合」レビュー

`agy -p`（headless）を、手を加えずに Claude Code から呼ぶ。Antigravity の規約 6 条・FAQ が 2026-12 から許可している使い方（OAuth トークンを抜き出して使うのは禁止のまま）。agy の結果はそのまま見せず、Claude が実際のコードで裏を取ってから出す。

## 1. 対象を決める

作業場所のリポジトリのルートを `<repo>` とする（`git rev-parse --show-toplevel`）。

- 引数なし: `<base>` = `origin/HEAD`、`<head>` = `HEAD`
- `<ref>`: `<base>` = その ref、`<head>` = `HEAD`
- PR 番号: `gh pr view <n> --json baseRefName,headRefOid,title,body` で取り、`git fetch origin <baseRefName> <headRefOid>` してから `<base>` = `origin/<baseRefName>`、`<head>` = `headRefOid`。本文を `title` と合わせて一時ファイルに書き、`<context>` にする。本文が `#<Issue>` を挙げていれば、その Issue の本文も足す（`gh issue view <n> --json title,body`）

対象はコミット済みの差分だけ。`git status --porcelain` に追跡ファイルの変更があれば「未コミットの変更は対象外」と 1 行添える。

## 2. 会社のリポジトリなら送る前に確認する

`git -C <repo> remote get-url origin` の持ち主が `ks-kentem` か `kentem-*` なら、送る前に AskUserQuestion で確認する（ユーザー判断 2026-12-02。agy は個人の Google アカウントでログインしており、会社の Workspace アカウントは Antigravity のプラン対象外のため）。

- 問い: 「<repo 名> の差分と関連ファイルを、個人の Google アカウント経由で agy（Gemini）に送ってよいですか？」
- 「送らない」なら、ここで終える
- 「送る」と答えたときだけ、3 節のコマンドの先頭の引数に `--company-approved` を付ける。付けないとスクリプトが何も送らずに終了コード 4 で止まる（確認を飛ばしたときの歯止め。2026-12-28 追加）。4 が返ったら、自分の判断で付け直さず、この節の確認に戻る。前回の承認は次の実行に使い回さない

## 3. agy を実行する

```bash
bash ~/.claude/skills/agy-review/scripts/run-agy-review.sh [--company-approved] <repo> <base> <head> [<context>]
```

- `run_in_background: true` で実行し、完了の通知を待つ（数分かかる）
- スクリプトは `<head>` を `git archive` で使い捨てのフォルダへ書き出し、その中で agy を動かす（作業ツリーには触れない）。書き出しから `.agents/` を消し、リポジトリ内の hooks・MCP 設定が読まれないようにする
- 権限は `--settings` の deny で、ファイルの書き込み・シェル・URL・MCP を止める。読み取りだけ通る（2026-12-02 に実行で確認）。`--mode` は付けない（`default` は無効な値）
- モデルは `gemini-4-neon-high` に固定する（agy は Claude も選べるので、固定しないと Claude と視点が重なる）。変えるときは環境変数 `AGY_REVIEW_MODEL` を使う
- 終了コードが非 0 なら、stderr と envelope の `status` を見せて終える。直さずに 2 回目は投げない

## 4. 裏取りして提示する

envelope の `structured_output`（`summary` / `findings[]` / `denied_actions[]`）を読む。

- findings を 1 件ずつ、`file:line` を Read して確かめる。`evidence` の引用が実物と一致しない、または主張が成り立たないものは落とす
- 残ったものに、重要度の Prefix（CRITICAL / HIGH / MIDDLE / LOW。定義は `~/.claude/CLAUDE.md`「レビュー時の Prefix」）を付けて会話に出す。agy の severity はそのまま使わず、裏取りの結果で決め直す
- 落としたものも、理由を付けて 1 行ずつ添える
- `denied_actions` が空でなければ、「agy がこの操作を試みて拒否された」と添える（拒否は stderr には出ず、ここに書かれる）
- ファイルには保存しない。修正もしない（直すかどうかはユーザーが決める）
- 検証レベル: 残した指摘は「コードを読んで確認」、agy が出しただけで裏取りしていないものは出さない
