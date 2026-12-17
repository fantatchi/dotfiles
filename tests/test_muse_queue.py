import json
import os
import subprocess
import tempfile
import time
import unittest
from datetime import datetime, timedelta, timezone
from pathlib import Path

SOURCE = Path(__file__).resolve().parents[1]
BIN = SOURCE / "dot_local/bin"
FAKE_RUN = """#!/usr/bin/env python3
import json
import os
import sys
from pathlib import Path

agent, project, prompt = sys.argv[1:]
home = Path.home()
mode = (home / 'mode').read_text()
with (home / 'calls').open('a') as out:
    out.write(project + '\\n')
if mode == 'busy':
    sys.exit(75)
if mode == 'busy-stderr':
    print('muse-run: busy (interactive_session): local interactive claude (pid 42) in x', file=sys.stderr)
    sys.exit(75)
if mode in ('busy-rejects', 'inner-reject'):
    muse = home / '.muse'
    muse.mkdir(exist_ok=True)
    phase = 'outer' if mode == 'busy-rejects' else 'inner'
    row = {'agent': agent, 'project': project, 'phase': phase,
           'reason_code': 'lock_held', 'reason': 'lock held for ' + project}
    with (muse / 'rejects.jsonl').open('a') as out:
        out.write(json.dumps(row) + '\\n')
    if mode == 'busy-rejects':
        sys.exit(75)
if mode == 'active':
    (home / ('session-' + project)).touch()
if mode in ('done', 'needs_confirmation'):
    muse = home / '.muse'
    logs = muse / 'logs'
    logs.mkdir(parents=True, exist_ok=True)
    log = logs / f'20991231-010101-{project}-{agent}.log'
    message = '詳細' * 3000
    events = {
        'claude': {'type': 'result', 'result': message, 'extra': True},
        'codex': {'type': 'item.completed', 'item': {'type': 'agent_message', 'text': message}},
        'agy': {'event': 'result', 'result': {'status': 'SUCCESS', 'response': message}},
    }
    log.write_text(json.dumps(events[agent], ensure_ascii=False) + '\\n', encoding='utf-8')
    row = {'agent': agent, 'project': project, 'exit_code': 0, 'status': mode, 'log': str(log)}
    with (muse / 'runs.jsonl').open('a') as out:
        out.write(json.dumps(row) + '\\n')
"""


class QueueTest(unittest.TestCase):
    def setUp(self):
        temporary = tempfile.TemporaryDirectory()
        self.addCleanup(temporary.cleanup)
        self.home = Path(temporary.name)
        self.queue = self.home / "queue"
        for name in ("one", "two", "three", "four"):
            (self.home / "work" / name).mkdir(parents=True)
        tools = self.home / "bin"
        tools.mkdir()
        runner = tools / "fake-run"
        runner.write_text(FAKE_RUN)
        runner.chmod(0o700)
        tmux = tools / "tmux"
        tmux.write_text("""#!/bin/sh
test -z "${TMUX+x}" || exit 1
case "$1" in
has-session) test -f "$HOME/session-${3#=muse-}" ;;
list-sessions)
    for session in "$HOME"/session-*; do
        test -f "$session" && printf 'muse-%s\\n' "${session##*/session-}"
    done
    ;;
*) exit 1 ;;
esac
""")
        tmux.chmod(0o700)
        scope = tools / "systemd-run"
        scope.write_text("""#!/bin/sh
printf '%s\\n' "$@" > "$HOME/systemd-run-args"
while [ "$1" != "--unit" ]; do shift; done
shift 2
exec "$@"
""")
        scope.chmod(0o700)
        self.env = dict(os.environ, HOME=str(self.home), MUSE_QUEUE_HOME=str(self.queue),
                        MUSE_RUN_CMD=str(runner), PATH=f"{tools}:{os.environ['PATH']}")
        self.env.pop("INVOCATION_ID", None)
        self.mode("active")

    def command(self, cmd, *args, **kwargs):
        return subprocess.run([BIN / f"executable_{cmd}", *args], capture_output=True,
                              text=True, env=self.env, check=True, **kwargs).stdout

    def mode(self, value):
        (self.home / "mode").write_text(value)

    def submit(self, agent="codex", project="one", *options):
        return self.command("muse-submit", agent, project, "--prompt", "テスト", *options).strip()

    def tick(self):
        self.command("muse-queue-tick")

    def path(self, state, job):
        return self.queue / state / f"{job}.json"

    def result(self, job):
        return json.loads(self.path("results", job).read_text())

    def test_done_all_agents_with_full_results(self):
        self.mode("done")
        expected = "詳細" * 3000
        for project, agent in zip(("one", "two", "three"), ("claude", "codex", "agy")):
            with self.subTest(agent=agent):
                job = self.submit(agent, project)
                self.tick()
                self.assertTrue(self.path("running", job).exists())
                self.tick()
                result = self.result(job)
                self.assertEqual(result["status"], "done")
                self.assertTrue(self.path("done", job).exists())
                output = result["agent_result"].get("result", result["agent_result"].get("text"))
                if isinstance(output, dict):
                    output = output["response"]
                self.assertEqual(output, expected)
                self.assertEqual(result["log"], result["run"]["log"])
                markdown = self.path("results", job).with_suffix(".md").read_text()
                self.assertIn(f"## agent の最終出力\n\n```\n{expected}\n```", markdown)
                self.assertEqual(json.loads(self.command("muse-submit", "--wait", job, "--timeout", "0")), result)

    def test_systemd_detaches_muse_run_into_scope(self):
        self.mode("done")
        job = self.submit()
        self.tick()
        self.assertFalse((self.home / "systemd-run-args").exists())
        self.env["INVOCATION_ID"] = "test"
        second = self.submit(project="two")
        self.tick()
        args = (self.home / "systemd-run-args").read_text().splitlines()
        self.assertEqual(args[:6], ["--user", "--scope", "--quiet", "--collect", "--unit", f"muse-run-{second}"])
        self.assertEqual(args[6:8], [self.env["MUSE_RUN_CMD"], "codex"])
        self.tick()
        self.assertEqual(self.result(job)["status"], "done")
        self.assertEqual(self.result(second)["status"], "done")

    def test_busy_without_retry(self):
        self.mode("busy")
        job = self.submit()
        self.tick()
        self.assertEqual(self.result(job)["status"], "busy")
        self.tick()
        self.assertEqual((self.home / "calls").read_text().splitlines(), ["one"])
        self.assertFalse(self.path("inbox", job).exists())

    def test_retry_then_expire(self):
        self.mode("busy")
        job = self.submit("codex", "one", "--retry-until", "1h")
        self.tick()
        path = self.path("inbox", job)
        self.assertTrue(path.is_file())
        self.tick()
        self.assertEqual((self.home / "calls").read_text().splitlines(), ["one"])
        data = json.loads(path.read_text())
        yesterday = (datetime.now(timezone.utc) - timedelta(days=1)).isoformat()
        data["_next_attempt"] = yesterday
        path.write_text(json.dumps(data))
        self.tick()
        self.assertEqual((self.home / "calls").read_text().splitlines(), ["one", "one"])
        data = json.loads(path.read_text())
        data["retry_until"] = yesterday
        path.write_text(json.dumps(data))
        self.tick()
        self.assertEqual(self.result(job)["status"], "expired")

    def test_inner_busy_without_retry(self):
        self.mode("no-log")
        job = self.submit()
        self.tick()
        self.assertTrue(self.path("running", job).exists())
        self.tick()
        self.assertEqual(self.result(job)["status"], "busy")

    def test_inner_busy_schedules_retry(self):
        self.mode("no-log")
        job = self.submit("codex", "one", "--retry-until", "1h")
        self.tick()
        before = datetime.now(timezone.utc)
        self.tick()
        after = datetime.now(timezone.utc)
        data = json.loads(self.path("inbox", job).read_text())
        retry_at = datetime.fromisoformat(data["_next_attempt"])
        self.assertLessEqual(before + timedelta(minutes=15), retry_at)
        self.assertLessEqual(retry_at, after + timedelta(minutes=15))
        self.assertFalse(self.path("running", job).exists())
        self.assertFalse(self.path("results", job).exists())
        self.tick()
        self.assertEqual((self.home / "calls").read_text().splitlines(), ["one"])

    def audit_rows(self, status):
        rows = [json.loads(line) for line in (self.queue / "audit.jsonl").read_text().splitlines()]
        return [row for row in rows if row["status"] == status]

    def test_busy_reason_from_stderr(self):
        self.mode("busy-stderr")
        job = self.submit()
        self.tick()
        result = self.result(job)
        self.assertEqual(result["status"], "busy")
        self.assertEqual(result["reason_code"], "interactive_session")
        self.assertIn("pid 42", result["reason"])
        self.assertEqual(self.audit_rows("busy")[0]["reason_code"], "interactive_session")

    def test_busy_reason_from_rejects_on_retry_then_expire(self):
        muse = self.home / ".muse"
        muse.mkdir()
        # 起動前からある行は拾わない。
        stale = {"agent": "codex", "project": "one", "reason_code": "session_running", "reason": "old"}
        (muse / "rejects.jsonl").write_text(json.dumps(stale) + "\n")
        self.mode("busy-rejects")
        job = self.submit("codex", "one", "--retry-until", "1h")
        self.tick()
        retry = self.audit_rows("retry_scheduled")[0]
        self.assertEqual((retry["reason_code"], retry["reason"]), ("lock_held", "lock held for one"))
        path = self.path("inbox", job)
        data = json.loads(path.read_text())
        data["retry_until"] = (datetime.now(timezone.utc) - timedelta(days=1)).isoformat()
        path.write_text(json.dumps(data))
        self.tick()
        result = self.result(job)
        self.assertEqual(result["status"], "expired")
        self.assertEqual(result["reason_code"], "lock_held")
        self.assertEqual(result["last_busy"]["phase"], "outer")
        self.assertEqual(self.audit_rows("expired")[0]["reason_code"], "lock_held")

    def test_inner_reject_reason(self):
        self.mode("inner-reject")
        job = self.submit()
        self.tick()
        self.tick()
        result = self.result(job)
        self.assertEqual((result["status"], result["reason_code"]), ("busy", "lock_held"))
        self.assertEqual(result["last_busy"]["phase"], "inner")

    def test_inner_without_reject_is_no_session(self):
        self.mode("no-log")
        job = self.submit()
        self.tick()
        self.tick()
        self.assertEqual(self.result(job)["reason_code"], "no_session")

    def test_deferred_reason_audited_once(self):
        first = self.submit()
        same = self.submit("agy", "one")
        self.tick()
        self.tick()
        deferred = self.audit_rows("deferred")
        self.assertEqual([(row["id"], row["reason_code"]) for row in deferred], [(same, "project_running")])
        data = json.loads(self.path("inbox", same).read_text())
        self.assertEqual(data["_last_busy"]["reason_code"], "project_running")
        self.assertTrue(self.path("running", first).exists())

    def test_global_limit_reason(self):
        self.env["TMUX"] = "test-server"
        (self.home / "session-three").touch()
        (self.home / "session-four").touch()
        self.submit()
        self.tick()
        self.assertEqual(self.audit_rows("deferred")[0]["reason_code"], "global_limit")

    def test_invalid_json_and_project(self):
        job = self.submit()
        self.path("inbox", job).write_text("{")
        missing = self.submit("codex", "missing")
        self.tick()
        self.assertEqual(self.result(job)["status"], "failed")
        self.assertTrue(self.path("failed", job).is_file())
        self.assertEqual(self.result(missing)["status"], "failed")
        self.assertIn("existing directory", self.result(missing)["reason"])

    def test_project_and_global_limits(self):
        first = self.submit()
        same = self.submit("agy", "one")
        second = self.submit("codex", "two")
        third = self.submit("agy", "three")
        self.tick()
        self.assertEqual({p.stem for p in (self.queue / "running").glob("*.json")}, {first, second})
        self.assertTrue(self.path("inbox", same).exists())
        self.assertTrue(self.path("inbox", third).exists())

    def test_external_sessions_count_toward_global_limit(self):
        self.env["TMUX"] = "test-server"
        (self.home / "session-three").touch()
        (self.home / "session-four").touch()
        job = self.submit()
        self.tick()
        self.assertTrue(self.path("inbox", job).exists())
        self.assertFalse((self.home / "calls").exists())

    def test_claude_limit_leaves_room_for_other_agent(self):
        first = self.submit("claude", "one")
        waiting = self.submit("claude", "two")
        other = self.submit("agy", "three")
        self.tick()
        self.assertEqual({p.stem for p in (self.queue / "running").glob("*.json")}, {first, other})
        self.assertTrue(self.path("inbox", waiting).exists())

    def test_interrupted_ignores_runs_before_offset(self):
        muse = self.home / ".muse"
        muse.mkdir()
        stale = {"project": "one", "agent": "codex", "status": "done",
                 "log": str(muse / "logs/20000101-000000-one-codex.log")}
        (muse / "runs.jsonl").write_text(json.dumps(stale) + "\n")
        job = self.submit()
        self.tick()
        logs = muse / "logs"
        logs.mkdir()
        (logs / "20991231-010101-one-codex.log").touch()
        (self.home / "session-one").unlink()
        self.tick()
        self.assertEqual(self.result(job)["status"], "interrupted")

    def test_cleanup_after_thirty_days(self):
        self.tick()
        for state, suffix in (("done", ".json"), ("failed", ".json"), ("results", ".md"),
                              ("results", ".json")):
            path = self.queue / state / f"old{suffix}"
            path.touch()
            old = time.time() - 31 * 86400
            os.utime(path, (old, old))
            (path.parent / f"recent{suffix}").touch()
        self.tick()
        self.assertFalse(list(self.queue.glob("*/old.*")))
        self.assertEqual(len(list(self.queue.glob("*/recent.*"))), 4)

    def test_stuck_is_audited_once_without_ending_job(self):
        job = self.submit()
        self.tick()
        running = self.path("running", job)
        data = json.loads(running.read_text())
        data["_started_at"] = (datetime.now(timezone.utc) - timedelta(minutes=31)).isoformat()
        running.write_text(json.dumps(data))
        self.tick()
        self.tick()
        audit = [json.loads(line)["status"] for line in (self.queue / "audit.jsonl").read_text().splitlines()]
        self.assertEqual(audit, ["submitted", "running", "stuck"])
        self.assertTrue(running.exists())
        self.assertFalse(self.path("results", job).exists())

    def test_confirmation_status(self):
        self.mode("needs_confirmation")
        job = self.submit()
        self.tick()
        self.tick()
        self.assertEqual(self.result(job)["status"], "needs_confirmation")

    def test_prompt_reference_stdin_and_context(self):
        prompt = self.home / "task.txt"
        prompt.write_text("a task")
        job = self.command("muse-submit", "codex", "one", "--prompt-file", str(prompt)).strip()
        data = json.loads(self.path("inbox", job).read_text())
        self.assertEqual(data["prompt_file"], str(prompt))
        self.assertNotIn("prompt", data)
        job = self.command("muse-submit", "codex", "one", "-", input="via stdin").strip()
        self.assertEqual(json.loads(self.path("inbox", job).read_text())["prompt"], "via stdin")
        template = self.home / ".claude/muse/prompt-template.md"
        template.parent.mkdir(parents=True)
        template.write_bytes((SOURCE / "dot_claude/muse/prompt-template.md").read_bytes())
        self.assertIn("inbox: 2", self.command("muse-submit", "--list"))
        for agent, invocation in (("claude", "Skill ツールで context-load を必ず呼ぶ"),
                                  ("codex", "$context-load"),
                                  ("agy", "~/.agents/skills/context-load/SKILL.md を読んで従う")):
            job = self.submit(agent, "one", "--ctx")
            wrapped = json.loads(self.path("inbox", job).read_text())["prompt"]
            self.assertIn(invocation, wrapped)
            self.assertIn("2. 依頼: テスト", wrapped)
            self.assertIn("7. 最後の出力", wrapped)


if __name__ == "__main__":
    unittest.main()
