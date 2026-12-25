#!/usr/bin/env node
// context-tools.js - .claude/context.md を太らせないための補助（依存なし）
//
//   node context-tools.js archive <project-root> [--dry-run] [--today YYYY-MM-DD]
//     `## 進行中の作業` から、完了マーク付きで前日以前の entry と、完了マークが無くても 30 日を超えた
//     entry を、原文のまま .claude/context-archive.md へ移す（要約も削除もしない）。
//     本文に未消化の「残:」がある entry は、context.md に `（退避済み）` の 1 行だけを残す。
//     context-save スキルが保存の最後に呼ぶ。
//   node context-tools.js excerpt <file> <section> <max-chars>
//     `## <section>` を entry 単位で上限字数まで出す。context-inject.{sh,ps1} が呼ぶ。
//     進行中の作業は未完了を先に、判断メモは日付の新しい順に選ぶ。長い entry は縮め、入らない entry は飛ばす。
//
// entry の境界は context-save スキルの定義と同じ: トップレベルの `- YYYY-MM-DD` 行から、次のトップレベルの
// `- ` 行または `## ` 見出しの直前まで（空行・インデントの無い行・コードブロックも entry の一部）。
// 字数はコードポイント単位で数える（context-inject.sh の ${#OUT} と揃える）。

'use strict';
const fs = require('node:fs');
const path = require('node:path');

const WIP = '進行中の作業';
const DECISIONS = '判断メモ';
const ARCHIVE_NAME = 'context-archive.md';
const ANCHOR = '<!-- archive-anchor -->';
// 完了の判定は、日付直後の括弧の中を「、」「・」「,」で区切った語のどれかが、これらと完全に一致したときだけ。
// 「終了条件を検討中」「未クローズ」「完了確認待ち」のような語は完了とみなさない（2026-12-03 のレビュー）
const DONE_WORDS = new Set(['完了', 'クローズ', '終了', '残なし']);
// 「残:」の後ろがこれらなら未消化なしとみなす。「残: なし。作業ログ: …」「残: なし（…）」のように文が続く形も含む。
// ただし続きに未消化をうかがわせる語があれば、残ありとして扱う（消えるより残る側に倒す）
const EMPTY_REST = /^(?:なし|無し|特になし|特に無し|ない|無い|-|ー|—)\s*(?:$|[。.（(](.*)$)/;
const OPEN_WORDS = /未|待ち|要確認|ただし/;
const isEmptyRest = rest => {
  const m = rest.match(EMPTY_REST);
  return !!m && !OPEN_WORDS.test(m[1] || '');
};
const KEEP_MIN = 3;
const MAX_AGE_DAYS = 30;
const STUB = '退避済み';
const STUB_MAX = 150;
const TITLE_MAX = 40;
// 注入で 1 entry に使う上限。超えたら先頭と「残:」だけに縮める
const ENTRY_MAX = 500;

const len = s => [...s].length;

function readText(file) {
  const raw = fs.readFileSync(file, 'utf8');
  const bom = raw.startsWith('﻿');
  const text = bom ? raw.slice(1) : raw;
  const eol = text.includes('\r\n') ? '\r\n' : '\n';
  return { raw, bom, eol, lines: text.split(/\r?\n/) };
}

function writeAtomic(file, lines, { bom, eol }) {
  const tmp = path.join(path.dirname(file), `.${path.basename(file)}.tmp-${process.pid}`);
  let mode;
  try { mode = fs.statSync(file).mode; } catch { mode = 0o600; }
  fs.writeFileSync(tmp, (bom ? '﻿' : '') + lines.join(eol), { mode });
  fs.renameSync(tmp, file);
}

// `## name` の本文の行範囲 [start, end)。無ければ null
function sectionRange(lines, name) {
  const h = lines.indexOf('## ' + name);
  if (h < 0) return null;
  let end = h + 1;
  while (end < lines.length && !lines[end].startsWith('## ')) end++;
  return { start: h + 1, end };
}

function localToday() {
  const d = new Date();
  const p = n => String(n).padStart(2, '0');
  return `${d.getFullYear()}-${p(d.getMonth() + 1)}-${p(d.getDate())}`;
}

// 進行中の作業の本文を、日付付き entry とそれ以外の行に分ける。
// entry は `- YYYY-MM-DD` 行から、次のトップレベルの `- ` 行か本文の終わりまで（空行・インデントの無い行・
// コードブロックも含む）。コードブロックの中の `- ` 行は境界にしない。entry 末尾の空行は entry から外す。
function parseEntries(body) {
  const items = [];
  let fence = false;
  for (const line of body) {
    const top = !fence && line.startsWith('- ');
    if (/^\s*(```|~~~)/.test(line)) fence = !fence;
    const m = top && line.match(/^- (\d{4}-\d{2}-\d{2})/);
    if (top) items.push({ date: m ? m[1] : null, lines: [line] });
    else if (items.length) items[items.length - 1].lines.push(line);
    else items.push({ date: null, lines: [line] });
  }
  // 末尾の空行を独立させる（退避するときに区切りの空行を持っていかない）
  const out = [];
  for (const it of items) {
    let n = it.lines.length;
    while (n > 1 && it.lines[n - 1].trim() === '') n--;
    out.push({ date: it.date, lines: it.lines.slice(0, n) });
    for (const l of it.lines.slice(n)) out.push({ date: null, lines: [l] });
  }
  return out;
}

// 日付直後の括弧の中身（入れ子の括弧も対応。無ければ null）
function paren(entry) {
  const rest = entry.lines[0].slice(2 + 10).replace(/^\s+/, '');
  const chars = [...rest];
  if (chars[0] !== '（' && chars[0] !== '(') return null;
  let depth = 0;
  for (let i = 0; i < chars.length; i++) {
    if (chars[i] === '（' || chars[i] === '(') depth++;
    else if (chars[i] === '）' || chars[i] === ')') {
      if (--depth === 0) return chars.slice(1, i).join('');
    }
  }
  return null;
}

function isDone(entry) {
  const p = paren(entry);
  if (p === null) return false;
  return p.split(/[、・,，]/).some(w => DONE_WORDS.has(w.trim()));
}

const isStub = entry => paren(entry) === STUB;

const clip = (s, max) => (len(s) > max ? [...s].slice(0, max).join('') + '…' : s);

// entry の「残:」。未消化なら { rest }、「残: なし」だけなら { none: true }、書かれていなければ {}
function restOf(entry) {
  let none = false;
  for (const line of entry.lines) {
    const m = line.match(/残[:：]\s*(.*)$/);
    if (!m) continue;
    const rest = m[1].replace(/\s*（詳細[:：][^）]*）\s*$/, '').trim();
    if (rest && !isEmptyRest(rest)) return { rest: clip(rest, STUB_MAX) };
    none = true;
  }
  return none ? { none } : {};
}

// 何の entry かが分かる短い見出し。括弧の中（完了などの語は除く）、短すぎれば本文の最初の文
function titleOf(entry) {
  const p = paren(entry);
  const label = (p || '').split(/[、・,，]/).map(w => w.trim()).filter(w => w && !DONE_WORDS.has(w)).join('、');
  if (len(label) >= 4) return clip(label, TITLE_MAX);
  const after = entry.lines[0].slice(2 + 10).trim();
  const body = (p === null ? after : after.slice(p.length + 2)).replace(/^\s*[:：]\s*/, '');
  return clip(body.split(/。|\s*残[:：]/)[0].trim() || label || '見出しなし', TITLE_MAX);
}

// 退避した entry の代わりに context.md へ残す 1 行（不要なら null）。
// 未完了のまま期限で移す entry は、「残:」が書かれていなくても必ず 1 行を残す（2026-12-22。黙って見えなくなるため）
function stubFor(entry) {
  const { rest, none } = restOf(entry);
  if (rest) return `- ${entry.date}（${STUB}）: ${titleOf(entry)} ／残: ${rest}`;
  if (none || isDone(entry)) return null;
  return `- ${entry.date}（${STUB}）: ${titleOf(entry)} ／残: 未完了のまま退避（原文は ${ARCHIVE_NAME}）`;
}

function daysBefore(day, n) {
  const d = new Date(day + 'T00:00:00Z');
  d.setUTCDate(d.getUTCDate() - n);
  return d.toISOString().slice(0, 10);
}

function archive(root, { dryRun = false, today = localToday() } = {}) {
  // Windows 側の context.md は WSL へのリンク。rename はリンク自体を実ファイルに置き換えるので、
  // 先に実体のパスへ解決し、退避先も実体と同じフォルダに置く（2026-12-24 に置き換わって内容が分かれた）
  const ctxFile = fs.realpathSync(path.join(root, '.claude', 'context.md'));
  const arcLink = path.join(path.dirname(ctxFile), ARCHIVE_NAME);
  const arcFile = fs.existsSync(arcLink) ? fs.realpathSync(arcLink) : arcLink;
  const ctx = readText(ctxFile);
  const range = sectionRange(ctx.lines, WIP);
  const result = { moved: 0, stubbed: 0, kept: 0, stubs_total: 0, old_not_moved: 0, bytes_before: Buffer.byteLength(ctx.raw), bytes_after: Buffer.byteLength(ctx.raw), dry_run: dryRun };
  if (!range) return result;

  const items = parseEntries(ctx.lines.slice(range.start, range.end));
  const dated = items.filter(i => i.date && !isStub(i));
  const cutoff = daysBefore(today, MAX_AGE_DAYS);
  // 新しい順の上位 KEEP_MIN 件は必ず残す（日付が同じなら上にある方を新しいとみなす）
  const protectedSet = new Set(
    dated.map((e, i) => ({ e, i })).sort((a, b) => b.e.date.localeCompare(a.e.date) || a.i - b.i)
      .slice(0, KEEP_MIN).map(x => x.e));
  const moving = dated.filter(e => !protectedSet.has(e) &&
    ((e.date < today && isDone(e)) || e.date < cutoff));
  const stubs = new Map(moving.map(e => [e, stubFor(e)]).filter(([, s]) => s));
  result.moved = moving.length;
  result.stubbed = stubs.size;
  result.stubs_total = items.filter(isStub).length + stubs.size;
  result.kept = dated.length - moving.length;
  result.old_not_moved = dated.filter(e => e.date < today && !moving.includes(e)).length;
  if (result.kept + result.moved !== dated.length) throw new Error('entry 件数の検証に失敗');
  if (!moving.length) return result;

  // context.md の新しい本文。entry を抜いた跡の空行の連続は 1 行に畳む
  const body = [];
  for (const it of items) {
    if (moving.includes(it)) {
      if (stubs.has(it)) body.push(stubs.get(it));
      continue;
    }
    // entry を抜いた跡の空行の連続だけを 1 行に畳む（残す entry の中の空行には触らない）
    const blank = !it.date && it.lines.length === 1 && it.lines[0].trim() === '';
    if (blank && body.length && body[body.length - 1].trim() === '') continue;
    body.push(...it.lines);
  }
  const newCtx = [...ctx.lines.slice(0, range.start), ...body, ...ctx.lines.slice(range.end)];
  result.bytes_after = Buffer.byteLength((ctx.bom ? '﻿' : '') + newCtx.join(ctx.eol));

  // 退避先: アンカーの直後に新しい順で前置きする
  const sorted = moving.map((e, i) => ({ e, i }))
    .sort((a, b) => b.e.date.localeCompare(a.e.date) || a.i - b.i).map(x => x.e);
  const add = sorted.flatMap(e => e.lines);
  let arc;
  const arcExisted = fs.existsSync(arcFile);
  if (arcExisted) {
    arc = readText(arcFile);
    const a = arc.lines.indexOf(ANCHOR);
    if (a < 0) throw new Error(`${ARCHIVE_NAME} に ${ANCHOR} が無いため中止（手で消した場合は戻す）`);
    arc.lines.splice(a + 1, 0, ...add);
  } else {
    arc = { bom: false, eol: ctx.eol, lines: [
      '# 進行中の作業のアーカイブ', '',
      'context-save が `.claude/context.md` の `## 進行中の作業` から、完了した entry と 30 日を超えた entry を原文のまま移したもの（新しい順）。起動時の注入には入れない。',
      '', ANCHOR, ...add, ''] };
  }
  if (dryRun) return result;

  // 計算中に他の writer が書いていたら中止する
  if (fs.readFileSync(ctxFile, 'utf8') !== ctx.raw) throw new Error('context.md が処理中に更新されたため中止');
  const arcNow = fs.existsSync(arcFile) ? fs.readFileSync(arcFile, 'utf8') : null;
  if (arcNow !== (arcExisted ? arc.raw : null)) throw new Error('context-archive.md が処理中に更新されたため中止');
  writeAtomic(arcFile, arc.lines, arc);
  writeAtomic(ctxFile, newCtx, ctx);
  return result;
}

// entry の先頭とみなす行（進行中の作業の `- `、判断メモの `**見出し**` と `### `）
const BLOCK_START = /^(- |\*\*|### )/;

function excerpt(file, name, max) {
  if (!fs.existsSync(file)) return '';
  const { lines } = readText(file);
  const range = sectionRange(lines, name);
  if (!range) return '';
  const body = lines.slice(range.start, range.end);
  while (body.length && body[0].trim() === '') body.shift();
  while (body.length && body[body.length - 1].trim() === '') body.pop();
  const blocks = [];
  for (const l of body) {
    if (!blocks.length || BLOCK_START.test(l)) blocks.push([l]);
    else blocks[blocks.length - 1].push(l);
  }
  for (const b of blocks) while (b.length > 1 && b[b.length - 1].trim() === '') b.pop();
  const out = [];
  let used = 0, taken = 0, cut = false;
  for (const b of prioritize(blocks, name)) {
    let text = b.join('\n');
    if (len(text) > ENTRY_MAX && max > ENTRY_MAX) { text = shorten(b, text); cut = true; }
    const cost = len(text) + (out.length ? 1 : 0);
    if (used + cost > max) {
      if (out.length) continue; // 入らないものは飛ばし、後ろの短い entry を試す
      text = [...text].slice(0, max).join('') + '…'; cut = true;
      out.push(text); used = max; taken++;
      continue;
    }
    out.push(text); used += cost; taken++;
  }
  const rest = blocks.length - taken;
  if (rest > 0) out.push(`（ほか ${rest} 件。全文は .claude/${path.basename(file)}）`);
  else if (cut) out.push(`（以下略。全文は .claude/${path.basename(file)}）`);
  return out.join('\n');
}

// 出す順番。進行中の作業は未完了が先（「残: なし」は完了と同じ扱い）、判断メモは日付の新しい順（日付なしは後ろ）。ほかは書かれた順
function prioritize(blocks, name) {
  if (name === WIP) {
    const done = b => /^- \d{4}-\d{2}-\d{2}/.test(b[0]) && (isDone({ lines: b }) || !!restOf({ lines: b }).none);
    return [...blocks.filter(b => !done(b)), ...blocks.filter(done)];
  }
  if (name !== DECISIONS) return blocks;
  // 日付は先頭行の最初の YYYY-MM-DD。`### ` 見出しの下の項目は、自分の日付が無ければ見出しの日付を使う
  const own = b => (b[0].match(/\d{4}-\d{2}-\d{2}/) || [''])[0];
  let heading = '';
  const dated = blocks.map((b, i) => {
    if (b[0].startsWith('### ')) heading = own(b);
    return { b, i, date: own(b) || heading };
  });
  return dated.sort((x, y) => y.date.localeCompare(x.date) || x.i - y.i).map(x => x.b);
}

// 長い entry を先頭と「残:」に縮める
function shorten(block, text) {
  const { rest } = restOf({ lines: block });
  const tail = rest ? ` 残: ${rest}` : '';
  return [...text].slice(0, ENTRY_MAX - 1 - len(tail)).join('') + '…' + tail;
}

function main(argv) {
  const [cmd, ...args] = argv;
  if (cmd === 'archive') {
    const root = args.find(a => !a.startsWith('--'));
    if (!root) throw new Error('usage: archive <project-root> [--dry-run] [--today YYYY-MM-DD]');
    const t = args.indexOf('--today');
    const today = t >= 0 ? args[t + 1] : undefined;
    if (today !== undefined && !/^\d{4}-\d{2}-\d{2}$/.test(today)) throw new Error('--today は YYYY-MM-DD');
    process.stdout.write(JSON.stringify(archive(root, { dryRun: args.includes('--dry-run'), today })) + '\n');
  } else if (cmd === 'excerpt') {
    const [file, name, max] = args;
    if (!file || !name || !/^\d+$/.test(max || '')) throw new Error('usage: excerpt <file> <section> <max-chars>');
    const text = excerpt(file, name, Number(max));
    if (text) process.stdout.write(text + '\n');
  } else {
    throw new Error('usage: context-tools.js archive|excerpt ...');
  }
}

if (require.main === module) {
  try { main(process.argv.slice(2)); } catch (e) { process.stderr.write(`context-tools: ${e.message}\n`); process.exit(1); }
}

module.exports = { archive, excerpt, isDone, parseEntries };
