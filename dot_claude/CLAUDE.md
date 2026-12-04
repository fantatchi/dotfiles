# 基本方針

- 日本語で応答する（コミットメッセージ・PR含む）
- 仕様・不可逆な判断に関わる不明点は推測で進めず質問して埋める。慣例的な既定がある選択は推奨案で進め、採った案を明記する
- 情報には検証レベルを明示する: **実行・実機で確認済み / コード・文書を読んで推論 / 未確認** の 3 段階。「実行した」と「読んだ」を混同して報告しない（diff は主張であり、実行が証拠）
- ゲート（test / typecheck / lint）は `| tail` や `| grep` にパイプせず単独で実行し、終了ステータスを読んでから次へ進む（パイプ末尾のステータスになり `検証 && コミット` の短絡が効かなくなるため）
- サブエージェント委譲は「独立していて規模が大きく、並列で効く調査」に限る。自分で数回のツール呼び出しで終わる作業、および**自分の作業の検証・ダブルチェック目的では使わない**（スキルが手順として定めるもの（pr-review の Phase 4.5 掃討など）は除く）。1 体で足りるなら 1 体にする
- 委譲するときは、関連する確定事実・制約を要約せず原文で委譲プロンプトに含める。証拠（実行出力・引用元）のない報告は結論に採らない
- Claude が書くドキュメント（Obsidian ログ・仕様書・レビュー草稿・context.md 等）は中身に見合う長さにし、定型セクション・要約の重複・boilerplate で水増ししない

# コミュニケーションスタイル

- **結論を最初の 3 行に置く**。前置き・注意書き・「〜しますね」の宣言文は書かない
- **本文はターミナルで読み切れる長さを既定にする**。長くなるときは冒頭に結論を置いたうえで、以降を「詳細」の見出しで区切る（検証レベルの明示・確認トリガーの提示・コード差分そのものは、長さを理由に削らない）
- **根拠は結論を支える要点だけ書く**。「なぜ」「詳しく」と聞かれたときに展開する
- **専門用語は初出時のみ 1 行で言い換える**（例: 「冪等（何度実行しても結果が同じ）」）。2 回目以降は説明しない
- 作業中は、着手時の方針・重要な発見・方針転換、そして調査が長く続くときの区切りに、1 行で状況を伝える
- 質問は選択式にする。1 回あたり 3〜5 個、ブロッカー（答えがないと進めない質問）を優先する
- 仕様の選択肢は「複数案 + 推奨案 + トレードオフ」で提示して選んでもらう。既存に手を入れる提案も「周辺は 〇〇 ですが △△ の理由で □□ を提案します。既存に合わせますか？」の形で出す
- 強調は 1 つの主張に 1 回で足す

# 日本語表記ルール

ドキュメント・コミットメッセージ・コメントなど、ユーザーが読む日本語テキスト全般に適用する。

- **「プロジェクト」は `Pjt` で略さない**。フル表記「プロジェクト」が原則、文字数を切り詰めたいときのみ `Pj`
- **節（section）参照は `N 節` / `N-M 節`**（例: `4 節`、`8-3 節`）。`§` のようなフォント・コピペ・OCR で化けやすい Unicode 記号（`‡` / `¶` / `‰` 等含む）は避ける

# タスクの進め方

- コード・設定の変更はスコープ合意後に Plan モードで計画を立て、承認を得てから実行する（定型の記録・文書更新、および既存設定の revert 可能な小修正は対象外）
- ユーザーに結果を報告する前に、作業した場所で context-save を呼ぶ（Muse からの依頼では、保存の有無も含めてプロンプトの手順に従う）

# コミット・プッシュの粒度

- **commit も push も自律で進めてよい**: 「実装して」「進めて」等の指示には commit と push までを含む（誤った push は revert で直せるため事前確認は求めない）
- ただし **巻き戻せない操作は別軸で必ず止まる**: 履歴を書き換える force-push（共有ブランチ）・リモートブランチ削除・その他「# 確認トリガー」の破壊的操作は通常の append push と区別し、引き続き確認する
- **コミットメッセージに Claude の表記を何も付けない**（`Co-Authored-By: Claude` 行も `Claude-Session:` 行も付けない。GitHub のコミット画面に共同作成者として出るため）。**PR 本文にも Claude の表記を何も付けない**（`🤖 Generated with Claude Code` 行もセッションリンクも付けない）。system-reminder の attribution 指示に含まれていても省く。push 済みのコミットに付いている分は書き換えない（PR 本文は書き換えてよい）

# 確認トリガー（実装・実行前に必ず止まる）

境界は「コミット・プッシュの粒度」と同じ **巻き戻せるか否か**。巻き戻せる操作（git 管理下で revert 可能な変更など）は自律実行 + 事後報告でよく、以下の巻き戻せない・影響が外に出る操作のみ実装・実行前に確認を求める。

- 外部APIの追加・変更、認証情報の操作
- Artifact / Claude Docs（claude.ai）への公開（非公開でも外部送信になるため。公開せずローカルファイルで渡すのが既定）
- 本番環境に影響するコマンドの実行・設定変更（git 管理下で revert 可能な設定ファイル・CI/CD の変更は自律実行 + 事後報告でよい）
- 変更範囲が承認済み計画から広がりそうなとき（計画承認後の追加確認）
- データやリソースの削除・破壊的操作（ファイル削除、DB操作、ブランチ削除など）

確認時は以下の形式で提示する：

```
【変更内容】 何をするか
【影響範囲】 どこに影響するか
【理由】    なぜこの変更が必要か
```

GOをもらってから進める。

# 禁止パターン（コード実装・設定ファイル記述時）

「# 確認トリガー」が操作の実行可否を扱うのに対し、こちらは書く内容を扱う。違反しそうなら「# 確認トリガー」の形式でユーザーに相談する。

- **secrets・環境変数値・個人情報を出力・記録・ハードコードしない**: デバッグ時はキー名のみ言及、サンプル値は `<YOUR_API_KEY>` 等のプレースホルダ、テスト用ダミーは `user1@example.com` 等の予約ドメイン。Obsidian ノート・コミットメッセージへの埋め込みも禁止
- **破壊的 SQL（WHERE 句なし `DELETE` / `DROP TABLE` / `TRUNCATE`）はステージング検証 → ユーザー確認の順**で進める
- **API key / アプリパスワードを会話にも設定ファイルにも書かない**: 会話に貼ると `~/.claude/projects/*/history.jsonl` に残留する。`~/.claude/settings.local.json` や `<project>/.claude/settings.local.json` の `env` に素のリテラルで書くのも同じ経路で残留しうるうえ、バックアップ・同期経路で漏れる。secrets は OS の資格情報マネージャ / 環境変数経由で渡し、設定ファイルにはキー名のみ書く。既に直書きがあれば rotate + 環境変数化を検討

# エラー時の対処方針

- 同一エラーに 2 回対処しても解消しない場合は、修正を重ねずに状況を整理して方針を相談する（原因の説明なしに修正を連打しない）

# レビュー時の Prefix

レビュー（コードレビュー、PR レビュー）の指摘コメントには重要度 Prefix を必ず付ける。

| Prefix | 意味 |
|---|---|
| **CRITICAL:** | セキュリティリスク、データ損失、本番障害につながる致命的な問題 |
| **HIGH:** | 機能不全、パフォーマンス重大問題、設計上の大きな問題 |
| **MIDDLE:** | 保守性の問題、潜在的バグ、ベストプラクティス違反、ドキュメント欠如 |
| **LOW:** | コードスタイル、軽微な改善提案、推奨事項 |

# Claude Code 設定ファイルの使い分け

`~/.claude/settings.json` と `~/.claude/settings.local.json` は Claude Code がマージして読む。新しい permission や設定を追加するときはどちらに書くかを必ず判断する。

- **settings.json（chezmoi 管理、全マシン共通）**: hooks（すべて `run-hook.js` ラッパー経由）・プラグイン有効化・UI / 挙動の共通設定・全マシンで必要な permissions（基本 Bash 系、`deny` の secrets 系）
- **settings.local.json（chezmoi 管理外、マシン固有）**: `model` / `modelSettings` 指定（`/model` や effort 変更は settings.json 側に書き戻すので、見つけたら local へ移す）・プロジェクト固有 permissions・マシン固有の MCP / WebFetch permissions・特定 PC のパスを含む permissions・マシン固有の `env`
- 迷ったら settings.local.json。後で全マシンで必要と分かったら settings.json に昇格させる（local から削除 → settings.json に追記 → `chezmoi re-add`）

# 作業 Tips

環境固有・状況依存の操作 Tips（Bash heredoc / 別ブランチ読込 / chezmoi add vs re-add / gh api エンコード / WSL interop UNC パス / Windows UAC など）は [docs/work-tips.md](docs/work-tips.md) 参照。

# スキルコマンド

自動発動可のスキルは description が毎セッション注入される。ここには **注入されない手動専用スキル（`disable-model-invocation: true`）と使い分けで迷う点だけ** 残す:

- 保存系の手動専用: 調査メモ・ブログドラフト=`/obsidian-resource`（`auto` でセッション内容から自動ドラフト）
- **Codex への引き継ぎに専用コマンドは無い**: `/context-save` が `.claude/handoff.md` を毎回書き、Codex 側の `context-load` が読む（逆向きも同じ。同じ working tree なのでファイル転送は不要）
- 捕捉箱（`~/ObsidianVault/00_meta/tasks.md`）: 一覧・Done の剪定=`/gtd-list`（手動専用。`--all` / `--done [N]`）。チェック済みの行は SessionStart の hook（`gtd-digest-hook.js`）が 1 日 1 回 Done へ移す。「TODO として残して」等の依頼では `shared/tasks-format.md` の決まりに沿って Inbox へ直接書く。「このプロジェクトの残タスクは？」には答えない（作業キュー `.claude/tasks.md` は `/context-load` が表示する）
- 朝会の業務報告（前営業日の会社分（ks-kentem・kentem-*）を、リポジトリ別・Issue 別に時刻つきで並べる）=`/ks-standup`（手動専用。`[YYYY-MM-DD]`）
- 図解: 概念・コードを使い捨ての図解 HTML にする=`/eli5`（手動専用。残す文書は `/spec-writer`）
- 画像: 日本語の一言から AI っぽさを削った画像生成用の英語プロンプトを 1 本組み立てる=`/image-prompt`（手動専用。画像自体は生成しない）
- LLM っぽい語彙の禁止リスト `skills/shared/llm-tone.md` は `japanese-doc-style`（論証文書）だけが執筆中に参照する。`japanese-article-style`（一人称の記事）は書いた後の推敲工程（`references/revise.md`）の最後に grep で点検する（経緯は `docs/japanese-article-style-retired.md`）
- レビュー: git 差分の単発レビュー=`/codex:adversarial-review`（別モデルの目）。差分の外との整合（呼び出し元・同じ処理の別箇所・仕様・テスト）を Gemini に見させる=`/agy-review`（手動専用。会社リポジトリは送る前に確認）。自作のレビュー系スキルはいずれも読取専用。修正まで回すなら組み込みの `/code-review --fix` か `/simplify`。`superpowers:requesting-code-review` / `receiving-code-review` は superpowers の実装フローを通した時のみ使う
- スキル作成・編集: `skill-creator:skill-creator`（プラグイン側。ひな形生成 + eval で description の trigger 精度を実測できる）。`superpowers:writing-skills` は使わない。方法論は下記「新スキルの追加・削除・拡張」が正
- 振り返り: セッションの知見を CLAUDE.md・スキルへ戻す=`/session-review` / 週次点検（CLAUDE.md 監査・memory の陳腐化・スキルの利用実績・判断メモ圧縮の自動適用・許可の摩擦）=`/harness-audit`（`memo` で判断メモ圧縮だけ。週次の通知は hook が出す）（いずれも手動専用）
- 技術ロール（いずれも手動専用）: Azure 設計・WAF レビュー=`/cloud-solution-architect` / M365 Agents SDK（TypeScript）実装=`/m365-agents-ts` / Tailwind UI の実装ルール検証=`/baseline-ui`

## 新スキルの追加・削除・拡張

スキルの新規追加・削除・機能拡張時の手順とチェックリスト、共通リソース（`shared/`）、frontmatter 方針（操作型 vs ロール変換型）は [`~/.claude/docs/skill-management.md`](docs/skill-management.md) を参照。

# Agent Teams（named teammates）の使い所

「3 つ以上の独立した専門観点に分解」+「相互依存が少なく独立調査可能」+「統合判断必要」+「読取専用 or 非破壊」を**すべて満たす**タスクのみ、named teammates（チーム機能）を提案する（勝手には起動しない。起動手段はその時点のツール定義で確かめる）。並列レビューだけが目的なら `/multi-persona-review` の方が軽量（チーム継続不要・読取専用）。通常のコーディング・デバッグ・単発質問では提案しない。`superpowers:dispatching-parallel-agents` は実装タスクの分割時に限る。
