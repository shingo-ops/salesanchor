#!/usr/bin/env node
/**
 * test-check-run-block-python.js
 *
 * check-run-block-python.js 自身の試験。
 * 「検査自身の試験がどこからも実行されず、骨抜きにしても CI が緑のまま通った」
 * という前の便の教訓により、この試験を必ず付け、ワークフローからも呼ぶ。
 *
 * 2027-01-02 に loki-rules-apply.yml の本番反映で実際に起きた
 * IndentationError（run: ブロックの基準より深い位置に python3 -c の複数行の台本を
 * 書いていたため）を、疑似ワークフローで再現して検証する。
 *
 * 使用方法:
 *   node .github/scripts/test-check-run-block-python.js
 *
 * 失敗時は終了コード1。依存は Node の標準モジュールのみ。
 */

'use strict';

const fs = require('fs');
const os = require('os');
const path = require('path');
const { spawnSync } = require('child_process');

const CHECK_SCRIPT = path.join(__dirname, 'check-run-block-python.js');
const { findLeadingIndentProblem } = require(CHECK_SCRIPT);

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

/** 一時ディレクトリに疑似ワークフロー（複数可）を置き、check-run-block-python.js を実行する */
function runCheckOn(filesMap) {
  const dir = fs.mkdtempSync(path.join(os.tmpdir(), 'runblockpy-test-'));
  for (const [name, content] of Object.entries(filesMap)) {
    fs.writeFileSync(path.join(dir, name), content, 'utf8');
  }
  const result = spawnSync(process.execPath, [CHECK_SCRIPT, dir], { encoding: 'utf8' });
  fs.rmSync(dir, { recursive: true, force: true });
  return result;
}

console.log('=== ケース1: python3 -c の複数行台本を run: の基準と同じ字下げに置く → 通る ===');
{
  // "before_count=..." と "import json, sys" が両方とも同じ列（10 スペース）＝
  // run: ブロックの基準を取り除いた後、台本側は列0になる（事故当時「たまたま通っていた」形）。
  const yaml = [
    'name: fake',
    'on: push',
    'jobs:',
    '  j:',
    '    runs-on: ubuntu-latest',
    '    steps:',
    '      - name: s',
    '        run: |',
    '          set -euo pipefail',
    "          before_count=\"$(curl -s url | python3 -c '",
    '          import json, sys',
    '          print(1)',
    "          ')\"",
    '          echo "$before_count"',
  ].join('\n');
  const res = runCheckOn({ 'fake.yml': yaml });
  ok('終了コードが0', res.status === 0, `status=${res.status}\n${res.stdout}${res.stderr}`);
  ok('エラーを出力しない', !/::error/.test(res.stderr) && !/::error/.test(res.stdout), res.stderr + res.stdout);
  ok('台本1個を調べたと報告', /調べた台本 1 個/.test(res.stdout), res.stdout);
}

console.log('=== ケース2: while の中（基準より深い）に複数行台本を置く → エラー ===');
{
  // while ループの中身は「set -euo pipefail」より2スペース深い＝基準を取り除いても
  // 台本側に字下げが残る（2027-01-02 に実際に起きた形そのもの）。
  const yaml = [
    'name: fake',
    'on: push',
    'jobs:',
    '  j:',
    '    runs-on: ubuntu-latest',
    '    steps:',
    '      - name: s',
    '        run: |',
    '          set -euo pipefail',
    '          elapsed=0',
    '          while [ "$elapsed" -le 10 ]; do',
    "            count=\"$(curl -s url | python3 -c '",
    '            import json, sys',
    '            print(1)',
    "            ')\"",
    '            elapsed=$((elapsed + 1))',
    '          done',
  ].join('\n');
  const res = runCheckOn({ 'fake.yml': yaml });
  ok('終了コードが1', res.status === 1, `status=${res.status}\n${res.stdout}${res.stderr}`);
  ok('エラーを出力', /::error/.test(res.stderr) || /::error/.test(res.stdout), res.stderr + res.stdout);
  // "import json, sys" はファイルの13行目（1始まり）。出力にその行番号が含まれることを確かめる
  ok(
    '行番号13を含む',
    /line=13/.test(res.stderr) || /line=13/.test(res.stdout),
    res.stderr + res.stdout
  );
}

console.log('=== ケース3: 1行だけの台本 → 通る ===');
{
  const yaml = [
    'name: fake',
    'on: push',
    'jobs:',
    '  j:',
    '    runs-on: ubuntu-latest',
    '    steps:',
    '      - name: s',
    '        run: |',
    '          set -euo pipefail',
    '          x="$(python3 -c \'import json,sys;print(1)\')"',
    '          echo "$x"',
  ].join('\n');
  const res = runCheckOn({ 'fake.yml': yaml });
  ok('終了コードが0', res.status === 0, `status=${res.status}\n${res.stdout}${res.stderr}`);
  ok('台本1個を調べたと報告', /調べた台本 1 個/.test(res.stdout), res.stdout);
}

console.log('=== ケース4: run: ブロックが1つも無い入力 → エラー（飾り検査の防止） ===');
{
  const yaml = [
    'name: fake',
    'on: push',
    'jobs:',
    '  j:',
    '    runs-on: ubuntu-latest',
    '    steps:',
    '      - name: s',
    '        uses: actions/checkout@v5',
  ].join('\n');
  const res = runCheckOn({ 'fake.yml': yaml });
  ok('終了コードが1', res.status === 1, `status=${res.status}\n${res.stdout}${res.stderr}`);
  ok('エラーを出力', /::error/.test(res.stderr) || /::error/.test(res.stdout), res.stderr + res.stdout);
}

console.log('=== ケース5: 字下げの深さが違う run: ブロックを正しく取り出せる ===');
{
  // job a は浅い字下げ（基準どおり＝通る）、job b は深い字下げ（while の中＝エラー）。
  // 2つのブロックが両方とも正しく抽出され、それぞれ別に判定されることを確かめる。
  const yaml = [
    'name: fake',
    'on: push',
    'jobs:',
    '  a:',
    '    runs-on: ubuntu-latest',
    '    steps:',
    '      - name: s1',
    '        run: |',
    "          python3 -c '",
    '          print(1)',
    "          '",
    '  b:',
    '    runs-on: ubuntu-latest',
    '    steps:',
    '      - name: s2',
    '        run: |',
    '          while true; do',
    "            python3 -c '",
    '            print(2)',
    "            '",
    '            break',
    '          done',
  ].join('\n');
  const res = runCheckOn({ 'fake.yml': yaml });
  ok('終了コードが1（b側のエラーで落ちる）', res.status === 1, `status=${res.status}\n${res.stdout}${res.stderr}`);
  ok('台本2個を調べたと報告', /調べた台本 2 個/.test(res.stdout), res.stdout);
  ok('エラー1件と報告', /エラー 1 件/.test(res.stdout), res.stdout);
}

console.log('=== 単体: findLeadingIndentProblem ===');
{
  ok('空行だけは null', findLeadingIndentProblem('\n\n') === null);
  ok('先頭が空白無しは bad=false', findLeadingIndentProblem('import json\nprint(1)').bad === false);
  ok('先頭が空白ありは bad=true', findLeadingIndentProblem('\n  import json\nprint(1)').bad === true);
}

console.log('');
console.log(`=== 結果: 成功 ${passed} 件・失敗 ${failures} 件 ===`);
if (failures > 0) {
  process.exitCode = 1;
}
