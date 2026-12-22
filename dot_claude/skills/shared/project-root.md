# プロジェクトルートの決め方（土台 = main checkout）

`.claude/` 配下の正本（context.md / tasks.md / handoff.md / progress.md / reviews/ / work/ など）を置くルートの決め方。context-save / context-load / pr-review / ks-standup と hook（`scripts/context-save-hooks.js` / `scripts/context-inject.*`）が共通で使う。「プロジェクト名」の節は context-save・session-save・obsidian-log・harness-audit（判断メモの退避ログ）が使う。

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
- **例外: dotfiles（chezmoi の source `~/.local/share/chezmoi`）の作業記録は、ホーム側の `~/.claude/` に集約する**（2026-12-22 ユーザー判断。スキル・hook の修正は `~/` で作業するため）。コミット直後の通知（`scripts/context-save-hooks.js`）もホーム側を指す。ホーム側に context.md が無い PC では従来どおりリポジトリ側
- 重要ファイルなどのパスは、土台からの相対で書く（worktree の中のファイルは `.claude/worktrees/<name>/...`）
- Windows の git で作った worktree を WSL から見ると、パスが `C:/...` になる。存在しなければ `wslpath -u` で変換する

## プロジェクト名

context.md の `project:` と作業ログの `project`（Vault で PC をまたいで記録を束ねるキー）に使う名前。上から順に、最初に決まったものを使う。

1. 既存の `<土台>/.claude/context.md` の `project:`（手で付けた名前を守る。**どのスキルも既存の値を書き換えない**。変えるのはユーザーが手で書き換えるときだけ）
2. 土台が `$HOME`（物理パスで比べる）: `home-workspace`。`$HOME` 自体を git で管理している PC でも、origin 名にしない
3. git で `origin` がある: URL のリポジトリ名（末尾の `/`・`.git` を除く）。クローン先のフォルダ名が PC ごとに違っても揃う
4. それ以外（`origin` が無い・git の外）: 土台のフォルダ名（末尾の `.git` を除く）

最後に、Obsidian の wiki-link や YAML を壊す文字（`[ ] # | ^ " \ /`）を除く。空になったら推奨案を出さずに名前を聞く。

```bash
# $root は上の「規則」で決めた土台
home_p=$(cd "$HOME" 2>/dev/null && pwd -P); root_p=$(cd "$root" 2>/dev/null && pwd -P)
if [ -n "$root_p" ] && [ "$root_p" = "$home_p" ]; then name=home-workspace
else
  url=$(git -C "$root" remote get-url origin 2>/dev/null); url=${url%/}; url=${url%/.git}
  name=${url##*[/:]}; name=${name%.git}
  [ -n "$name" ] || { name=$(basename "$root"); name=${name%.git}; }
fi
name=$(printf '%s' "$name" | tr -d '[]#|^"\\/')
```

git が失敗したのに上の階層に `.git` がある場合（所有者が違うと拒否される dubious ownership、Windows の git で作った worktree など）は、黙ってフォルダ名にせず、推奨案を出さずに聞く。

### 確認

- **いつ聞くか**: context.md を**新しく作るときだけ**（1 つの土台につき 1 回）。新規作成は手動の `/context-save`・`/session-save` か、モデルが自分の判断で起動したときに起きる（hook は context.md が無いと通知しない）。どちらでも聞く（ユーザー判断 2026-12-04）
- **聞き方（Claude Code）**: AskUserQuestion で、1 つ目を規則の名前（label に `(Recommended)`）、2 つ目をフォルダ名にする。両者が同じなら 2 つ目は `<owner>-<repo>`（git の外なら `<親フォルダ名>-<名前>`）。独自の名前は自動で付く「Other」で受ける（Other という選択肢を自分で足さない）
- **聞き方（Codex）**: 推奨案と 2 つ目の案を平文で示して聞き、ターンを終える。答えを受けたら、中断した保存（session-save なら残りのステップ）を続ける
- **独自の名前**: 上の除く文字が入っていたら、除いた案を示して聞き直す
- **質問できないとき**: 質問ツールが無い、呼び出しが失敗・拒否された、または非対話の実行（`claude -p`・`codex exec`）だと分かっているときは、規則の名前で作り、報告に `プロジェクト名は <name>（規則で決定。変えるなら context.md の project: を書き換える）` と出す
- **確認済みの扱い**: 同じセッション・同じ土台で確認済みなら、もう聞かない。名前は Skill の args で渡さず、会話の中で確定した名前をそのまま使う（obsidian-log の args はタグになる）
- **書く直前**: 答えを受けたら、Write の直前に context.md がまだ無いことを確かめる。あれば Write せず、その `project:` を使って既存ファイルの経路へ移る（待つあいだに他の writer が作った場合）
- **obsidian-log を単独で使うとき**: context.md が無ければ、規則の名前を確認なしで使う（ログ 1 件ごとに聞かない）。その後 context-save で別の名前が選ばれたら、同じセッションで書いたログの `project` も新しい名前に直す
