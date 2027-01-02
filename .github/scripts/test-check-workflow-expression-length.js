#!/usr/bin/env node
/**
 * test-check-workflow-expression-length.js
 *
 * check-workflow-expression-length.js 自身の試験。
 * 前便で「検査自身の試験がどこからも実行されず、骨抜きにしても CI が緑のまま
 * 通った」事故が起きているため、この試験を必ず付ける（本スクリプトの実行は
 * workflow-expression-length-guard.yml から呼ばれる）。
 *
 * 実測（2027-01-02）を再現する形で、疑似ワークフローを一時ディレクトリに作り、
 * check-workflow-expression-length.js を子プロセスとして実行して検証する。
 *
 * 使用方法:
 *   node .github/scripts/test-check-workflow-expression-length.js
 *
 * 失敗時は終了コード1。依存は Node の標準モジュールのみ。
 */

'use strict';

const fs = require('fs');
const os = require('os');
const path = require('path');
const { spawnSync } = require('child_process');

const CHECK_SCRIPT = path.join(__dirname, 'check-workflow-expression-length.js');
const { extractRunBlocks, countExpressions, MAX_EXPRESSION_LENGTH, WARN_RATIO } = require(CHECK_SCRIPT);

let failures = 0;
let passed = 0;

function ok(desc, cond, detail) {
  if (cond) {
    passed += 1;
    console.log(`  OK ${desc}`);
  } else {
    failures += 1;
    console.error(`  NG ${desc}${detail ? ` — ${detail}` : ''}`);
  }
}

/** 一時ディレクトリに1本だけワークフローを置き、check-workflow-expression-length.js を実行する */
function runCheckOn(yamlContent) {
  const dir = fs.mkdtempSync(path.join(os.tmpdir(), 'wfexpr-test-'));
  fs.writeFileSync(path.join(dir, 'fake.yml'), yamlContent, 'utf8');
  const result = spawnSync(process.execPath, [CHECK_SCRIPT, dir], { encoding: 'utf8' });
  fs.rmSync(dir, { recursive: true, force: true });
  return result;
}

function makeRunBlock(indentSpaces, bodyText) {
  const pad = ' '.repeat(indentSpaces);
  // run: 行自体のインデントは pad+2。本文はそれより更に深くする（pad+4）
  const bodyPad = ' '.repeat(indentSpaces + 4);
  const bodyLines = bodyText.split('\n').map(l => (l ? bodyPad + l : l));
  return [
    'name: fake',
    'on: push',
    'jobs:',
    '  j:',
    '    runs-on: ubuntu-latest',
    '    steps:',
    `${pad}- name: s`,
    `${pad}  run: |`,
    ...bodyLines,
  ].join('\n');
}

/** prefix（${{ }} を含む）+ 埋め草で、本文の長さをちょうど targetLen にする */
function bodyOfLength(targetLen) {
  const prefix = '${{ github.run_id }}\n';
  if (targetLen <= prefix.length) {
    return prefix.slice(0, targetLen);
  }
  return prefix + 'a'.repeat(targetLen - prefix.length);
}

console.log('=== ケース1: 式を含み上限を超えるブロック → エラー ===');
{
  // 上限(21000)を確実に超える本文（余裕を持って+100）。${{ }} を含む
  const body = bodyOfLength(MAX_EXPRESSION_LENGTH + 100);
  ok('前提: 本文が上限以上', body.length >= MAX_EXPRESSION_LENGTH, `len=${body.length}`);
  const yaml = makeRunBlock(6, body);
  const res = runCheckOn(yaml);
  ok('終了コードが1', res.status === 1, `status=${res.status}`);
  ok('エラーを出力', /::error/.test(res.stderr) || /::error/.test(res.stdout), res.stderr + res.stdout);
}

console.log('=== ケース2: 式を含み上限の85%のブロック → 警告（落ちない） ===');
{
  const targetLen = Math.floor(MAX_EXPRESSION_LENGTH * 0.85);
  const body = bodyOfLength(targetLen);
  ok('前提: 本文が警告域（80%以上・上限未満）', body.length / MAX_EXPRESSION_LENGTH >= WARN_RATIO && body.length < MAX_EXPRESSION_LENGTH, `len=${body.length}`);
  const yaml = makeRunBlock(6, body);
  const res = runCheckOn(yaml);
  ok('終了コードが0（落ちない）', res.status === 0, `status=${res.status}`);
  ok('警告を出力', /::warning/.test(res.stderr) || /::warning/.test(res.stdout), res.stderr + res.stdout);
}

console.log('=== ケース3: 式を含まない40,000文字のブロック → 通る ===');
{
  const body = 'x'.repeat(40000);
  const yaml = makeRunBlock(6, body);
  const res = runCheckOn(yaml);
  ok('終了コードが0', res.status === 0, `status=${res.status}`);
  ok('エラーを出力しない', !/::error/.test(res.stderr) && !/::error/.test(res.stdout), res.stderr + res.stdout);
  ok('警告も出力しない', !/::warning/.test(res.stderr) && !/::warning/.test(res.stdout), res.stderr + res.stdout);
}

console.log('=== ケース4: run: ブロックが1つも無い入力 → エラー（飾り検査の防止） ===');
{
  const yaml = ['name: fake', 'on: push', 'jobs:', '  j:', '    runs-on: ubuntu-latest', '    steps:', '      - name: s', '        uses: actions/checkout@v5'].join('\n');
  const res = runCheckOn(yaml);
  ok('終了コードが1', res.status === 1, `status=${res.status}`);
  ok('エラーを出力', /::error/.test(res.stderr) || /::error/.test(res.stdout), res.stderr + res.stdout);
}

console.log('=== ケース5: 字下げの違うブロックを正しく取り出せる ===');
{
  const content = [
    'name: fake',
    'on: push',
    'jobs:',
    '  a:',
    '    runs-on: ubuntu-latest',
    '    steps:',
    '      - name: s1',
    '        run: |',
    '          line1',
    '          line2',
    '  b:',
    '    runs-on: ubuntu-latest',
    '    steps:',
    '      - name: s2',
    '        run: >-',
    '            deeper1',
    '            deeper2',
    '            deeper3',
    '',
  ].join('\n');
  const lines = content.split('\n');
  const blocks = extractRunBlocks(lines);
  ok('2つのブロックを検出', blocks.length === 2, `検出数=${blocks.length}`);
  if (blocks.length === 2) {
    ok('1つ目の本文が2行', blocks[0].body.split('\n').length === 2, blocks[0].body);
    ok('1つ目の本文の内容が一致', blocks[0].body === 'line1\nline2', JSON.stringify(blocks[0].body));
    ok('2つ目の本文が3行', blocks[1].body.split('\n').length === 3, blocks[1].body);
    ok('2つ目の本文の内容が一致', blocks[1].body === 'deeper1\ndeeper2\ndeeper3', JSON.stringify(blocks[1].body));
  }
}

console.log('=== 単体: countExpressions ===');
{
  ok('${{ }} 無しは0', countExpressions('echo hello') === 0);
  ok('${{ }} 2個を数える', countExpressions('${{ a }} and ${{ b }}') === 2);
}

console.log('');
console.log(`=== 結果: 成功 ${passed} 件・失敗 ${failures} 件 ===`);
if (failures > 0) {
  process.exitCode = 1;
}
