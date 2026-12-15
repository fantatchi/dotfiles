#!/usr/bin/env python3
"""
捕捉箱（tasks.md）の Done から保持期間を過ぎた完了を剪定する。

消す前に、完了日の Daily Note の `## Done アーカイブ` へ転記し、転記を読み直して
確かめた行だけを消す。日報（obsidian-daily 6-b 節）の作成時に呼ばれる。
2026-12-15 に /gtd-list（3 節の剪定と連携 1 の転記）から移した。

Obsidian の起動中でも実行する（2026-12-15 ユーザー判断）:
- tasks.md が Sync で巻き戻っても、消した行が Done に戻り、次回また剪定されるだけ。
  転記は同じ行を二重に書かない
- 失われるのは、古い Daily Note への追記だけが巻き戻ったとき。古いノートを開いている
  ことは少ないので受け入れる

使い方:
  python3 prune-done.py [--vault <path>] [--today YYYY-MM-DD] [--dry-run]

出力は 1 行の JSON。例外が起きても終了コード 0 で warnings に入れる（日報を止めない）。
"""
from __future__ import annotations

import argparse
import json
import os
import re
import sys
from datetime import date, timedelta

for s in (sys.stdout, sys.stderr):
    try:
        s.reconfigure(encoding="utf-8")
    except Exception:
        pass

# mirror: ~/.claude/skills/shared/integrations.md の vault / task_store
DEFAULT_VAULT = os.path.join(os.path.expanduser("~"), "ObsidianVault")
TASK_STORE_REL = os.path.join("00_meta", "tasks.md")
# mirror: ~/.claude/skills/shared/tasks-format.md「登録日と期間」
KEEP_DAYS = 30
ARCHIVE_HEADING = "## Done アーカイブ"
DONE_RE = re.compile(r"^- \[x\] (\d{4}-\d{2}-\d{2}) ", re.IGNORECASE)


def read(path: str) -> str:
    with open(path, "r", encoding="utf-8", newline="") as f:
        return f.read()


def write(path: str, text: str) -> None:
    with open(path, "w", encoding="utf-8", newline="") as f:
        f.write(text)


def daily_note_path(vault: str, d: str) -> str:
    """daily-notes.json の folder / format（Moment.js 形式）から組み立てる。"""
    folder, fmt = "10_daily", "YYYYMM/YYYY-MM-DD"
    try:
        cfg = json.loads(read(os.path.join(vault, ".obsidian", "daily-notes.json")))
        folder = cfg.get("folder") or folder
        fmt = cfg.get("format") or fmt
    except Exception:
        pass
    y, m, dd = d.split("-")
    rel = fmt.replace("YYYY", y).replace("MM", m).replace("DD", dd)
    return os.path.join(vault, folder, *rel.split("/")) + ".md"


def count_heading(lines: list[str], heading: str) -> int:
    return sum(1 for l in lines if l.rstrip() == heading)


def archive(vault: str, d: str, rows: list[str], nl: str, dry: bool, warnings: list[str]) -> list[str]:
    """rows を d の Daily Note へ転記し、ノートにあると確かめた行を返す。"""
    path = daily_note_path(vault, d)
    if os.path.exists(path):
        text = read(path)
    else:
        text = f"# {d}{nl}"
    lines = text.splitlines()
    n = count_heading(lines, ARCHIVE_HEADING)
    if n >= 2:
        warnings.append(f"{path} に `{ARCHIVE_HEADING}` が {n} 個ある。{d} 分は剪定しない")
        return []
    existing = {l.strip() for l in lines}
    add = [r for r in rows if r.strip() not in existing]
    if dry:
        return rows
    if add:
        body = text.rstrip("\r\n")
        if n == 0:
            body += f"{nl}{nl}{ARCHIVE_HEADING}"
        body += nl + nl.join(add) + nl
        os.makedirs(os.path.dirname(path), exist_ok=True)
        write(path, body)
    after = {l.strip() for l in read(path).splitlines()}
    return [r for r in rows if r.strip() in after]


def run(vault: str, today: date, dry: bool) -> dict:
    result = {"pruned": 0, "per_date": {}, "skipped_dates": [], "warnings": [], "dry_run": dry}
    warnings = result["warnings"]
    tasks = os.path.join(vault, TASK_STORE_REL)
    if not os.path.exists(tasks):
        warnings.append(f"捕捉箱が無い: {tasks}")
        return result
    original = read(tasks)
    nl = "\r\n" if "\r\n" in original else "\n"
    lines = original.splitlines()
    heads = [l.rstrip() for l in lines if l.startswith("## ")]
    dup = sorted({h for h in heads if heads.count(h) > 1})
    if dup:
        warnings.append(f"tasks.md の見出しが重複している（{', '.join(dup)}）。Sync の競合を解消してから再実行")
        return result
    if "## Done" not in heads:
        return result

    threshold = (today - timedelta(days=KEEP_DAYS)).isoformat()
    start = next(i for i, l in enumerate(lines) if l.rstrip() == "## Done") + 1
    end = next((i for i in range(start, len(lines)) if lines[i].startswith("## ")), len(lines))
    by_date: dict[str, list[str]] = {}
    for l in lines[start:end]:
        m = DONE_RE.match(l)
        if m and m.group(1) < threshold:
            by_date.setdefault(m.group(1), []).append(l)
    if not by_date:
        return result

    confirmed: set[str] = set()
    for d in sorted(by_date):
        ok = archive(vault, d, by_date[d], nl, dry, warnings)
        if len(ok) < len(by_date[d]):
            result["skipped_dates"].append(d)
        if ok:
            result["per_date"][d] = len(ok)
            confirmed.update(ok)
    result["pruned"] = sum(result["per_date"].values())
    if dry or not confirmed:
        return result

    kept = [l for i, l in enumerate(lines) if not (start <= i < end and l in confirmed)]
    text = re.sub(r"(?:" + re.escape(nl) + r"){3,}", nl * 2, nl.join(kept))
    if original.endswith(("\n", "\r\n")):
        text = text.rstrip("\r\n") + nl
    # 書く直前に読み直し、他の writer（Obsidian・hook）が書き換えていたら消さない。
    # 転記は済んでいるので、次回の実行で同じ行が重複なしで剪定される
    if read(tasks) != original:
        warnings.append("tasks.md が処理中に更新された。転記だけ済ませ、剪定は次回に回す")
        result["pruned"] = 0
        result["per_date"] = {}
        return result
    write(tasks, text)
    return result


def main() -> None:
    p = argparse.ArgumentParser()
    p.add_argument("--vault", default=DEFAULT_VAULT)
    p.add_argument("--today")
    p.add_argument("--dry-run", action="store_true")
    a = p.parse_args()
    try:
        today = date.fromisoformat(a.today) if a.today else date.today()
        res = run(os.path.expanduser(a.vault), today, a.dry_run)
    except Exception as e:  # 日報を止めない
        res = {"pruned": 0, "per_date": {}, "skipped_dates": [], "warnings": [f"例外: {e!r}"], "dry_run": a.dry_run}
    print(json.dumps(res, ensure_ascii=False))


if __name__ == "__main__":
    main()
