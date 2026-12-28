# Muse 向け指示書: a8 リモート作業基盤の構築（改訂版 v5 / 2026-12-08）

> v2 改訂メモ: 初版どおりに構築・運用した結果、実環境と異なっていた点を実行結果に基づいて修正した改訂版。初版との差分と根拠は別紙「a8 ハーネス構築報告書 — 指示書との差異まとめ（2026-11-26）」に集約してある。本書では、確定した事項は確定として書き、未確認のものは未確認と明記する。
>
> v3 改訂メモ（2026-11-26、a8 側の Claude Code が v2 を a8 の実物と突き合わせて修正）:
> - `muse` 機器にタグが付いていないこと（a8 から `tailscale status --json` で確認）と、その影響を 2 節・3 節に反映した
> - `/context-load` が起動できないことがある件（D6）は、ログで原因を特定した。5-1 節のひな形を直した
> - スクリプトを chezmoi に入れたこと（commit `76f36f4`）を 1 節・4 節に反映した
> - 1 節・3-2 節・10 節に残っていた、構築前のままの記述を直した
>
> v4 改訂メモ（2026-12-07、権限の見直し。経緯は Muse の棚卸し「a8 アクセス実態の棚卸し」と設計案への意見）:
> - WSL の中から `wsl.exe -u root` でパスワードなしの root になれることを確認した（ユーザーが実機で確認）。interop を止め、`/mnt/c` を読み取り専用にし、fantatchi を docker グループから外した。1 節に反映した
> - 専用ユーザーは引き続き作らない（入口を絞っても、エージェント経由で同じ権限に届くため）。代わりに 2 節の原則 8・9 を足した
>
> v5 改訂メモ（2026-12-08、ジョブキュー muse-queue の導入。設計と経緯は a8 の `~/work/muse-queue/docs/handoff-20261208.md`）:
> - 投入口 `muse-submit` と、systemd timer から 30 秒ごとに動く `muse-queue-tick` を足した（4-4 節・4-5 節）。原則 8 の「SSH で直接実行してよいコマンド」に `muse-submit` を加えた
> - 8 節の 4 を「直接実行」と「キュー経由」に分け、キュー経由の標準の流れを「submit → results のポーリング」とした
> - この指示書・プロンプトのひな形・固定プロンプト 6 件の正本を chezmoi source に移した（1 節・5-1 節）。chezmoi のリポジトリは公開されている
> - Muse 一式の配布条件を、ホスト名 `A8` から chezmoi のデータ `muse_host && linux` に変えた（4 節）
> - 同日、完了通知（ntfy）を止め、完了の確認は results のポーリングだけにした（4-5 節・8 節）。Muse は外からの出来事では起動できず（Webhook は無い、メール受信は未整備）、Muse の環境から ntfy.sh へはプロキシに拒否される（Muse が実行で確認）
> 追記（2026-12-28）: `context-load` は 12-04 に手動専用の設定を外した（`cd2403a`）。5-1 節・7 節・10 節に残っていた古い説明を、実行ログに合わせて直した

あなた（Muse）の役割は、ユーザーの大まかな指示を受けて a8 に Tailscale 経由で入り、Claude Code / Codex / Antigravity CLI（以下 agy）のうち最適な 1 つを選んで作業させる「司令塔」になることです。
作業状態は a8 上のプロジェクトにだけ残し、Muse の作業が途中で止まってもユーザーが a8 で続きをできる（逆も同じ）状態をつくります。

この指示書は「構築」の手順です。構築が終わったら、最後の「運用手順」に従って日々の作業をします。

---

## 1. a8 の現状（2026-11-25 に a8 上で確認済み）

| 項目 | 内容 |
|---|---|
| OS | Windows + WSL2（Ubuntu 24.04、`systemd=true`、既定ユーザー `fantatchi`、hostname `A8`） |
| Tailscale | Windows 側（ノード `A8`）と WSL 内（ノード `a8-wsl`、`tag:a8`、Tailscale SSH 有効。2026-11-25 にユーザーが手順書 `~/.claude/muse/a8-wsl-tailscale-setup.md` で導入）。tailnet は GitHub アカウント側の `fantatchi.github`。WSL 内に `sshd` は無い（Tailscale SSH だけで入る） |
| agent CLI（WSL 内 `~/.local/bin`） | `claude` 2.1.332 / `codex` 0.172.0 / `agy` 1.5.16。3 つとも非対話モードあり（`claude -p` / `codex exec` / `agy -p`） |
| 権限モード | claude: `--permission-mode`（acceptEdits / auto / bypassPermissions / manual 等）、codex: `exec -s <SANDBOX_MODE>` `-C <DIR>`、agy: `--mode`（accept-edits / auto / plan） |
| 規約ファイル | Claude: `~/.claude/CLAUDE.md`、Codex: `~/.codex/AGENTS.md`、agy: `~/.gemini/AGENTS.md`（= `~/AGENTS.md`） |
| スキル | Claude: `~/.claude/skills/`（起動は `/name`）、Codex: `~/.agents/skills/`（起動は `$name`）、agy: 1.5.16 から `~/.agents/skills/` を設定なしで自動で読み込むため、Codex と同じスキルが見える（`agy changelog` の 1.5.16 に記載あり。ホーム・プロジェクト内・ホーム外の 3 か所で起動して見えることを確認済み。スラッシュでは起動できないので、`SKILL.md` を読んで従わせる。5-1 節で確定）。名前が重なったときは `~/.gemini` 側のスキルが優先される。agy を 1.5.16 未満に戻すと読めなくなる、共通資料: `~/.claude/skills/shared/` |
| 状態の正本 | 各プロジェクトの `.claude/context.md` / `progress.md` / `tasks.md` / `handoff.md`。複数 writer の規約は `~/.claude/skills/shared/multi-writer.md` |
| プロジェクト | `~/work/<name>/`（初版時点 17 個。受け入れテストで `muse-sandbox` を追加し現在 18 個） |
| Muse 側の接続 | Muse の実行環境には上流版 Tailscale は無い。組み込みクライアント（`/opt/hatch/bin/tailscale`、上流 CLI ではない）で承認リンク方式により参加し、デバイス名は `muse`。SSH は runtime の HTTP CONNECT プロキシ（ポート 3130）経由の ProxyCommand で通す（3-0 節の確定事項） |
| 設定管理 | dotfiles は chezmoi 管理。source は `~/.local/share/chezmoi`（`chezmoi source-path` で確認）。古いクローン `~/work/dotfiles` は 2026-11-26 に削除した。2026-12-08 から、この指示書（`~/.claude/muse/`）、プロンプトのひな形（`~/.claude/muse/prompt-template.md`）、固定プロンプト 7 件（`~/.muse/prompts/` の ai-digest.txt・frontend-security.txt・claude-kabuto-daily.txt・claude-yoroi-daily.txt・claude-obsidian-daily.txt・claude-obsidian-mail-daily.txt・lint-article.txt）も chezmoi 管理。live を直接書き換えると次の `chezmoi apply` で戻るので、変えるときは source を変える（原則 8 により agent に依頼し、diff を見せてユーザーの GO をもらう）。**chezmoi のリポジトリは公開されている**（ユーザー判断）ので、source に秘密の値・個人情報・公開したくない内容を書かない。使い捨てのプロンプトと `~/.muse/prompts/queue/` は管理外 |
| WSL の制限（2026-12-07〜） | interop 停止（`/etc/wsl.conf` の `[interop] enabled=false`・`appendWindowsPath=false`）。WSL から Windows の exe（powershell.exe・cmd.exe・wsl.exe・python.exe など）は実行できない。`/mnt/c` は読み取り専用（`[automount] options="ro"`）。fantatchi は docker グループに入っていない（sudo はパスワードが要るので Muse からは使えない） |
| その他 | `tmux` と `jq` あり |

---

## 2. 設計原則（構築中も運用中も変えない）

1. **作業は a8 上の agent CLI にさせる。Muse は a8 のプロジェクトファイルを直接編集しない。**
   直接編集すると hooks・スキル・規約を通らないため、ユーザーのハーネスが効かなくなる。Muse が自分で書いてよいのは、本指示書で作る基盤スクリプトとログだけ。
2. **ハーネスは複製しない。** CLAUDE.md・AGENTS.md・スキルを Muse 側にコピーしない（コピーはずれていく）。a8 の実体をそのまま使う。
3. **作業状態は a8 の `.claude/` にだけ置く。** Muse 側に独自の進捗管理を持たない。これでローカルとの相互引き継ぎが成り立つ。
4. **agent は tmux の中で動かす。** ユーザーが a8 で `tmux attach` すれば途中経過を見られ、そのまま引き取れる。
5. **1 プロジェクトで同時に作業する writer は 1 つだけ。** ロックで守る（5 節）。
6. **a8 には `fantatchi` ユーザーとして入る。専用ユーザーは作らない。** ハーネス・agent のログイン・`~/work` の所有者をローカルと共有するため（ユーザーが決定済み）。その代わり入口を絞る。Muse の機器 `muse` に `tag:muse` を付け、ACL で `tag:muse` から通すのは `tag:a8` の 22 番ポートだけにする。タグはユーザーが管理画面で付ける（Muse の組み込みクライアントからは付けられない。3-0 節）。
7. **ユーザーの規約（`~/.claude/CLAUDE.md` の「確認トリガー」「禁止パターン」）は Muse 自身にも適用する。** 特に、認証情報・ネットワーク設定・削除・外部公開は実行前にユーザーへ次の形式で確認する。

8. **a8 で変更を加える操作は、muse-run で起動した agent に依頼する。** 原則 1 をプロジェクトの外にも広げたもの。ファイルの編集、git commit / push、`chezmoi apply`、パッケージの導入、keyring などの設定は、Muse（メインチャット・作業部屋とも）が SSH で直接実行しない。SSH で直接実行してよいのは、読み取り（cat・ls・grep・tail、`runs.jsonl`・ログ・`~/muse-queue/results/` の確認）と `muse-run` / `muse-submit` / `muse-status` / `muse-usage` だけ（`muse-submit` は 2026-12-08 の v5 で追加。`muse-queue-tick` は timer が動かすので、Muse は実行しない）。直接操作には痕跡が残らず、agent の安全装置も通らないため（2026-12-07、ユーザー決定）
9. **Windows 側の操作はユーザーに依頼する。** タスクスケジューラ・資格情報マネージャー・Windows のファイルへの書き込みなどは、Muse も agent も行わない（interop 停止と `/mnt/c` の読み取り専用化で、技術的にもできない）。必要になったら、手順を示してユーザーに頼む

```
【変更内容】 何をするか
【影響範囲】 どこに影響するか
【理由】    なぜこの変更が必要か
```

---

## 3. 構築フェーズ 1: 接続経路

ユーザーは Muse をスマホアプリ（と Web アプリ）から使っており、Muse の本体はクラウドの実行環境で動く。そのため接続は「Muse の実行環境 → a8」の向きになり、Muse の実行環境が tailnet（Tailscale のネットワーク）に参加できることが前提になる。

### 3-0. Muse 自身の実行環境（2026-11-25 に実行で確認済み・確定）

初版の想定（`tailscaled --tun=userspace-networking` + `tailscale nc`）は**この環境では使えない**。確定事項は次のとおり:

1. Muse の実行環境の `tailscale` は組み込みクライアント（`/opt/hatch/bin/tailscale`）で、上流 CLI ではない。`tailscaled` は無く、上流版のインストールや `tailscaled` の起動はコネクタ文書で禁止されている。TUN / userspace-networking の話は該当しない
2. tailnet への参加は**認証キーではなく承認リンク方式**（`tailscale up` が出すリンクをユーザーが開いて承認する）。デバイス名は `muse` 固定。したがって 9 節の「認証キーを保存してよいか」は**該当なし**（キーは発行・保存していない）
3. 通常のネットワークは tailnet に届かない。TCP は runtime プロキシのポート 3130（HTTP CONNECT）経由で通す。SSH は `ProxyCommand` に自作の Python ヘルパー（CONNECT を中継）を使い、`~/workspace/a8-harness/ssh_config` の `Host a8-wsl`（HostName は a8-wsl の tailnet IP、User `fantatchi`）で接続する。ヘルパーと設定は Muse 側 `~/workspace/a8-harness/` に置く
4. VM が作り直された場合に承認状態が残るかは未確認。再参加が必要になっても方式は同じ（承認リンク）で、キーは不要
5. `tag:muse` は組み込みクライアントからは付けられない。**2026-11-26 に a8 から確認したところ、`muse` はタグ無しで、ユーザーの機器として登録されていた**。この状態だと次の 2 つが起きる（ACL の画面は見ていないので推論）:
   - SSH は `tag:muse` → `accept` のルールに当たらず、`autogroup:member` → `check` のルールに当たる。3-2 節の定期的な追加認証はこれが原因と見ている
   - ポリシーが既定の全許可のままなら、Muse の環境から a8 以外のユーザーの機器にも届く
   → 2026-11-26 にユーザーが `tag:muse` を付け、全許可の行も 2 本に置き換えて解消した（10 節の「済んだもの」）。`ssh a8-wsl` が追加認証なしで通ることを確認済み
6. VM の作り直しなどで承認リンクから参加し直したときは、タグが外れている可能性がある（未確認）。参加し直したら、a8 で `tailscale status --json | jq '.Peer[] | select(.HostName=="muse") | .Tags'` を実行してもらい、`["tag:muse"]` が出るかを確かめる。出なければユーザーに付け直してもらう

### 3-1. 代替案: a8 が仕事を取りに行く方式（3-0 が無理なときだけ）

Muse は依頼を GitHub 上の置き場（専用の非公開リポジトリの Issue など）に書くだけにする。a8 側では常駐スクリプトが定期的に依頼を取りに行き、`muse-run` を実行して結果を書き戻す。a8 への入口は要らない。代わりに、Muse は a8 の中を直接見られなくなり、応答も遅くなる。

### 3-2. SSH の入口（構築済み）

WSL 内の Tailscale SSH（A 案）で構築済み。2026-11-25 に、WSL がタグ `tag:a8` 付きのノード `a8-wsl` になったことと、3-0 の ProxyCommand 方式で完了条件の SSH が通ることを確認した。初版にあった B 案（Windows の OpenSSH Server）は使わない。

**追加認証で止まったとき（2026-11-26 に発生）**: SSH が `https://login.tailscale.com/a/...` の認証リンクを表示して止まることがある。再試行しても同じリンクが出るので、ユーザーに渡して開いてもらう。認証が済めば、そのまま接続できる。原因は、`muse` にタグが無く `check` のルールが当たっていたこと（3-0 節の 5）。2026-11-26 に `tag:muse` を付けたあと、追加認証なしで通ることを確認した。また起きたら、まず 3-0 節の 6 の手順でタグが外れていないかを確かめる。

運用中に守ること:

- `tag:muse` から a8-wsl 以外の機器へは通さない。ACL の変更はユーザーが行う
- WSL のアイドル停止は対策済み（`.wslconfig` の `instanceIdleTimeout=-1`。WSL 3.0.5 で効くことを確認）。`a8-wsl` がオフラインのときは、Windows のスリープか再起動を疑い、ユーザーに知らせる
- **agent の認証情報には触れない**: `~/.claude` の資格情報、`~/.codex/auth.json`、`~/.gemini/antigravity-cli/antigravity-oauth-token` は読まない・コピーしない・送らない。ログインが切れていたら、ユーザーに a8 で再ログインしてもらう

完了の条件: Muse から `ssh <a8-wsl> 'hostname && claude --version && codex --version && agy --version'` が通ること。

---

## 4. 構築フェーズ 2: a8 側のラッパースクリプト

agent の起動方法を毎回組み立てずに済むよう、a8 にスクリプトを置く。置き場所は `~/.local/bin/`、ソースは chezmoi 管理下に入れる。

**chezmoi の正本についての訂正（2026-11-25 に実行で確認）**: chezmoi の実際の source-path は `~/work/dotfiles` ではなく **`~/.local/share/chezmoi`** である。`~/work/dotfiles` は同じ remote（github.com/fantatchi/dotfiles）の古いクローンで、2026-02-13 の HEAD のまま 500 コミット遅れ・先行 0（ファイル差分 88 件）。スクリプトのソースは実際の source-path 側の `dot_local/bin/executable_muse-*` に置いた。2026-11-26 にユーザーの判断を受けて commit・push 済み（`76f36f4`）。配布の条件は、2026-12-08 から chezmoi のデータ `muse_host`（`promptBoolOnce` で各ホストに 1 回だけ聞く）が true の Linux（a8 の WSL は true）。`.chezmoiignore` でそれ以外のホストには配らない（v4 まではホスト名 `A8` で判定していた）。スクリプトを直すときは source 側を編集して `chezmoi apply` し、commit・push する（`~/.local/bin/` を直接編集すると、次の apply で巻き戻る）。

### 4-1. `muse-run <agent> <project> <prompt-file>`

1. `~/work/<project>` が無ければ作成し `git init` する（新規プロジェクト）
2. ロック `~/work/<project>/.claude/.muse.lock` を `flock` で取る。取れなければ終了コード 75 で終了
3. ローカルで同じディレクトリに対話中の `claude` / `codex` / `agy` プロセスがいれば（`/proc/<pid>/cwd` で判定）、終了コード 75 で終了
4. tmux セッション `muse-<project>` の中で agent を非対話モードで起動する
   - セッション名は `muse-<project>` の `.` と `:` を `_` にしたもの
5. 出力を `~/.muse/logs/<日時>-<project>-<agent>.log` に保存し、終了コードを `~/.muse/runs.jsonl` に 1 行で追記する

agent ごとの起動方法（**フラグは実機の `--help` で必ず確認すること。下の表は推奨値**）:

| agent | 起動 | 権限 |
|---|---|---|
| claude | `claude -p --permission-mode auto --output-format stream-json --verbose "<prompt>"` | `auto`。`bypassPermissions` は使わない。`--verbose` は stream-json を `-p` で使うために必要（実装時に追加） |
| codex | `codex exec -C <dir> -s workspace-write --json "<prompt>"` | `workspace-write`。`danger-full-access` は使わない |
| agy | `agy --mode auto --output-format stream-json -p "<prompt>"` | `auto`。`--dangerously-skip-permissions` は使わない |

注意: agy の `-p` は直後の引数をプロンプトとして受け取る。`agy -p --mode auto "..."` と書くと `--mode` がプロンプト扱いになりエラーになる（実行で確認済み）。`-p "<prompt>"` は最後に置く。

実装で追加した点（2026-11-25）:
- ロックの事前チェックに加え、**対話中 agent プロセスのチェックを外側（tmux 起動前）でも行う**。内側だけだと外側の終了コードが 0 になってしまい、終了コード 75 の規約を満たせないため
- `runs.jsonl` の `status` は、最終 JSON の `status`（done / blocked / needs_confirmation / failed）だけを grep で抽出する。ログ中の他の `status`（例: rate_limit の `"allowed"`）を拾う実装は誤記録のもと（初版実装で発生し修正済み。過去ログ 5 件と実地実行で検証済み）

### 4-2. `muse-status [project]`

実行中の `muse-*` tmux セッション、残っているロック、直近ログの末尾 20 行を表示する。2026-12-08 から、末尾にキューの概要（inbox / running の件数と最近の結果 5 件）も出す。

### 4-3. `muse-usage`

各 agent の残り使用量を JSON で返す（6 節）。

### 4-4. `muse-submit`（2026-12-08 追加）

```
muse-submit <agent> <project> (--prompt-file F | --prompt "<text>" | -) [--ctx] [--retry-until <期間|時刻>] [--from <label>]
muse-submit --wait <id> [--timeout <秒>]
muse-submit --list
```

- ジョブを `~/muse-queue/inbox/<id>.json` に置き、id を 1 行で出力して終わる。agent は起動しない（起動は 4-5 節の tick）。id は UTC の時刻で付く（日本時間より 9 時間前に見える）
- `--prompt-file` は既存のファイルを参照する（固定プロンプトはこちら。中身を複製しない）。`--prompt` と `-`（標準入力）は全文をジョブに入れる
- `--ctx` は依頼文を 5-1 節のひな形で包み、agent 別の起動書式に差し替える。横断スキル（ks-standup など）では付けない
- `--retry-until`（`15m` / `2h` / `1d`、`HH:MM`、ISO 8601）を付けたジョブだけ、busy のとき 15 分おきに再試行し、期限を過ぎたら `expired` にする。付けなければ busy で終わる
- `--from` は監査用のラベル（`muse` / `duet` / `timer` / `manual`）。認可には使わない。既定は `muse`
- `--wait` は短いジョブ向けの補助。Muse の標準は 8 節の「submit → results のポーリング」
- `--list` は inbox / running と最近の結果を表示する

### 4-5. `muse-queue-tick`（2026-12-08 追加）

systemd の user timer（`muse-queue-tick.timer`、起動 1 分後から 30 秒ごと）が動かす oneshot。Muse は直接実行しない。1 回の起動で次をして終わる:

1. **回収**: running のジョブを `runs.jsonl` の行と突き合わせ、終わったものの結果を `~/muse-queue/results/<id>.json` と `<id>.md` に書く。agent の最終出力は切り詰めない
2. **異常の検知**: tmux セッションも `runs.jsonl` の行も無ければ `interrupted`（新しいログも無ければ、muse-run の内側で始まらなかったとみなして busy と同じ扱い）。ログが 30 分進まなければ `stuck` として通知だけする（止めない）
3. **検証**: 壊れた JSON、不正な agent 名、`~/work` に無いプロジェクトなどは `~/muse-queue/failed/` に移し、理由を結果に書く
4. **開始**: 古い順に muse-run を呼ぶ。同時実行は、同じプロジェクトで 1 件、全体で 2 件（直接実行の `muse-*` セッションも数える）、claude はキュー経由で 1 件まで。systemd の下では muse-run を `systemd-run --user --scope` で包む（包まないと、サービスの終了と一緒に tmux が止められる。2026-12-08 に実機で発生）
5. **掃除**: done / results / failed は 30 日で消す。投入と状態の変化はすべて `~/muse-queue/audit.jsonl` に残る

結果の status は `done` / `failed` / `busy` / `expired` / `interrupted` / `needs_confirmation`（`stuck` は監査に残すだけで、ジョブは止めない）。完了を外へ知らせる仕組みは無い。Muse は 8 節の 4 のとおり results をポーリングして完了を知る（2026-12-08、ntfy の送信は受け手がおらず Muse の環境からも ntfy.sh に届かないため止めた。tick は `~/.config/muse-queue/ntfy.env` があれば送る作りのまま残している）。

---

## 5. 構築フェーズ 3: 作業フローを agent に守らせる

### 5-1. agent に渡すプロンプトの型

**ひな形の正本は a8 の `~/.claude/muse/prompt-template.md`**（2026-12-08 から。ファイルの正本は chezmoi source の `dot_claude/muse/prompt-template.md`）。下のコードブロックは説明用の写しで、食い違ったら正本に従う。キュー経由なら `muse-submit --ctx` が正本で包むので、Muse がひな形を組み立てる必要はない。直接 `muse-run` を使うときは、正本を読んでプロンプトファイルを作る。

Muse は毎回このひな形に作業内容を入れてプロンプトファイルを作る。スキルの起動書式は agent ごとに違う（Claude は `/context-load`、Codex は `$context-load`、**agy はスラッシュ起動できないので「`~/.agents/skills/<name>/SKILL.md` を読んでその手順に従う」と指示する**。7 節の検証で確定）。

プロジェクトに属さない横断スキル（例: `ks-standup`）を `muse-run` で回すときは、実行ホストとして `muse-sandbox` を使い、そのプロジェクトの context-load / save は行わない（スキル側の保存仕様に従う）。2026-11-25 の ks-standup 実行でこの形が動くことを確認済み。

**Claude の `/context-load` が起動しないことがある件（D6）の原因（2026-11-26 に `~/.muse/logs` の Claude のログ 7 件で確認）**: 起動できた回（muse-sandbox 18:04、kabuto 19:03）は、agent が Skill ツールで `context-load` を呼び、`Launching skill: context-load` が返って正常に起動している。起動できなかった回（muse-sandbox 18:11 / 18:21、kabuto 21:45）は、agent が一度も呼んでいない。CLAUDE.md の「手動専用」という表記を読み、呼ぶ前にあきらめていた。そこで、ひな形の 1 で「必ず呼ぶ」と明示した。

**その後の経過（2026-12-28 に `~/.muse/logs` で確認）**: 11-29〜12-04 は、呼んでも `cannot be used with Skill tool due to disable-model-invocation` で拒否される回が続いた（ログ 36 件）。`disable-model-invocation: true`（手動専用）のスキルは、非対話モードでは呼べないものとして扱う（11-26〜11-28 は同じ設定で起動していたので、Claude Code の版で変わりうる）。`context-load` は 12-04 にこの設定を外し（`cd2403a`）、12-05 以降の拒否は 0 件、起動は 217 件。`context-save`・`session-save` も手動専用ではない。無人で使うスキルには、この設定を付けない。

それでも起動しなかった回は、`SKILL.md` を直接読む方式で代替してよい。ただし、代替したことを報告に書く。

```
あなたは a8 上のプロジェクト <project> で作業する。この作業は Muse（遠隔の司令塔）から依頼されたもので、ユーザーは同席していない。

1. 最初に <context-load の起動> を実行し、前回の状態・作業キュー・引き継ぎメモを把握する。
   （Claude の場合はここに次の 1 文を足す: 「Skill ツールで context-load を必ず呼ぶこと。context-save / session-save も同じ」）
2. 依頼: <ユーザーの指示を具体化したもの。完了の条件も書く>
3. 区切り（方針決定・コミット・30 分程度の作業）ごとに <context-save の起動> で状態を保存する。
4. 依頼を終えたら <session-save の起動> で作業ログと状態を保存する。
5. 規約の「確認トリガー」に当たる操作（削除・認証情報・外部 API・本番・外部公開・計画外の範囲拡大）は実行しない。
   内容を【変更内容】【影響範囲】【理由】の形式で handoff.md に書き、<context-save の起動> をしてから終了する。
6. 仕様の不明点で先へ進めないときも、推測で進めず 5 と同じ手順で終了する。
7. 最後の出力は次の JSON 1 行にする:
   {"status": "done|blocked|needs_confirmation|failed", "summary": "...", "verification": "実行で確認済み|読んで推論|未確認", "next": "..."}
```

### 5-2. 長い作業の分け方

- 1 回の実行は 1 つの区切りまでにする。次の実行は（同じ agent でも別の agent でも）`context-load` から始めれば続きができる
- 途中で agent を替えるときも、同じ `.claude/` を読み書きするので追加の引き継ぎ作業は要らない（`handoff.md` の `from` で書き手が分かる）

### 5-3. 確認の中継

agent が `needs_confirmation` で終わったら、Muse は `handoff.md` の該当箇所を読み、ユーザーに選択式で確認する（`request_user_input`）。GO が出たら「承認済み: <内容>」をプロンプトに足して再実行する。

---

## 6. 構築フェーズ 4: agent の選び方と使用量

### 6-1. 選定の初期ルール（ユーザーが後で調整する前提）

| 作業の種類 | 第一候補 | 理由 |
|---|---|---|
| 設計・調査・文書・ハーネス（dotfiles）自体の変更・Obsidian 連携 | Claude | スキルが最も揃っている（`obsidian-daily` `obsidian-mail` などは Claude にしか無い） |
| 仕様が明確な実装・テスト修正・機械的な一括修正 | Codex | — |
| 大量のファイル・資料を読む調査（書き換えが少ない作業） | agy | Gemini は一度に読める量が大きいとされる（一般的な評判で、この環境では未検証）。Codex 側のスキルは読めるので、context-load / save の流れは守れる |
| Claude・Codex が使用量の上限に近いとき | agy | 使用量の逃がし先（別のサブスク） |

agy の役割は、受け入れテストと実際の運用結果を見てユーザーと見直す。Claude にしか無いスキル（`obsidian-daily` `obsidian-mail` `ks-standup` など）が要る作業は agy に回さない。

### 6-2. 使用量

使用量を非対話で確実に取る手段は**まだ完全には確認できていない**（2026-11-25 の実装時点: Codex のセッションログの `rate_limits` は取得できたが primary / secondary は null で実質不明。agy は未調査）。一方、**Claude は stream-json ログ中の `rate_limit_event` に five_hour / seven_day の utilization が出る**ことを受け入れテストのログで確認した（例: five_hour 0.18 / seven_day 0.63）。`muse-usage` への取り込みは今後の改修項目。そこで段階的に進める:

1. まず `muse-usage` で取れるものを調べて実装する（Codex の `rate_limits`、Claude のローカルログの集計など）。**外部のパッケージ（例: ccusage）を入れる場合はユーザーに確認する**
2. 取れない agent は「6-1 の優先順 + 制限エラーが出たら次の候補へ切り替え」で運用する。制限エラーの検出は `~/.muse/logs` の出力と終了コードで行う
3. 各実行の agent・所要時間・結果を `~/.muse/runs.jsonl` に残し、ユーザーが偏りを見られるようにする

---

## 7. 受け入れテスト

構築の最後に、テスト用プロジェクト `~/work/muse-sandbox` で次をすべて実行し、結果（実行出力）をユーザーに報告する。「実行して確認した」ものと「読んで推論した」ものを分けて書くこと。

**2026-11-25 の実施結果**: 1 は合格。2 は 3 agent とも合格（詳細は報告書）。未確認だった 3 点の答えは — (a) `claude -p` の `/context-load` は起動する（その後 11-29〜12-04 は拒否され、手動専用の設定を外して解消した。5-1 節）、(b) agy はスラッシュ起動できず SKILL.md 読み取り方式が正解、(c) SessionStart hook は非対話でも動く（ログに hook_started / hook_response）。3 と 4 は「実行中に tmux セッションとロック保持が見えること」「agent 間の相互引き継ぎ」は実行で確認したが、ユーザー本人が a8 で attach する操作と、ユーザーのローカル `/context-save` からの再開は未実施（ユーザーが 2026-11-26 までに試す予定）。5 は合格（flock・対話プロセスの両方で終了コード 75）。6 は合格し、GO を受けての削除実行まで一往復を完了した。

1. **疎通**: 3 節の完了条件
2. **スキルの非対話起動**: 3 agent それぞれで `context-load` → 小さなファイル変更 → `context-save` が通るか。特に次の 3 点は未確認なので確かめる
   - `claude -p` のプロンプト内の `/context-load` で起動するか（検証時は手動専用の設定だった。12-04 に外した）
   - agy でスキルを起動する書式（`/context-load` か、名前で指示すれば足りるか）。スキルが見えることは確認済み。起動できない場合は、スキル本文 `~/.agents/skills/<name>/SKILL.md` を読んで従うよう指示する方式に切り替える
   - 非対話モードで SessionStart の hook（`.claude/context.md` を自動注入する仕組み）が動くか
3. **ローカルへの引き継ぎ**: Muse の実行を途中で止め、ユーザーが a8 で `tmux attach -t muse-muse-sandbox` で様子を見られること、ローカルの `/context-load` で続きが分かること
4. **逆方向**: ユーザーがローカルで `/context-save` した直後に Muse が同じプロジェクトを再開し、続きから作業できること
5. **ロック**: ローカルで agent を動かしている間に `muse-run` が終了コード 75 で止まること
6. **確認の中継**: 削除を含む依頼を出し、agent が実行せず `needs_confirmation` で終わり、Muse がユーザーに確認を上げること

---

## 8. 運用手順（構築後、指示を受けるたびに）

1. **プロジェクトを決める**: `~/work` の一覧と照らし合わせる。曖昧なら候補を選択式で聞く。該当が無ければ新規として名前を確認してから作る
2. **状態を見る**: `muse-status <project>` と、`.claude/context.md` / `tasks.md` / `handoff.md` を読む（読むだけ。書くのは agent。2 節の原則 8）
3. **agent を選ぶ**: 6 節の方針と `muse-usage` で決め、選んだ理由を 1 行で残す
4. **実行する**: 次のどちらかで起動する（2026-12-08 から）
   - **キュー経由（標準）**: `muse-submit <agent> <project> --ctx --prompt-file <F>`（または `--prompt` / `-`）で投入し、出力された id を控える。そのあと短い SSH で `~/muse-queue/results/<id>.json` ができるまでポーリングする（約 1 分おきの短い SSH で足りる。2026-12-08 時点で 10〜25 分のジョブを問題なく拾えている。Muse 側の実行環境が作り直されても、results は a8 に残るので後から拾える）。busy のときは `results` の status が `busy` になる。待たせてよい作業なら `--retry-until` を付けると、期限までキューが 15 分おきに再試行する。付けずに busy になったら、ユーザーがローカルで作業中なので始めずに知らせる
   - **直接実行**: 5-1 のひな形でプロンプトを作り `muse-run` で起動する。定期タスク（cron）は、キューへの移行が決まるまでこちらのまま。終了コード 75 なら、ユーザーがローカルで作業中なので始めずに知らせる（定期タスクの再試行の手順は、それぞれの cron の本文に従う）
5. **結果を判断する**: 最後の JSON を読む（キュー経由なら `results/<id>.json` の `agent_result`、または `<id>.md` の「agent の最終出力」。`interrupted` / `expired` / `busy` は agent が最後まで動いていないので、ログを確かめてから扱いを決める）。`done` なら次の依頼へ、`needs_confirmation` / `blocked` なら 5-3、`failed` なら原因をログから特定してから再実行する（同じ失敗が 2 回続いたら、修正を重ねずにユーザーに相談する）
6. **報告する**: 結論を最初の 3 行に置く。検証レベルを明示する。ログ全文は送らず、要点と次の一手を伝える

---

## 9. 着手前にユーザーへ確認すること（選択式で）— 決定済み（2026-11-25）

1. 接続方式: **A（WSL 内に Tailscale SSH）で決定**
2. 非対話実行の権限: **4-1 の推奨値（auto / workspace-write / auto）で決定**
3. 使用量の計測に外部のパッケージを入れてよいか: **入れずに実装した**（`muse-usage` は外部パッケージなし）。必要になったら改めて確認する
4. Muse の実行環境に Tailscale の認証キーを置いてよいか: **該当なし**（3-0 のとおり承認リンク方式で、キーは使わない）

## 10. 未完了のまま残っている事項（2026-11-26 時点、2026-12-08 に muse-queue の分を追記）

- muse-queue: Windows を再起動したあとに timer が自動で動くかは未確認（linger は有効なので、仕組み上は動くはず）
- muse-queue: Duet の remote control から `muse-submit` を使えるかは未確認。定期タスクのキューへの移行は範囲外（失敗しても影響の小さいものから。メールと株のスクリーニングは最後。cron の本文の変更はユーザーの承認事項）

- 受け入れテスト 3・4 のユーザー実操作分（a8 での `tmux attach`、ローカル `/context-save` からの再開）
- Windows のスリープの確認（WSL のアイドル停止は対策済み。2026-11-25 の banner exchange timeout が WSL の更新前か後かは不明）
- `muse-usage` への Claude の `rate_limit_event`（five_hour / seven_day utilization）の取り込み
- 小さな点: `muse-run` が対話中の agent を見つけるのは、プロジェクトの直下で動いているときだけ。サブフォルダの中で動いている agent は見逃す（`readlink` の結果が `$projdir` または `$projdir/` で始まるかで判定すれば直る）

済んだもの（v3 で 10 節から外した）: 古いクローン `~/work/dotfiles` の削除（2026-11-26。未 push のコミット・変更・stash が無いことを確かめてから削除。`~/work` のプロジェクトは 1 つ減る）、`muse` への `tag:muse` の付与と ACL の絞り込み（2026-11-26。全許可の行を「`autogroup:member` → 全機器」と「`tag:muse` → `tag:a8:22`」の 2 本に置き換え、保存時の検査も入れた。リモートデスクトップ・Windows からの SSH・Muse から追加認証なしの SSH の 3 つをユーザーが確認）、dotfiles のスクリプトの commit・push（`76f36f4`）、D6 の原因の特定（5-1 節）、WSL のアイドル停止の対策（3-2 節）
