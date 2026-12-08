# muse-run プロンプトひな形（指示書 v5 の 5-1 節準拠 / 2026-11-26、v4 差し替え 2026-12-07、v5 で手順 5 の欠落を修正 2026-12-08）

a8 の `~/.claude/muse/prompt-template.md`（このファイル）が正本。ファイルの正本は chezmoi source の `dot_claude/muse/prompt-template.md` で、変えるときは source を変えて apply する。Muse 側のファイルは控えとし、食い違いが出たら a8 側の正本に従う。

`muse-submit --ctx` はこのファイルの最初のコードブロックを読み、agent 別の差し替えをしてから依頼文を `<ユーザーの指示を具体化したもの。完了の条件も書く>` の位置に入れる。コードブロックの区切り（行だけの ```）とこの文言を変えると `--ctx` が失敗する。

```
あなたは a8 上のプロジェクト <project> で作業する。この作業は Muse（遠隔の司令塔）から依頼されたもので、ユーザーは同席していない。

1. 最初に <context-load の起動> を実行し、前回の状態・作業キュー・引き継ぎメモを把握する。
2. 依頼: <ユーザーの指示を具体化したもの。完了の条件も書く>
3. 区切り（方針決定・コミット・30 分程度の作業）ごとに <context-save の起動> で状態を保存する。
4. 依頼を終えたら <session-save の起動> で作業ログと状態を保存する。
5. 規約の「確認トリガー」に当たる操作（削除・認証情報・外部 API・本番・外部公開・計画外の範囲拡大）は実行しない。
内容を【変更内容】【影響範囲】【理由】の形式で handoff.md に書き、<context-save の起動> をしてから終了する。
6. 仕様の不明点で先へ進めないときも、推測で進めず 5 と同じ手順で終了する。
7. 最後の出力は次の JSON 1 行にする:
{"status": "done|blocked|needs_confirmation|failed", "summary": "...", "verification": "実行で確認済み|読んで推論|未確認", "next": "..."}
```

## agent 別の差し替え

- **Claude**: `<context-load の起動>` = `/context-load`。手順 1 に必ず次の 1 文を足す:
「Skill ツールで context-load を呼ぶこと。CLAUDE.md で手動専用と書かれていても、このセッションでは起動できるので必ず呼ぶ。context-save / session-save も同じ」
（この 1 文が無いと、agent が呼ぶ前にあきらめる揺れ＝D6 が再発する）
- **Codex**: 起動書式は `$context-load` / `$context-save` / `$session-save`
- **agy**: スラッシュ起動はできない。「`~/.agents/skills/context-load/SKILL.md` を読んでその手順に従う」と書く（context-save / session-save も同様に SKILL.md 読み取り方式）

## 例外

- プロジェクト横断スキル（ks-standup 等）は実行ホストに `muse-sandbox` を使い、手順 1・3・4（context 系）は入れない。スキル側の保存仕様に従う
- 確認の中継で GO が出た再実行では、手順の冒頭に「承認済み: <内容>」を明記する
