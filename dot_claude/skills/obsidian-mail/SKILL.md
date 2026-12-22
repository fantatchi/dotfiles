---
name: obsidian-mail
description: 'Obsidian デイリーノートの「## デイリーサマリー」をメール向けに再構成して Gmail SMTP で送信する。日報・週報の 2 モード。「日報メールして」「週報メール送って」「サマリーをメールで」といった依頼、または定期実行からの日報・週報の送信依頼で使う。引数は `daily|weekly [YYYY-MM-DD]`。'
argument-hint: 'daily|weekly [YYYY-MM-DD]'
allowed-tools: Read, Bash(date:*), Bash(python:*), Bash(python3:*), Bash(ls:*), Bash(test:*)
---

# obsidian-mail — デイリーサマリーをメール送信

Obsidian デイリーノートの「## デイリーサマリー」セクションを **構造化パース → メール向けに再構成**して Gmail SMTP で送信する。Obsidian ノート形式をそのまま流すのではなく、日報は「今日のひとこと → ハイライト → GitHub」、週報は「終わったこと → 決めたこと → 最終記録日の残り」の読み物形式にする（今日の要約の `完了` / `決定` / `残り` ラベルを集計。ラベルの無い旧形式の週は作業ログのハイライトに戻る）。

**主資源と連携**: 送信の on/off は resolver `~/.claude/skills/shared/integrations.md` の bool キー `daily_mail` で判定する。Vault パスは **`extract-summary.py` が `~/ObsidianVault` を直書きで持ち、resolver の `vault` は読まない**。読み取るサマリーの構造は `obsidian-daily` の出力との契約で `~/.claude/skills/shared/daily-summary-format.md` に要約がある（真の SSOT は両者のコード）。

## 引数仕様

```
$ARGUMENTS:
  daily              → 昨日の日報を送信（既定）
  daily YYYY-MM-DD   → 指定日の日報を送信（定期実行の日付指定・手動再送）
  weekly             → 直前の月曜を含む週の週報を送信（既定）
  weekly YYYY-MM-DD  → 指定日を含む週（月〜日）の週報を送信（手動再送）
```

## 前提セットアップ（初回のみユーザー操作）

Gmail の 2 段階認証と 16 文字のアプリパスワード（https://myaccount.google.com/apppasswords）が前提。

### keyring に資格情報を登録（各 PC で 1 回ずつ）

`send-summary.py` は Python `keyring` ライブラリ経由で OS 資格情報マネージャから SMTP 認証情報を取得する（同名の環境変数があればそちらを優先）。

**WSL**:

WSL には既定で使える backend が無い（`fail.Keyring`）ため、`keyrings.alt` の `PlaintextKeyring` を使う（`~/.config/python_keyring/keyringrc.cfg` の `default-keyring` で指定。2026-12-22 に確認）。登録はユーザーが端末で行う:

```bash
python3 -m keyring set obsidian-mail OBSIDIAN_SUMMARY_SMTP_USER
# プロンプトで Gmail アドレスを入力（echo されない）
python3 -m keyring set obsidian-mail OBSIDIAN_SUMMARY_SMTP_PASS
# プロンプトで 16 文字のアプリパスワードを入力（echo されない）
```

**保存先 `~/.local/share/python_keyring/keyring_pass.cfg` は暗号化されない**（base64 のみ。権限 600 で守る）。このファイルを表示・grep・コピーしない。中身が会話やログに出たら、アプリパスワードを再発行する。

keyring を使わずに試すときは環境変数で渡す。パスワードはコマンド行に書かず（シェル履歴・会話記録に残るため）、`read -rs` で入力する:

```bash
read -r OBSIDIAN_SUMMARY_SMTP_USER; read -rs OBSIDIAN_SUMMARY_SMTP_PASS
export OBSIDIAN_SUMMARY_SMTP_USER OBSIDIAN_SUMMARY_SMTP_PASS
python3 ~/.claude/skills/obsidian-mail/send-summary.py daily <YYYY-MM-DD>
```

値が入っているかの確認は `test -n "$OBSIDIAN_SUMMARY_SMTP_USER" && echo set` で行う（`printenv` で値を出さない）。

**Windows**: 上と同じ 2 つを `python -m keyring set …` で登録する。バックエンドは Windows Credential Manager（DPAPI per-user 暗号化）。

### env 変数名（重要）

スキル名は `obsidian-mail` だが env 変数 prefix と keyring username は旧名由来の **`OBSIDIAN_SUMMARY_*` のまま**（変えると全マシンで keyring 再登録になる）。新規セットアップでも `OBSIDIAN_SUMMARY_*` で登録する。オプション: `OBSIDIAN_SUMMARY_MAIL_TO` / `OBSIDIAN_SUMMARY_MAIL_FROM`（既定は `SMTP_USER`）。

Python 依存: `keyring`、`markdown`。

## 動作

### 0. 連携 gate の確認（daily_mail）

`daily_mail` が `off` / 未設定 / resolver 不在 → 「メール連携が無効（daily_mail off）のため送信をスキップします」と 1 行報告して **正常終了**。

### 1. 引数解析と対象日決定

- 1 トークン目: `daily` / `weekly` 以外なら **エラー終了**（使い方を案内）
- 2 トークン目（日付）:
  - 省略時:
    - `daily` → `date -d 'yesterday' +%Y-%m-%d`（翌朝に動かす前提）
    - `weekly` → `date -d 'last monday' +%Y-%m-%d`（月曜朝に動かす前提で、その時点での「先週月曜」を渡す）
  - 指定時: `YYYY-MM-DD` 形式バリデーション。不正なら エラー終了

### 2. 送信スクリプト実行

```bash
PYBIN=python; "$PYBIN" -c '' 2>/dev/null || PYBIN=python3
"$PYBIN" ~/.claude/skills/obsidian-mail/send-summary.py "$MODE" "$TARGET_DATE"
```

Python は `python` を優先し、動かなければ `python3` を使う。Windows（Git Bash）の `python3` は Microsoft Store のスタブに解決されて、出力なしの exit 49 で黙って落ちることがある。一方 WSL には `python` が無く `python3` しかない（obsidian-daily 6 節と同じ事情）。

`send-summary.py` が抽出・再構成・SMTP 送信まで行い、結果 JSON を stdout に出す。対象が無ければ `{"sent": false, "reason": "empty"}`。メール本文の再構成規約（何を採り、手書き追加を静かに捨てるか）は `shared/daily-summary-format.md` を参照。

### 3. 「対象なし」スキップ判定

`{"sent": false, "reason": "empty"}` が返った場合:

- **定期実行からの依頼（日付つきの場合も含む）、または日付の省略時** → 「サマリー未生成のためスキップ」と 1 行報告して正常終了
- **ユーザーが日付を指定した手動起動時** → 「対象が見つからない。再生成が必要なら `/obsidian-daily YYYY-MM-DD` を実行してください」と案内

### 4. 完了報告

`{"sent": true, ...}` が返ったら以下を 1〜3 行で報告:

```
✓ 送信完了
  件名: <subject>
  宛先: <to>
  対象: <available_dates の件数>/<期待件数> 日分
  欠落: <missing_dates>（あれば）
```

週報はプロジェクト軸で集約し、欠落日があっても残った日数で送信する（本文冒頭に欠落日を明記）。

## エラー処理

- `~/ObsidianVault` が存在しない → `extract-summary.py` 内の存在チェックで対象なし扱い
- `python3` または `markdown` ライブラリが無い → エラー報告（`pip3 install --user markdown` を案内）
- SMTP 認証失敗（exit 3） → アプリパスワードが正しいか / 2 段階認証が有効か確認を案内
- SMTP 接続失敗（exit 3） → ネットワーク・ファイアウォール（465 ポート）を確認

## 定期実行

どのスケジューラから呼んでもよい。登録先・時刻・ジョブ名は環境ごとに違うので、ここには書かない。

| 種類 | 動かす時刻 | 依頼内容 |
|---|---|---|
| 日報 | 毎朝（前日のサマリーができた後） | `/obsidian-mail daily` |
| 週報 | 月曜の朝 | `/obsidian-mail weekly` |

- **登録は 1 か所だけにする**: 送信済みかどうかは判定しないので、複数の仕組みに登録すると二重に届く
- **`disable-model-invocation: true` を付けない**: 非対話の実行（`claude -p` など）でモデルが Skill ツールから起動できず、送信が止まる（2026-12-04 に発生）
- **リネーム時は登録側の依頼文も書き換える**: 旧名のままだと送信されず、メールが来ない以外に気付けないことがある

## 実装メモ

- `obsidian-daily` 側のハングで対象が無い場合は単純スキップする（ユーザー判断）。気付くためには `10_daily/` を時々目視するか、週報で欠落日表示を確認する
- Message-ID の domain は `obsidian-mail.local`（Gmail のフィルタを domain で組むならこの値）
