// Linux / Windows: node --test tests/skill-usage.test.js
// 一時ディレクトリを HOME にして skill-usage.js を実行する。実際の台帳には触れない。
const { test } = require('node:test');
const assert = require('node:assert/strict');
const fs = require('node:fs');
const os = require('node:os');
const path = require('node:path');
const { spawnSync } = require('node:child_process');

const SCRIPT = path.resolve(__dirname, '../dot_claude/scripts/skill-usage.js');
const daysAgo = n => new Date(Date.now() - n * 86400000).toISOString().slice(0, 10);

function setup(t) {
  const home = fs.mkdtempSync(path.join(os.tmpdir(), 'skill-usage-'));
  t.after(() => fs.rmSync(home, { recursive: true, force: true }));
  const write = (rel, text) => {
    const p = path.join(home, rel);
    fs.mkdirSync(path.dirname(p), { recursive: true });
    fs.writeFileSync(p, text);
  };
  write('.claude/skills/foo/SKILL.md', '---\nname: foo\n---\n');
  write('.claude/projects/p/s1.jsonl', JSON.stringify({
    type: 'user', sessionId: 's1', timestamp: `${daysAgo(10)}T00:00:00Z`,
    message: { content: '<command-name>/foo</command-name>' },
  }) + '\n');
  const ledger = path.join(home, '.claude/state/skill-usage.json');
  const run = () => spawnSync(process.execPath, [SCRIPT, '--json'], {
    encoding: 'utf8', env: { ...process.env, HOME: home, USERPROFILE: home },
  });
  return { home, write, ledger, run };
}

test('2 回実行しても件数は増えない', t => {
  const { run } = setup(t);
  run();
  assert.equal(JSON.parse(run().stdout).rows[0].sessions, 1);
});

test('台帳が壊れていたら上書きせずに止まる', t => {
  const { write, ledger, run } = setup(t);
  write('.claude/state/skill-usage.json', '{x');
  assert.equal(run().status, 1);
  assert.equal(fs.readFileSync(ledger, 'utf8'), '{x');
});

test('追加日が分からなければ観測日数は null', t => {
  const { run } = setup(t);
  assert.equal(JSON.parse(run().stdout).rows[0].observedDays, null);
});

test('観測日数は、古い環境ではなく最も遅く始めた環境から数える', t => {
  const { write, run } = setup(t);
  write('.claude/state/skill-usage.json', JSON.stringify({
    version: 1, since: daysAgo(200), machines: { old: daysAgo(1) }, env_since: { old: daysAgo(200) },
    added: { foo: daysAgo(300) }, skills: {},
  }));
  assert.equal(JSON.parse(run().stdout).rows[0].observedDays, 10);
});

test('追加日は dotfiles の履歴から取り、改名をさかのぼる', t => {
  const { home, write, run } = setup(t);
  const repo = path.join(home, '.local/share/chezmoi');
  const git = (date, ...args) => {
    const r = spawnSync('git', ['-C', repo, '-c', 'user.name=t', '-c', 'user.email=user1@example.com', ...args], {
      encoding: 'utf8', env: { ...process.env, GIT_AUTHOR_DATE: `${date}T12:00:00Z`, GIT_COMMITTER_DATE: `${date}T12:00:00Z` },
    });
    assert.equal(r.status, 0, r.stderr);
  };
  write('.local/share/chezmoi/dot_claude/skills/old-foo/SKILL.md', '---\nname: foo\n---\n本文\n');
  git(daysAgo(5), 'init', '-q');
  git(daysAgo(5), 'add', '.');
  git(daysAgo(5), 'commit', '-qm', 'add');
  git(daysAgo(2), 'mv', 'dot_claude/skills/old-foo', 'dot_claude/skills/foo');
  git(daysAgo(2), 'commit', '-qm', 'rename');
  const [row] = JSON.parse(run().stdout).rows;
  assert.equal(row.added, daysAgo(5));
  assert.equal(row.observedDays, 5);
});
