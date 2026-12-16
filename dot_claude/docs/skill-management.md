# スキル管理（追加・削除・拡張）

`~/.claude/CLAUDE.md` から外出ししたスキル運用の詳細。スキルの追加・削除・拡張時にだけ必要な情報のため、毎セッションで読み込まれる CLAUDE.md からは外している。

## 新スキル追加・削除時のチェックリスト

スキルを追加・削除した時は **同一コミットで** 以下を揃える（README への反映漏れで後続セッションがスキルを認識せず誤作動した事故が由来）。

### 新スキル追加時

- [ ] `~/.claude/skills/<skill-name>/SKILL.md` を作成（frontmatter: `name` / `description` / `argument-hint` / `disable-model-invocation` / `allowed-tools` を適切に設定）
- [ ] `~/.claude/CLAUDE.md` の「# スキルコマンド」セクションに 1 行追加（コマンド — 簡潔な説明）。ただし **自動発動可のスキルは追加しない**（同節は「description が注入されない手動専用スキルと、使い分けで迷う点だけ」を残す方針）
- [ ] `~/.local/share/chezmoi/README.md` の「**スキル一覧:**」テーブルに 1 行追加
- [ ] README の「使いどころ」テーブルにも必要なら追加（`/obsidian-*` 等の関連グループに属する場合）

### 既存スキル削除時

- [ ] `~/.claude/skills/<skill-name>/` ディレクトリを削除
- [ ] `~/.claude/CLAUDE.md` の「# スキルコマンド」セクションから該当行を削除
- [ ] `~/.local/share/chezmoi/README.md` の「**スキル一覧:**」テーブルから該当行を削除
- [ ] README の「使いどころ」テーブルや他セクションの言及箇所を削除
- [ ] `~/.agents/skills/<skill-name>/`（Codex ミラー）があれば同じコミットで削除する（live と chezmoi source の `dot_agents/skills/<skill-name>/` の両方）。Codex 側の他スキル・`~/.codex/AGENTS.md` からの参照も grep して消す

### 既存スキル機能拡張時（追加・削除ではない、機能のスコープが広がる場合）

機能を足したのに description のトリガー語が古いままだと、拡張されたことがリストから見えない。以下を確認する:

- [ ] 手動専用スキルなら `~/.claude/CLAUDE.md` の「# スキルコマンド」の該当行の説明文に新機能の概要が反映されているか
- [ ] `~/.local/share/chezmoi/README.md` の「**スキル一覧:**」テーブルの該当行も同様に反映されているか
- [ ] SKILL.md の `description` に新機能のトリガー語（「○○について」で呼び出されるべき語）を追加したか
- [ ] references を新規追加した場合、SKILL.md 本文から **明示的に参照誘導**（「詳細は references/X.md 参照」）が書かれているか（参照誘導なしだと LLM が references を読まずに進む過去事例あり）

### Codex 側ミラーの追従判断（`~/.agents/skills/` に同名スキルがある場合）

Codex CLI 用のスキルは `~/.agents/skills/` に**別実体**として置かれている（symlink による 1 本化は検証のうえ不採用。理由と harness 依存差分の一覧は `~/.codex/design/claude-codex-skill-migration.md`）。Claude 側だけを編集すると Codex 側が古い仕様のまま取り残され、`context.md` / `tasks.md` / `handoff.md` のような**共有正本を古い規約で書かれる**。

**正本は Claude 側**（2026-11-19 ユーザー判断）。Codex 専用のスキルは置かず、Codex 側は Claude 側の写しとして扱う。Claude 側で修正したら追従できるものは同じセッションで Codex 側も直し、Claude 側で削除したら Codex 側も削除する（ユーザーへの個別確認は要らない）。利用実績も Claude 側だけで測る。

- [ ] 編集したスキルが `~/.agents/skills/<skill-name>/` にも存在するか確認する
- [ ] 存在する場合、その変更が **harness 依存か非依存か**を判断する。`allowed-tools` / `Skill` ツール / `$ARGUMENTS` / `CLAUDE.md` 参照 / `source: claude-*` / `/skill` 記法 / 主語の「Claude」に**該当しない**変更は harness 非依存なので、Codex 側にも同じ変更が要る
- [ ] 追従は **「Claude 版から作り直して harness 適応を再適用」** が確実（差分を拾い直す方式は取りこぼす）
- [ ] Codex 側にあって Claude 側にない記述は、adaptation（残す）か staleness（捨てる）かを必ず判定する。判断がつかないものは残す

### chezmoi 反映（追加・削除・拡張すべてに共通、編集後 必須確認）

`~/.claude/skills/` 配下は **chezmoi 管理下だが live を直接編集する**運用（context.md 運用ルール）。live 編集だけで止めると source と乖離し、後日 `chezmoi diff` に想定外差分が出て解釈に詰まる。**編集と同一セッションで source 反映まで必ず確認する**。

- [ ] **新規ファイル**（新スキルの SKILL.md / references 等）は `chezmoi add <path>` で source に取り込む（`re-add` は未管理ファイルに対しては `not managed` エラーになる）
- [ ] **既存ファイルの編集**は `chezmoi re-add <path>` で source を更新する
- [ ] 編集した本文が新たに参照する `~/.claude/...` のパスを抜き出し、各参照先が source に在るか（`ls ~/.local/share/chezmoi/<対応パス>`）を確かめる。無ければ `chezmoi add` する（re-add だけでは参照先の新規ファイルが取り残される。2026-05-14）
- [ ] **削除**は live ディレクトリ削除後、source 側（`~/.local/share/chezmoi/dot_claude/skills/<skill-name>/`）も削除する
- [ ] `chezmoi diff` で残差を確認する（`run_before_*` 由来の差分は常時出るので無視可、それ以外が消えていれば反映完了）
- [ ] source 反映を確認してから commit する（live と source を 1 コミットに揃え、乖離状態のコミットを残さない）

### コミット粒度

スキル本体の変更とドキュメント反映は **1 コミット 1 意図** で揃える（コミット `75b64c2` `multi-persona-review` 追加時の慣例）。

## スキル共通リソース

`~/.claude/skills/shared/` は **ライブラリディレクトリ** であり、`name:` 付きの独立したスキルではない。複数スキル間で重複する仕様・手順を集約するためのもので、各スキルの SKILL.md から `Read` で参照する。モデルの自動起動対象にはならない。

## スキル設計の判断軸（責務分担・入口・単一出典）

複数スキルが共通ドメインを扱う時の構造判断。逆方向の判断例として、**分割スキルの非共有ユースケースが使われなくなったら統合する**（dashboard-design は唯一の実消費者が spec-writer の HTML 補足ページだけになり、spec-writer へ統合・削除した）。

- **入口（トリガー語）の集約 vs 中身の参照誘導を分ける**: 複数スキルが共通ドメインを扱う場合、トリガー語は 1 つのスキルに集約しつつ、機能本体は references で相互参照させると、トリガー精度を保ったまま機能カバレッジを失わない（例: 捕捉箱の表示・昇格は SessionStart hook、剪定は obsidian-daily に分け、共通の tasks.md フォーマットは shared/tasks-format.md を単一出典として参照させる）
- **複合スキルと単体スキルの棲み分けは単体側 description に明記する**: 複合 ⊃ 単体 の内包関係（例: session-save ⊃ context-save）は、単体側の description で「複合スキルが内包する旨」を書かないと、複合側を使うメリットが利用者から見えなくなる
- **共通リソースの「真の単一出典化」は責務軸で切る**: `spec-writer/references/` では HEX 値の正本は `dads-tokens.md`、視覚エンコードは `visual-encoding.md`、伝わるデザイン原則は `communicative-design.md` と責務別に分け、互いに内製で重複させない。「何の単一出典か」を軸にすると、データ / 判断軸で置き場に迷わない
- **shared 化は小さく留める**: SKILL.md は自己完結が望ましい。小さい重複を減らすより、別ファイルを読みに行く間接参照を増やさないほうが価値が高い。shared へ切り出すのは複数スキルが同じ規約を書き換え続ける場合に限る（2026-04-14 にスコープを縮小して実施した判断）
- **環境依存・暫定の規則は条件付きで書く**: スキル本文に、バージョン・環境の制約や回避策・モデルの弱点を補う規則を書くときは、`~/.claude/skills/shared/durable-rules.md` に従い、前提・確認日・再検討トリガーを添える。スキルは以後のセッションで従順に守られるため（2026-12-16）
- **文体・ロール変換型スキルの規則は、足す前と削る前に測る**: 同じ素材で「指示なし / 現行 / 変更案」の 3 稿を別々のサブエージェントに書かせ、ブラインドで比べる。機械的指標（箇条書き比率・太字・文長・禁止語）を先に確定し、別モデルと本人の評価を分けて記録する。手順・`metrics.py`・実例は `~/.claude/skills/japanese-article-style-workspace/`（2026-10-01、一般論の規範が AI 臭を減らさなかった例）

## スキルの種類と frontmatter 方針

- **操作型スキル**（obsidian-*, session-*, context-* など）: 特定のコマンドやファイル操作を行うため、`allowed-tools` で使用ツールを具体的に列挙する
- **ロール変換型スキル**: エージェントを特定の専門家役に変身させ、その後の作業全般を導くため、`allowed-tools` を**指定しない**（指定するとトリガー後の実作業で権限不足になる）
- **オーケストレータ型スキル**（`pr-review` / `multi-persona-review`。過去例に `codex-fix-loop`）: 並列 Agent 起動や反復ループで複数フェーズを回す。`allowed-tools` の要否は **「スキル自身が任意プロジェクトのコードを書き換えるか」** で決める
  - **書き換えない**（読取専用レビュー・草稿出力のみ）→ 列挙する。`pr-review` / `multi-persona-review` がこれ
  - **書き換える**（レビュー結果を受けて修正まで行う）→ 指定しない。列挙すると修正フェーズやテスト実行で権限不足になる（現存スキルに該当はない。撤去済みの `codex-fix-loop` がこの型だった）
  - どちらの場合も、二分類の既定から外れる判断をしたときは **SKILL.md 本文に理由を書く**（後から読んで判断を再現できるようにする）

## MEMORY.md（auto memory）への昇格運用

context.md の判断メモが時間経過で肥大化するため、再利用性の高い知見は auto memory（`~/.claude/projects/<project>/memory/`）に昇格させる。書式はハーネスのシステム指示に従う。

### 昇格判断の基準

context.md の `## 判断メモ` に書いた項目のうち、以下のいずれかに該当するものは MEMORY.md への昇格を検討する：

- **プロジェクト横断で再利用される**: 1 プロジェクトで得た知見が他プロジェクトでも有効（コミット粒度ルール、ツール固有の罠、ライブラリ選定基準、CLI フラグの落とし穴 etc.）
- **2 回以上参照されている**: 同じ判断を別セッションで再度引用したことがある（再現性のあるパターン）
- **環境前提が普遍的**: WSL ↔ Windows、Bash の罠、PowerShell の挙動など特定環境に依存しない知見
- **ユーザー嗜好・運用ルール**: コミット/push の粒度ルール、Agent Teams を使う条件、レビュー粒度の好み等

逆に **昇格しない（context.md に留める）** もの：

- **特定プロジェクトのアーキテクチャ判断**: そのプロジェクト固有の設計理由（kabuto の Phase 6 戦略、cloud-dsc の認証フロー等）
- **一過性のバグ修正経緯**: 特定 commit 由来の問題で再発しないもの
- **作業の時系列ログ**: 「2026-MM-DD に X した」は context.md の進行中の作業セクション側

昇格したら context.md 側の元エントリは削除するか「→ MEMORY.md `<name>` 参照」と短縮する。memory の `name` はファイル名（拡張子なし）に揃える。

## ステアリング手法の採否方針（外部ガイド適用の記録）

Anthropic 記事「Steering Claude Code: skills, hooks, rules, subagents and more」を 2026-06-22 に差分適用した際、本環境（個人グローバル `~/.claude/` 運用・非モノレポ・WSL+Windows 二重・chezmoi 管理）で**採らないと確定した手法**を記録する（将来の audit / session-review が再提案しないように）。

- **`paths:` scoped Rules — 不採用**。グローバル運用ではリポジトリ相対の安定パスが無く機能しない。settings 二層 + chezmoi 境界に第三の層を足し保守が悪化する。条件付きロードは Skill（invoke 時ロード）か docs 参照に統一する。
- **サブディレクトリ CLAUDE.md / `claudeMdExcludes` — 不採用**。モノレポ向けで対象が存在しない。
- **managed settings — 不採用**。組織が端末を上書き不能に固定する用途。単一ユーザー環境では `permissions.deny` と強制力が同等で過剰。
- **PreToolUse ガードレール hook（破壊的 SQL / push ブロック）— 不採用**。push は revert で回復可能なので hook どころか事前確認も不要（2026-06-22 に自律実行へ変更済み）、secrets は Edit/Write 経由で漏れ hook では塞げない（見せかけの安心）、破壊的 SQL のみ理論上は妥当だが WSL/Win 二重実装 + `run-hook.js` の exit code 伝播改修コストに見合わない。禁止事項は CLAUDE.md「# 確認トリガー」「# 禁止パターン」のプロンプト運用を継続する。
- **`~/.claude/agents/` は空のまま維持**。カスタム subagent は新設しない（所在探索は組込 Explore、分析・監査は general-purpose か `multi-persona-review` で充足、subagent 乱立が最大リスク）。

外部ガイドは一律全採用せず、既存環境のカバー状況との**差分**で 1 項目ずつ取り込む（メモリ `feedback_adopt-external-guidance-by-diff` 準拠）。

## CLAUDE.md と永続メモリの責務分担

二重メンテを防ぐため、両者の責務を分ける:

- **CLAUDE.md = 常時注入される「今守らせる現行ルール」**（守らせる指示の実体）
- **memory（feedback / reference）= 「なぜそうなったかの判断理由・履歴・索引」**（背景）
- **同一事項の実体を両方に持たない**。memory は CLAUDE.md を補完する背景のみを書く。数値しきい値などの値は正典（hook スクリプト等）1 箇所に固定し、CLAUDE.md・skill description・memory はリテラル値を再掲せず参照で指す（メモリ `feedback_description-version-drift` 準拠）。
