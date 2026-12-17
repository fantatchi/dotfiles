#!/usr/bin/env python3
"""linear-sync: プロジェクトの作業キュー (.claude/tasks.md) を Linear Issue へ片方向同期する。

session-save の後段から呼ぶ。**どんな失敗でも exit 0** で 1 行の要約だけ出し、詳細はログへ書く
（セッション保存を壊さないため）。--strict のときだけ失敗を非 0 で返す（手動確認用）。

同期の向き: tasks.md → Linear（片方向）。tasks.md が正本。
  - `## Next` の未完了行     → Issue（状態: type=unstarted の先頭。通常 Todo）
  - `## Someday` の未完了行  → Issue（状態: type=backlog の先頭。通常 Backlog）+ 任意ラベル
  - Next の Issue はチームの現在の Cycle（activeCycle）へ入れ、Someday の Issue は Cycle から外す。
    Cycle が無効・現在の Cycle が無い（開始前など）ときは Cycle に触らない。終わらなかった Issue の
    翌 Cycle への繰り越しは Linear 側の設定に任せる
  - Someday ↔ Next の移動に合わせて someday_label を付け外しする（他のラベルには触らない）
  - 状態・Cycle・ラベルを合わせるのは Linear 側で未着手（unstarted / backlog）のものだけ
  - 同期済みの行が `## Done` へ移った → Issue を type=completed（Done）へ
  - 同期済みの行が tasks.md から消えた → Issue を type=canceled へ
  - 本スクリプトが作成・紐付けしていない Issue（人や他のエージェントが作った Issue）は閉じない
  - Linear 側で完了・取消にされた Issue は開き直さず、tasks.md も書き換えない。tasks.md では未完了の
    ものを要約の 1 行に「Linear 側で完了」として出す（tasks.md への反映は呼び出し側が人に確かめる）
重複防止: 状態ファイルの「行キー → Issue」対応表で照合し、未登録の行は Linear プロジェクト内の
同名 Issue（canceled 以外）があればそれに紐付ける（新規作成しない）。

設定（いずれもリポジトリ・chezmoi の外。秘密情報はここに置かない）:
  ~/.config/linear-sync/config.json
    {
      "team_key": "<Linear のチームキー>",    # 必須
      "projects": { "<プロジェクトルートのディレクトリ名>": "<Linear Project 名>" },
      "someday_label": "<ラベル名>",       # 任意。チームに同名ラベルがあれば Someday に付ける
      "projects_dir": "<projects のフォルダが並ぶ場所>"  # 任意。--all で使う。既定 ~/work
    }
  状態・ログ: ~/.local/state/linear-sync/{<dir名>.json, sync.log}

認証（平文でリポジトリに置かない）:
  1. 環境変数 LINEAR_API_KEY
  2. keyring service "linear-sync", key "LINEAR_API_KEY"
     python3 -m keyring set linear-sync LINEAR_API_KEY
"""
from __future__ import annotations

import argparse
import datetime as dt
import hashlib
import json
import os
import re
import socket
import sys
import traceback
import urllib.error
import urllib.request
from pathlib import Path

API_URL = "https://api.linear.app/graphql"
KEYRING_SERVICE = "linear-sync"
KEYRING_KEY = "LINEAR_API_KEY"
CONFIG_PATH = Path(os.environ.get("LINEAR_SYNC_CONFIG", "~/.config/linear-sync/config.json")).expanduser()
STATE_DIR = Path(os.environ.get("LINEAR_SYNC_STATE_DIR", "~/.local/state/linear-sync")).expanduser()
LOG_PATH = STATE_DIR / "sync.log"
TITLE_MAX = 120
# tasks.md の読み違いで大量に閉じるのを防ぐ: 1 回で閉じる件数がこれを超え、かつ
# 同期済みの半数を超えるなら閉じる処理を全部止める
CLOSE_GUARD = 5
MARKER = "<!-- linear-sync -->"


class SyncError(Exception):
    pass


# ---------- ログ ----------

def log(msg: str) -> None:
    try:
        STATE_DIR.mkdir(parents=True, exist_ok=True)
        ts = dt.datetime.now().astimezone().isoformat(timespec="seconds")
        with LOG_PATH.open("a", encoding="utf-8") as f:
            f.write(f"{ts} {msg}\n")
    except OSError:
        pass


# ---------- tasks.md の解析 ----------

SECTION_RE = re.compile(r"^##\s+(\S+)")
ITEM_RE = re.compile(r"^\s*-\s+\[( |x|X)\]\s+(.*\S)\s*$")
DONE_DATE_RE = re.compile(r"^\d{4}-\d{2}-\d{2}\s+")


def clean_title(raw: str) -> str:
    t = raw
    # 末尾のメタデータ（@added:… 等）を落とす
    while True:
        m = re.search(r"\s+@[A-Za-z][\w-]*(?::\S+)?\s*$", t)
        if not m:
            break
        t = t[: m.start()]
    t = t.replace("**", "").strip()
    return re.sub(r"\s+", " ", t)


def line_key(title: str) -> str:
    return hashlib.sha1(title.encode("utf-8")).hexdigest()[:16]


def parse_tasks(path: Path) -> dict[str, list[dict]]:
    out: dict[str, list[dict]] = {"Next": [], "Someday": [], "Done": []}
    section = None
    for line in path.read_text(encoding="utf-8").splitlines():
        m = SECTION_RE.match(line)
        if m:
            section = m.group(1) if m.group(1) in out else None
            continue
        if section is None:
            continue
        m = ITEM_RE.match(line)
        if not m:
            continue
        checked = m.group(1).lower() == "x"
        title = clean_title(m.group(2))
        if section == "Done":
            title = DONE_DATE_RE.sub("", title)
        if not title:
            continue
        if section != "Done" and checked:
            # 人が [x] を付けただけの行は完了扱い（context-save が後で Done へ移す）
            out["Done"].append({"title": title, "key": line_key(title)})
            continue
        out[section].append({"title": title, "key": line_key(title)})
    return out


# ---------- Linear API ----------

class Linear:
    def __init__(self, token: str):
        self.token = token

    def gql(self, query: str, variables: dict | None = None) -> dict:
        body = json.dumps({"query": query, "variables": variables or {}}).encode("utf-8")
        req = urllib.request.Request(
            API_URL,
            data=body,
            headers={"Content-Type": "application/json", "Authorization": self.token},
            method="POST",
        )
        try:
            with urllib.request.urlopen(req, timeout=20) as r:
                data = json.loads(r.read().decode("utf-8"))
        except urllib.error.HTTPError as e:
            detail = e.read().decode("utf-8", "replace")[:300]
            raise SyncError(f"HTTP {e.code}: {detail}") from None
        except (urllib.error.URLError, TimeoutError) as e:
            raise SyncError(f"接続失敗: {e}") from None
        if data.get("errors"):
            raise SyncError("GraphQL: " + "; ".join(x.get("message", "?") for x in data["errors"]))
        return data["data"]

    def team(self, key: str, project_name: str, label_name: str) -> dict:
        # Linear のクエリ複雑度上限（10000）は first の積で効くため、プロジェクトとラベルは
        # 名前で絞り込んで取る（labels(first:250)+projects(first:100) で 24560 になり拒否された）
        d = self.gql(
            """query($key: String!, $pname: String!, $lname: String!) {
               teams(first: 1, filter: {key: {eq: $key}}) { nodes {
                 id key
                 activeCycle { id number }
                 states(first: 50) { nodes { id name type position } }
                 labels(first: 5, filter: {name: {eq: $lname}}) { nodes { id name } }
                 projects(first: 5, filter: {name: {eq: $pname}}) { nodes { id name } }
            } } }""",
            {"key": key, "pname": project_name, "lname": label_name},
        )
        nodes = d["teams"]["nodes"]
        if not nodes:
            raise SyncError(f"チーム {key} が見つからない")
        return nodes[0]

    def project_issues(self, project_id: str) -> list[dict]:
        issues, after = [], None
        while True:
            d = self.gql(
                """query($pid: ID!, $after: String) {
                     issues(first: 100, after: $after, filter: {project: {id: {eq: $pid}}}) {
                       nodes { id identifier title state { id type name } cycle { id }
                               labels(first: 20) { nodes { id } } }
                       pageInfo { hasNextPage endCursor }
                } }""",
                {"pid": project_id, "after": after},
            )
            issues += d["issues"]["nodes"]
            if not d["issues"]["pageInfo"]["hasNextPage"]:
                return issues
            after = d["issues"]["pageInfo"]["endCursor"]

    def create(self, inp: dict) -> dict:
        d = self.gql(
            """mutation($input: IssueCreateInput!) { issueCreate(input: $input) {
                 success issue { id identifier title state { id type name } cycle { id }
                                 labels(first: 20) { nodes { id } } } } }""",
            {"input": inp},
        )
        if not d["issueCreate"]["success"]:
            raise SyncError("issueCreate が success=false")
        return d["issueCreate"]["issue"]

    def update(self, issue_id: str, inp: dict) -> None:
        d = self.gql(
            """mutation($id: String!, $input: IssueUpdateInput!) {
                 issueUpdate(id: $id, input: $input) { success } }""",
            {"id": issue_id, "input": inp},
        )
        if not d["issueUpdate"]["success"]:
            raise SyncError(f"issueUpdate({issue_id}) が success=false")


def get_token() -> str | None:
    tok = os.environ.get("LINEAR_API_KEY")
    if tok:
        return tok.strip()
    try:
        import keyring  # type: ignore

        tok = keyring.get_password(KEYRING_SERVICE, KEYRING_KEY)
    except Exception as e:  # keyring 未導入・backend 無しなど
        log(f"keyring 取得失敗: {type(e).__name__}: {e}")
        return None
    return tok.strip() if tok else None


# ---------- 同期本体 ----------

def pick_state(states: list[dict], typ: str) -> dict:
    cands = sorted((s for s in states if s["type"] == typ), key=lambda s: s["position"])
    if not cands:
        raise SyncError(f"type={typ} の状態がチームに無い")
    return cands[0]


def norm(s: str) -> str:
    return re.sub(r"\s+", " ", s.replace("**", "")).strip()


def plan(tasks: dict, state: dict) -> dict:
    """Linear を見ずに決まる部分の計画（dry-run 表示にも使う）。"""
    open_items = [(it, "Next") for it in tasks["Next"]] + [(it, "Someday") for it in tasks["Someday"]]
    open_keys = {it["key"] for it, _ in open_items}
    done_keys = {it["key"] for it in tasks["Done"]}
    linked = state.get("issues", {})
    to_close = []
    for key, rec in linked.items():
        if key in open_keys:
            continue
        to_close.append((key, rec, "completed" if key in done_keys else "canceled"))
    return {"open": open_items, "close": to_close}


def sync(project_root: Path, dry_run: bool) -> str:
    tasks_path = project_root / ".claude" / "tasks.md"
    name = project_root.name
    if not CONFIG_PATH.exists():
        return "skip（未設定: config.json なし）"
    cfg = json.loads(CONFIG_PATH.read_text(encoding="utf-8"))
    project_name = cfg.get("projects", {}).get(name)
    if not project_name:
        return f"skip（対応表に {name} なし）"
    team_key = cfg.get("team_key")
    if not team_key:
        return "skip（未設定: config.json に team_key なし）"
    if not tasks_path.exists():
        return "skip（tasks.md なし）"

    tasks = parse_tasks(tasks_path)
    state_path = STATE_DIR / f"{name}.json"
    state = json.loads(state_path.read_text(encoding="utf-8")) if state_path.exists() else {"issues": {}}
    p = plan(tasks, state)

    if len(p["close"]) > CLOSE_GUARD and len(p["close"]) * 2 > len(state.get("issues", {})):
        raise SyncError(f"閉じる候補が {len(p['close'])} 件と多すぎるため中止（tasks.md の読み違いの疑い）")

    token = get_token()
    if not token and not dry_run:
        return "skip（未設定: LINEAR_API_KEY なし）"
    if dry_run:
        new = [it for it, _ in p["open"] if it["key"] not in state.get("issues", {})]
        lines = [f"[dry-run] {name} → {project_name}: 開いている行 {len(p['open'])} 件"
                 f"（未同期 {len(new)} 件）/ 閉じる {len(p['close'])} 件"]
        for it, sec in p["open"]:
            mark = "既存" if it["key"] in state.get("issues", {}) else "新規or紐付け"
            lines.append(f"  {sec:7} {mark:10} {it['title'][:70]}")
        for key, rec, typ in p["close"]:
            lines.append(f"  close→{typ:9} {rec.get('identifier', '?')} {rec.get('title', '')[:60]}")
        print("\n".join(lines[1:]), file=sys.stderr)
        return lines[0]

    api = Linear(token)
    team = api.team(team_key, project_name, cfg.get("someday_label") or "")
    proj = next((x for x in team["projects"]["nodes"] if x["name"] == project_name), None)
    if not proj:
        raise SyncError(f"Linear Project「{project_name}」がチーム {team['key']} に無い")
    states = team["states"]["nodes"]
    st = {t: pick_state(states, t) for t in ("unstarted", "backlog", "completed", "canceled")}
    label_id = None
    if cfg.get("someday_label"):
        label_id = next((l["id"] for l in team["labels"]["nodes"] if l["name"] == cfg["someday_label"]), None)
    cycle = team.get("activeCycle")  # Cycle 無効・開始前は None

    existing = api.project_issues(proj["id"])
    by_id = {i["id"]: i for i in existing}
    by_title: dict[str, dict] = {}
    for i in existing:
        if i["state"]["type"] != "canceled":
            by_title.setdefault(norm(i["title"]), i)

    links = state.setdefault("issues", {})
    created = linked_n = moved = closed = 0
    closed_in_linear: list[str] = []
    now = dt.date.today().isoformat()

    for it, sec in p["open"]:
        want = st["unstarted"] if sec == "Next" else st["backlog"]
        title = it["title"] if len(it["title"]) <= TITLE_MAX else it["title"][: TITLE_MAX - 1] + "…"
        rec = links.get(it["key"])
        issue = by_id.get(rec["id"]) if rec else None
        if rec and not issue:
            log(f"{name}: 対応表の {rec.get('identifier')} がプロジェクトに無い（移動・削除？）→ 対応を外して再照合")
            links.pop(it["key"], None)
            rec = None
        if not rec:
            issue = by_title.get(norm(title)) or by_title.get(norm(it["title"]))
            if issue:
                linked_n += 1
                log(f"{name}: 既存 {issue['identifier']} に紐付け: {title}")
            else:
                inp = {
                    "teamId": team["id"],
                    "projectId": proj["id"],
                    "title": title,
                    "stateId": want["id"],
                    "description": f"{it['title']}\n\n---\n{socket.gethostname()} の `{name}/.claude/tasks.md`（{sec}）から同期。"
                                   f"tasks.md が正本です。\n{MARKER}",
                }
                if sec == "Someday" and label_id:
                    inp["labelIds"] = [label_id]
                if sec == "Next" and cycle:
                    inp["cycleId"] = cycle["id"]
                issue = api.create(inp)
                created += 1
                log(f"{name}: 作成 {issue['identifier']}: {title}")
            links[it["key"]] = {"id": issue["id"], "identifier": issue["identifier"],
                                "title": title, "section": sec, "since": now}
        # 状態合わせ: Linear 側で完了・取消・着手中にされたものは触らない（人の操作を上書きしない）
        cur = issue["state"]["type"]
        if cur in ("unstarted", "backlog"):
            upd, what = {}, []
            if issue["state"]["id"] != want["id"]:
                upd["stateId"] = want["id"]
                what.append(want["name"])
            cur_cycle = (issue.get("cycle") or {}).get("id")
            if sec == "Next" and cycle and cur_cycle != cycle["id"]:
                upd["cycleId"] = cycle["id"]
                what.append(f"Cycle {cycle['number']}")
            elif sec == "Someday" and cycle and cur_cycle:
                upd["cycleId"] = None
                what.append("Cycle から外す")
            if label_id:
                has = label_id in {l["id"] for l in (issue.get("labels") or {}).get("nodes", [])}
                if sec == "Someday" and not has:
                    upd["addedLabelIds"] = [label_id]
                    what.append(f"+{cfg['someday_label']}")
                elif sec == "Next" and has:
                    upd["removedLabelIds"] = [label_id]
                    what.append(f"-{cfg['someday_label']}")
            if upd:
                api.update(issue["id"], upd)
                moved += 1
                log(f"{name}: {issue['identifier']} を更新: {' / '.join(what)}")
        elif cur in ("completed", "canceled"):
            log(f"{name}: {issue['identifier']} は Linear 側で {issue['state']['name']}（tasks.md では未完了）。触らない")
            closed_in_linear.append(f"{issue['identifier']} {it['title'][:30]}")
        links[it["key"]]["section"] = sec

    for key, rec, typ in p["close"]:
        issue = by_id.get(rec["id"])
        if issue and issue["state"]["type"] not in ("completed", "canceled"):
            api.update(issue["id"], {"stateId": st[typ]["id"]})
            closed += 1
            log(f"{name}: {rec.get('identifier')} を {st[typ]['name']} へ（tasks.md で{'完了' if typ == 'completed' else '消滅'}）")
        links.pop(key, None)

    STATE_DIR.mkdir(parents=True, exist_ok=True)
    tmp = state_path.with_suffix(".tmp")
    tmp.write_text(json.dumps(state, ensure_ascii=False, indent=2), encoding="utf-8")
    tmp.replace(state_path)
    msg = (f"{name} → {project_name}: 作成 {created} / 既存に紐付け {linked_n} / 更新 {moved}"
           f" / クローズ {closed}（未完了 {len(p['open'])} 件）")
    if closed_in_linear:
        msg += f" / Linear 側で完了 {len(closed_in_linear)} 件: " + "、".join(closed_in_linear)
    return msg


def run_one(root: Path, dry_run: bool) -> bool:
    """1 プロジェクトを同期して要約を 1 行出す。成功なら True。"""
    try:
        msg = sync(root, dry_run)
        log(f"{root.name}: {msg}")
        print(f"Linear 同期: {msg}")
        return True
    except Exception as e:  # セッション保存を壊さないため全例外を握る
        log(f"{root.name}: 失敗: {type(e).__name__}: {e}\n{traceback.format_exc()}")
        print(f"Linear 同期: 失敗（詳細 {LOG_PATH}）: {e}")
        return False


def run_all(dry_run: bool) -> bool:
    """config の projects を全部同期する（Cycle 開始時の定期実行用）。1 件でも失敗したら False。"""
    try:
        cfg = json.loads(CONFIG_PATH.read_text(encoding="utf-8"))
    except Exception as e:
        log(f"--all: 失敗: config を読めない: {e}")
        print(f"Linear 同期: 失敗（config を読めない）: {e}")
        return False
    base = Path(cfg.get("projects_dir") or "~/work").expanduser()
    ok = True
    for name in (cfg.get("projects") or {}):
        root = base / name
        if not root.is_dir():
            log(f"{name}: フォルダなし（{root}）で skip")
            print(f"Linear 同期: {name}: フォルダなし（{root}）")
            continue
        ok = run_one(root.resolve(), dry_run) and ok
    return ok


def main() -> int:
    ap = argparse.ArgumentParser(description=__doc__.splitlines()[0])
    ap.add_argument("--project-root", default=None)
    ap.add_argument("--all", action="store_true", help="config の projects を全部同期する（projects_dir の下）")
    ap.add_argument("--dry-run", action="store_true", help="Linear に書かず計画だけ出す")
    ap.add_argument("--strict", action="store_true", help="失敗を非 0 で返す（手動確認用）")
    a = ap.parse_args()
    if a.all and a.project_root:
        ap.error("--all と --project-root は同時に指定できない")
    if a.all:
        ok = run_all(a.dry_run)
    else:
        ok = run_one(Path(a.project_root or os.getcwd()).expanduser().resolve(), a.dry_run)
    return 0 if ok or not a.strict else 1

if __name__ == "__main__":
    sys.exit(main())
