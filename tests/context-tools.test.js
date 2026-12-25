// Linux: node --test tests/context-tools.test.js
// context-tools.js（完了 entry の退避と、注入用の抜粋）を一時ディレクトリの fixture で確かめる。
const { test } = require('node:test');
const assert = require('node:assert/strict');
const fs = require('node:fs');
const os = require('node:os');
const path = require('node:path');
const { spawnSync } = require('node:child_process');

const script = path.resolve(__dirname, '../dot_claude/scripts/context-tools.js');
const TODAY = '2026-12-03';

function project(t, wip, { eol = '\n', bom = false } = {}) {
  const root = fs.mkdtempSync(path.join(os.tmpdir(), 'context-tools-'));
  t.after(() => fs.rmSync(root, { recursive: true, force: true }));
  fs.mkdirSync(path.join(root, '.claude'));
  const lines = ['---', 'updated: 2026-12-03T10:00:00', '---', '', '## 概要', '', 'x', '',
    '## 進行中の作業', '', ...wip, '', '## 判断メモ', '', '- 残す判断', ''];
  const ctx = path.join(root, '.claude', 'context.md');
  fs.writeFileSync(ctx, (bom ? '﻿' : '') + lines.join(eol));
  const arc = path.join(root, '.claude', 'context-archive.md');
  const run = (...extra) => {
    const r = spawnSync('node', [script, 'archive', root, '--today', TODAY, ...extra], { encoding: 'utf8' });
    assert.equal(r.status, 0, r.stderr);
    return JSON.parse(r.stdout);
  };
  return { ctx, arc, run, read: f => fs.readFileSync(f, 'utf8') };
}

// 最低 3 件の保護に掛からないよう、新しい未完了 entry を 3 件先頭に置く
const fresh = ['- 2026-12-03（作業中）: a', '- 2026-12-03: b', '- 2026-12-02（作業中）: c'];

test('前日以前の完了 entry を原文のまま退避し、当日・未完了は残す', t => {
  const p = project(t, [...fresh,
    '- 2026-12-03（完了）: 当日の完了',
    '- 2026-12-01（Claude・記事の公開、完了）: 公開した',
    '  - 子の行も一緒に移る',
    '- 2026-11-30（未完了）: まだ',
    '- 2026-11-28（完了）: 残: なし',
    '- 2026-11-27（終了）: 終わった']);
  const r = p.run();
  assert.equal(r.moved, 3);
  assert.equal(r.stubbed, 0);
  const ctx = p.read(p.ctx);
  assert.match(ctx, /当日の完了/);
  assert.match(ctx, /未完了/);
  assert.doesNotMatch(ctx, /公開した|子の行|残: なし|終わった/);
  assert.match(ctx, /## 判断メモ\n\n- 残す判断/);
  const arc = p.read(p.arc);
  assert.match(arc, /<!-- archive-anchor -->\n- 2026-12-01（Claude・記事の公開、完了）: 公開した\n  - 子の行も一緒に移る\n- 2026-11-28/);
  assert.equal(r.old_not_moved, 2); // 12-02 の作業中、11-30 の未完了
});

test('未消化の「残:」がある entry は退避し、context.md に残だけを 1 行で置く', t => {
  const long = 'あ'.repeat(200);
  const p = project(t, [...fresh,
    '- 2026-11-29（完了）: 公開した。残: 実画面は未確認（詳細: log.md）',
    '- 2026-11-28（完了）: 本文', '  - 残: ' + long]);
  const r = p.run();
  assert.equal(r.moved, 2);
  assert.equal(r.stubbed, 2);
  const ctx = p.read(p.ctx);
  assert.match(ctx, /^- 2026-11-29（退避済み）: 公開した ／残: 実画面は未確認$/m);
  assert.match(ctx, new RegExp('^- 2026-11-28（退避済み）: 本文 ／残: ' + 'あ'.repeat(150) + '…$', 'm'));
  assert.match(p.read(p.arc), /公開した。残: 実画面は未確認（詳細: log.md）/);
  // 置いた 1 行は、日付が古くなっても次回以降に動かさない
  const again = spawnSync('node', [script, 'archive', path.dirname(path.dirname(p.ctx)), '--today', '2027-03-01'], { encoding: 'utf8' });
  assert.equal(again.status, 0, again.stderr);
  assert.match(p.read(p.ctx), /2026-11-29（退避済み）/);
  assert.equal(JSON.parse(again.stdout).stubs_total, 2);
});

test('完了マークが無くても 30 日を超えた entry は退避する', t => {
  const p = project(t, [...fresh, '- 2026-11-03（夜）: 30 日ちょうど', '- 2026-11-02: 31 日前', '- 2026-10-01（未完了）: 古い未完了']);
  const r = p.run();
  assert.equal(r.moved, 2);
  const ctx = p.read(p.ctx);
  assert.match(ctx, /30 日ちょうど/);
  assert.match(ctx, /^- 2026-11-02（退避済み）: 31 日前 ／残: 未完了のまま退避（原文は context-archive.md）$/m);
  assert.match(ctx, /^- 2026-10-01（退避済み）: 古い未完了 ／残: 未完了のまま退避/m);
  assert.equal(r.stubbed, 2);
});

test('新しい順に 3 件は完了でも残す', t => {
  const p = project(t, ['- 2026-12-01（完了）: 一', '- 2026-11-30（完了）: 二', '- 2026-11-29（完了）: 三', '- 2026-11-28（完了）: 四']);
  const r = p.run();
  assert.equal(r.moved, 1);
  assert.match(p.read(p.ctx), /一[\s\S]*二[\s\S]*三/);
  assert.match(p.read(p.arc), /四/);
});

test('日付のない行と空行は残し、空行の連続は 1 行に畳む', t => {
  const p = project(t, [...fresh, '', '- 2026-11-20（完了）: 移る', '', '- （11/16 以前はローテーションで削除）']);
  p.run();
  const ctx = p.read(p.ctx);
  assert.match(ctx, /- 2026-12-02（作業中）: c\n\n- （11\/16 以前はローテーションで削除）/);
});

test('2 回目は前置き追記になり、同じ entry を二重に移さない', t => {
  const p = project(t, [...fresh, '- 2026-11-20（完了）: 古い']);
  p.run();
  fs.writeFileSync(p.ctx, p.read(p.ctx).replace('- 2026-12-02（作業中）: c', '- 2026-12-02（作業中）: c\n- 2026-11-25（完了）: 新しい'));
  assert.equal(p.run().moved, 1);
  assert.equal(p.run().moved, 0);
  const arc = p.read(p.arc);
  assert.ok(arc.indexOf('新しい') < arc.indexOf('古い'));
  assert.equal(arc.match(/古い/g).length, 1);
});

test('--dry-run は件数だけ返し、ファイルを書かない', t => {
  const p = project(t, [...fresh, '- 2026-11-20（完了）: 移る']);
  const before = p.read(p.ctx);
  const r = p.run('--dry-run');
  assert.equal(r.moved, 1);
  assert.ok(r.bytes_after < r.bytes_before);
  assert.equal(p.read(p.ctx), before);
  assert.equal(fs.existsSync(p.arc), false);
});

test('CRLF・BOM 付きの context.md は形式を保ったまま書き戻す', t => {
  const p = project(t, [...fresh, '- 2026-11-20（完了）: 移る'], { eol: '\r\n', bom: true });
  assert.equal(p.run().moved, 1);
  const ctx = p.read(p.ctx);
  assert.ok(ctx.startsWith('﻿'));
  assert.doesNotMatch(ctx.replace(/\r\n/g, ''), /\n/);
  assert.match(p.read(p.arc), /\r\n- 2026-11-20（完了）: 移る\r\n/);
});

test('退避先のアンカーが消されていたら何も書かずに失敗する', t => {
  const p = project(t, [...fresh, '- 2026-11-20（完了）: 移る']);
  fs.writeFileSync(p.arc, '# 手で書き換えた\n');
  const before = p.read(p.ctx);
  const r = spawnSync('node', [script, 'archive', path.dirname(path.dirname(p.ctx)), '--today', TODAY], { encoding: 'utf8' });
  assert.equal(r.status, 1);
  assert.match(r.stderr, /archive-anchor/);
  assert.equal(p.read(p.ctx), before);
});

test('entry 内の空行・インデントの無い行・コードブロックも entry と一緒に移る', t => {
  const p = project(t, [...fresh,
    '- 2026-11-20（完了）: 本体', '  - 子1', '', '  - 子2（空行の後）', '続きの段落', '```', '- 2026-10-01 フェンス内の行', '```',
    '', '- （11/16 以前の注記）']);
  const r = p.run();
  assert.equal(r.moved, 1);
  const ctx = p.read(p.ctx);
  assert.doesNotMatch(ctx, /子1|子2|続きの段落|フェンス内|```/);
  assert.match(ctx, /- 2026-12-02（作業中）: c\n\n- （11\/16 以前の注記）/);
  assert.match(p.read(p.arc), /- 2026-11-20（完了）: 本体\n  - 子1\n\n  - 子2（空行の後）\n続きの段落\n```\n- 2026-10-01 フェンス内の行\n```\n/);
});

test('完了は括弧内を区切った語との完全一致で判定し、否定・予定の語や入れ子の括弧を取り違えない', t => {
  const p = project(t, [...fresh,
    '- 2026-11-20（完了・v4 再レビュー）: 移る1',
    '- 2026-11-20（Claude・バッチ 3（コラム 11 本）、完了）: 移る2',
    '- 2026-11-20（夕方・終了）: 移る3',
    '- 2026-11-20（終了条件を検討中）: 残る1',
    '- 2026-11-20（未クローズ）: 残る2',
    '- 2026-11-20（完了確認待ち）: 残る3']);
  assert.equal(p.run().moved, 3);
  const ctx = p.read(p.ctx);
  assert.doesNotMatch(ctx, /移る/);
  assert.match(ctx, /残る1[\s\S]*残る2[\s\S]*残る3/);
});

test('「残: 特になし」などは退避済みの 1 行を作らず、1 行には「残:」のある行だけを入れる', t => {
  const p = project(t, [...fresh,
    '- 2026-11-20（完了）: a 残: 特になし', '- 2026-11-19（完了）: b', '  - 残: -',
    '- 2026-11-18（完了）: c', '  - 残: 実機確認', '  - 参考: commit abc123']);
  const r = p.run();
  assert.equal(r.moved, 3);
  assert.equal(r.stubbed, 1);
  assert.match(p.read(p.ctx), /^- 2026-11-18（退避済み）: c ／残: 実機確認$/m);
});

test('残す entry の中の連続した空行は畳まない', t => {
  const p = project(t, ['- 2026-12-03: a', '  ```', '  x', '', '', '  y', '  ```', ...fresh.slice(1), '- 2026-11-20（完了）: 移る']);
  p.run();
  assert.match(p.read(p.ctx), /  x\n\n\n  y/);
});

function excerpt(t, text, section, max) {
  const dir = fs.mkdtempSync(path.join(os.tmpdir(), 'context-tools-'));
  t.after(() => fs.rmSync(dir, { recursive: true, force: true }));
  const f = path.join(dir, 'context.md');
  fs.writeFileSync(f, text);
  const r = spawnSync('node', [script, 'excerpt', f, section, String(max)], { encoding: 'utf8' });
  assert.equal(r.status, 0, r.stderr);
  return r.stdout;
}

test('excerpt は entry 単位で上限まで出し、残りの件数を示す', t => {
  const out = excerpt(t, '## 進行中の作業\n\n- 一二三\n  - 子\n- 四五六\n- 七八九\n## 次\n', '進行中の作業', 17);
  assert.equal(out, '- 一二三\n  - 子\n- 四五六\n（ほか 1 件。全文は .claude/context.md）\n');
});

test('excerpt は判断メモの太字見出しと ### 見出しも 1 件と数える', t => {
  const out = excerpt(t, '## 判断メモ\n**A**（12-01）: あ\n続き\n### B\nい\n', '判断メモ', 18);
  assert.equal(out, '**A**（12-01）: あ\n続き\n（ほか 1 件。全文は .claude/context.md）\n');
});

test('excerpt は先頭 1 件だけで上限を超えたらその entry を上限で切る', t => {
  const out = excerpt(t, '## 進行中の作業\n- あいうえおかきくけこ\n- 次\n', '進行中の作業', 5);
  assert.equal(out, '- あいう…\n（ほか 1 件。全文は .claude/context.md）\n');
});

test('excerpt は 1 件しかない entry を切ったときも全文の場所を示す', t => {
  const out = excerpt(t, '## 判断メモ\n' + 'あ'.repeat(30) + '\n', '判断メモ', 10);
  assert.equal(out, 'あ'.repeat(10) + '…\n（以下略。全文は .claude/context.md）\n');
});

test('excerpt はセクションが無ければ何も出さない', t => {
  assert.equal(excerpt(t, '## 別\n- x\n', '判断メモ', 100), '');
});

test('「残: なし」の後ろに文が続いても残なしとし、未消化をうかがわせる語があれば残す', t => {
  const p = project(t, [...fresh,
    '- 2026-11-20（完了）: a 残: なし。作業ログ: x.md', '- 2026-11-19（完了）: b 残: なし（打ち切りは PR #72）',
    '- 2026-11-18（記事の公開、完了）: c 残: なし。ただし実機は未確認', '- 2026-10-01: 古い。残: なし']);
  const r = p.run();
  assert.equal(r.moved, 4);
  assert.equal(r.stubbed, 1);
  assert.match(p.read(p.ctx), /^- 2026-11-18（退避済み）: 記事の公開 ／残: なし。ただし実機は未確認$/m);
});

test('excerpt は進行中の作業で未完了を先に出し、入らない entry は飛ばす', t => {
  const out = excerpt(t, '## 進行中の作業\n- 2026-12-03（完了）: 終\n- 2026-12-02: 残り\n- 2026-12-01: ' + 'あ'.repeat(60) + '\n- 2026-11-30: 短い\n', '進行中の作業', 60);
  assert.equal(out, '- 2026-12-02: 残り\n- 2026-11-30: 短い\n- 2026-12-03（完了）: 終\n（ほか 1 件。全文は .claude/context.md）\n');
});

test('excerpt は長い entry を縮めても「残:」を落とさない', t => {
  const out = excerpt(t, '## 進行中の作業\n- 2026-12-02: ' + 'あ'.repeat(900) + '。残: 実機確認\n- 2026-12-01: 次\n', '進行中の作業', 2000);
  const [first, second] = out.split('\n');
  assert.equal([...first].length, 500);
  assert.match(first, /… 残: 実機確認$/);
  assert.equal(second, '- 2026-12-01: 次');
});

test('excerpt は判断メモを日付の新しい順に出し、日付なしは後ろ、見出しの日付は下の項目に効く', t => {
  const out = excerpt(t, '## 判断メモ\n- 日付なし\n- 古い（2026-01-01）\n### 群（2026-06-01）\n- 子\n- **新しい**（2026-12-15）: 2020-01-01 の話\n', '判断メモ', 1000);
  assert.equal(out, '- **新しい**（2026-12-15）: 2020-01-01 の話\n### 群（2026-06-01）\n- 子\n- 古い（2026-01-01）\n- 日付なし\n');
});

test('excerpt は Next の並びを変えない', t => {
  assert.equal(excerpt(t, '## Next\n- [ ] b @added:2026-01-01\n- [ ] a @added:2026-12-01\n', 'Next', 100), '- [ ] b @added:2026-01-01\n- [ ] a @added:2026-12-01\n');
});

test('excerpt は「残: なし」の entry を完了と同じく後ろに回す', t => {
  const out = excerpt(t, '## 進行中の作業\n- 2026-12-02（退避済み）: 残: なし。x\n- 2026-12-01: 続き\n', '進行中の作業', 100);
  assert.equal(out, '- 2026-12-01: 続き\n- 2026-12-02（退避済み）: 残: なし。x\n');
});

// Windows 側の ~/.claude/context.md は WSL へのリンク。退避でリンクが実ファイルに置き換わらないこと
test('context.md がリンクでも、リンクを残したまま実体と、実体側の退避先を更新する', t => {
  const real = project(t, [...fresh, '- 2026-11-28（完了）: 終わった']);
  const link = project(t, ['- 使わない']);
  fs.rmSync(link.ctx);
  fs.symlinkSync(real.ctx, link.ctx);
  assert.equal(link.run().moved, 1);
  assert.ok(fs.lstatSync(link.ctx).isSymbolicLink());
  assert.doesNotMatch(real.read(real.ctx), /終わった/);
  assert.match(real.read(real.arc), /終わった/);
  assert.equal(fs.existsSync(link.arc), false);
});
