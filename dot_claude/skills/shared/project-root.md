# プロジェクトルートの決め方（土台 = main checkout）

`.claude/` 配下の正本（context.md / tasks.md / handoff.md / progress.md / reviews/ / work/ など）を置くルートの決め方。context-save / context-load / pr-review / ks-standup / eli5 と hook（`scripts/context-save-hooks.js` / `scripts/context-inject.*`）が共通で使う。「プロジェクト名」の節は context-save・session-save・obsidian-log が使う。

## 規則

1. `git worktree list --porcelain` の 1 行目 `worktree <path>` を使う（main checkout = 土台）。worktree の中にいても土台が返る
2. 1 行目の次が `bare` なら（bare リポジトリ）、または git が失敗したら、`git rev-parse --show-toplevel`
3. git の外なら CWD

```bash
root=$(git worktree list --porcelain 2>/dev/null | awk 'NR==1{p=substr($0,10)} NR==2&&$1=="bare"{p=""} END{print p}')
[ -n "$root" ] || root=$(git rev-parse --show-toplevel 2>/dev/null) || root=$PWD
```

worktree を使わないリポジトリでは `show-toplevel` と同じ結果になる。

## なぜ

worktree（`.claude/worktrees/<name>/`）は作業が終われば消す。`show-toplevel` は worktree 自身を返すので、そこへ書いた context.md や所見は worktree と一緒に消える（2026-11-27、cloud-cmp を「土台 + worktree」構成へ移したときに決めた）。

## 注意

- **コードを読む・git を打つ場所は今の作業場所（`show-toplevel` / CWD）のまま**。土台にするのは `.claude/` の正本の置き場所だけ。git の変化（保存後のコミットの有無など）も、今の作業場所で調べる
- 重要ファイルなどのパスは、土台からの相対で書く（worktree の中のファイルは `.claude/worktrees/<name>/...`）
- Windows の git で作った worktree を WSL から見ると、パスが `C:/...` になる。存在しなければ `wslpath -u` で変換する

## プロジェクト名

context.md の `project:` と作業ログの `project`（Vault で PC をまたいで記録を束ねるキー）に使う名前。上から順に、最初に決まったものを使う。

1. 既存の `<土台>/.claude/context.md` の `project:`（手で付けた名前を守る。名前を変えたいときはここを書き換える）
2. git で `origin` がある: URL のリポジトリ名（末尾の `.git` を除く）。クローン先のフォルダ名が PC ごとに違っても揃う
3. git で `origin` が無い: 土台のフォルダ名
4. git の外: CWD のフォルダ名。ただし `$HOME` なら `home-workspace`

```bash
url=$(git -C "$root" remote get-url origin 2>/dev/null)
if [ -n "$url" ]; then name=${url##*[/:]}; name=${name%.git}
elif git -C "$root" rev-parse --git-dir >/dev/null 2>&1; then name=$(basename "$root")
elif [ "$root" = "$HOME" ]; then name=home-workspace
else name=$(basename "$root"); fi
```

### 確認

- context.md を**新しく作るときだけ**、2〜4 で出した名前を推奨案にした選択式で聞き、独自の名前も受け付ける（Claude Code は AskUserQuestion。推奨案の label に `(Recommended)`、独自の名前は「Other」）。hook からの自律実行でもこの 1 回は止まって聞く（1 プロジェクトにつき 1 回だけなので。ユーザー判断 2026-12-04）
- 同じセッションで確認済みなら、もう聞かない（session-save が先に聞いた名前を obsidian-log と context-save が使う）
- 質問できない環境（`claude -p`・非対話の実行）では、規則の名前で作り、報告に `プロジェクト名は <name>（規則で決定。変えるなら context.md の project: を書き換える）` と出す
- obsidian-log を単独で使い context.md も無いときは、規則の名前を確認なしで使う（ログ 1 件ごとに聞かない）
