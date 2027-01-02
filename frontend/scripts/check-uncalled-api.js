#!/usr/bin/env node
/**
 * check-uncalled-api.js（docs/handoff/remove-supplier-aliases/design.md）
 *
 * 「呼ぶ画面が無い API」を増やさない見張り。
 *
 * 見るもの:
 *   - 入口: index.html と viewer/index.html の script の src。
 *   - 入口から import をたどって届く .ts・.tsx・.js・.jsx（試験・見本・型の宣言は入れない。
 *     import type と型だけの export はたどらない）。typescript の構文の解析で読む。
 *   - そのファイルの文字列とテンプレート文字列のうち、/ と英字で始まるもの（説明文は読まない）。
 *     ${…} はどんな値でもよい 1 区切り。? から後ろと末尾の / は外す。
 *     画面の側も、頭の /api/v1 は外して比べる。
 *   - api-contract/openapi.json の道（頭の /api/v1 を外し、{…} はどんな値でもよい 1 区切り）。
 *     区切りの数が同じで、API の決まった語が全部合えば「呼ばれている」。
 * ファイルは、名前が大文字小文字まで同じ時だけ読む（Mac でも Linux と同じ結果にする）。
 * 基準: scripts/uncalled-api-baseline.json（呼ぶ所が見つからない道 → 理由）。
 * 赤になる時:
 *   1. 基準に無い道を呼ぶ所が無い
 *   2. 基準にある道が、呼ばれるようになった・API から消えた
 *   3. 基準の理由が空
 *   4. 入口が無い・届くファイルが無い・openapi.json の道が 0 件
 * 自己点検: 動くたびに、まず一時フォルダの作り物で上の赤（1〜3）と緑を確かめる。
 *
 * 使い方: node scripts/check-uncalled-api.js [--write] [--root <frontend の場所>]
 *   --write: 基準の表を作り直す（今ある理由は残し、新しい道の理由は空にする＝空は赤）。
 * CI: npm run check:uncalled-api（check:all に入っている）
 */

import { existsSync, mkdirSync, mkdtempSync, readdirSync, readFileSync, rmSync, statSync, writeFileSync } from 'fs';
import { tmpdir } from 'os';
import { basename, dirname, join, resolve } from 'path';
import { fileURLToPath } from 'url';
import ts from 'typescript';

const DEFAULT_ROOT = join(dirname(fileURLToPath(import.meta.url)), '..');
const ENTRY_HTMLS = ['index.html', 'viewer/index.html'];
const BASELINE_PATH = 'scripts/uncalled-api-baseline.json';
const OPENAPI_PATH = 'api-contract/openapi.json';
const EXCLUDED = /\.test\.|\.stories\.|\.d\.ts$/;
const CODE_FILE = /\.(tsx?|jsx?)$/;
const WILD = '\u0000';
const NEXT_ACTION =
  'API が要らなければ消す。その API が読む登録欄に、ほかの使い道があるかも確かめる。画面のほかから呼ぶなら、表に理由を1行書く';

const isFile = (path) => existsSync(path) && statSync(path).isFile()
  && readdirSync(dirname(path)).includes(basename(path));

function entryFiles(root, problems) {
  const entries = [];
  for (const html of ENTRY_HTMLS) {
    const htmlPath = join(root, html);
    if (!isFile(htmlPath)) {
      problems.push(`入口が無い: ${html}`);
      continue;
    }
    const sources = [...readFileSync(htmlPath, 'utf8').matchAll(/<script\b[^>]*\bsrc=["']([^"']+)["']/g)]
      .map((m) => m[1])
      .filter((src) => !/^(https?:)?\/\//.test(src));
    if (sources.length === 0) problems.push(`入口が無い: ${html} に script の src が無い`);
    for (const src of sources) {
      const file = src.startsWith('/') ? join(root, src) : join(dirname(htmlPath), src);
      if (isFile(file)) entries.push(file);
      else problems.push(`入口が無い: ${html} の ${src}`);
    }
  }
  return entries;
}

function resolveImport(root, from, specifier) {
  const clean = specifier.split('?')[0];
  let base;
  if (clean.startsWith('@/')) base = join(root, 'src', clean.slice(2));
  else if (clean.startsWith('.')) base = resolve(dirname(from), clean);
  else return null;
  const candidates = [base, `${base}.tsx`, `${base}.ts`, join(base, 'index.tsx'), join(base, 'index.ts')];
  if (base.endsWith('.js')) candidates.push(`${base.slice(0, -3)}.ts`, `${base.slice(0, -3)}.tsx`);
  const found = candidates.find((c) => isFile(c));
  return found && CODE_FILE.test(found) && !EXCLUDED.test(found) ? found : null;
}

function isTypeOnlyImport(node) {
  const clause = node.importClause;
  if (!clause) return false;
  if (clause.isTypeOnly) return true;
  const named = clause.namedBindings;
  return !clause.name && !!named && ts.isNamedImports(named)
    && named.elements.length > 0 && named.elements.every((e) => e.isTypeOnly);
}

function isTypeOnlyExport(node) {
  if (node.isTypeOnly) return true;
  const clause = node.exportClause;
  return !!clause && ts.isNamedExports(clause)
    && clause.elements.length > 0 && clause.elements.every((e) => e.isTypeOnly);
}

/** 1 ファイルから、たどる import の指定と、道らしい文字列を取り出す。 */
function readSource(file) {
  const source = ts.createSourceFile(file, readFileSync(file, 'utf8'), ts.ScriptTarget.Latest, false);
  const imports = [];
  const strings = [];
  const visit = (node) => {
    if (ts.isImportDeclaration(node)) {
      if (!isTypeOnlyImport(node)) imports.push(node.moduleSpecifier.text);
      return;
    }
    if (ts.isExportDeclaration(node)) {
      if (node.moduleSpecifier && !isTypeOnlyExport(node)) imports.push(node.moduleSpecifier.text);
      return;
    }
    if (ts.isCallExpression(node) && node.expression.kind === ts.SyntaxKind.ImportKeyword) {
      const [arg] = node.arguments;
      if (arg && ts.isStringLiteralLike(arg)) imports.push(arg.text);
    }
    if (ts.isStringLiteralLike(node)) strings.push(node.text);
    else if (ts.isTemplateExpression(node)) {
      strings.push(node.head.text + node.templateSpans.map((span) => WILD + span.literal.text).join(''));
    }
    ts.forEachChild(node, visit);
  };
  ts.forEachChild(source, visit);
  return { imports, strings };
}

/** 画面の側と API の側の両方で使う。/api/v1 の後ろが / でない時は外さない。 */
function stripApiPrefix(path) {
  return path.replace(/^\/api\/v1(?=\/)/, '');
}

function screenPaths(root, entries) {
  const seen = new Set();
  const paths = new Map();
  const queue = [...entries];
  while (queue.length > 0) {
    const file = queue.pop();
    if (seen.has(file)) continue;
    seen.add(file);
    const { imports, strings } = readSource(file);
    for (const specifier of imports) {
      const next = resolveImport(root, file, specifier);
      if (next && !seen.has(next)) queue.push(next);
    }
    for (const value of strings) {
      if (!/^\/[A-Za-z]/.test(value)) continue;
      const path = stripApiPrefix(value.split('?')[0].replace(/\/+$/, ''));
      const segments = path.split('/').slice(1);
      paths.set(path, segments);
      // 最後の区切りの後ろに ${…} が付く形（問い合わせの条件）は、外した形でも比べる。
      const last = segments[segments.length - 1];
      const head = last.split(WILD)[0];
      if (head && head !== last) paths.set(`${path}|trimmed`, [...segments.slice(0, -1), head]);
    }
  }
  return { fileCount: seen.size, paths: [...paths.values()] };
}

function apiSegments(path) {
  return stripApiPrefix(path).replace(/\/+$/, '').split('/').slice(1);
}

function isCalled(api, paths) {
  return paths.some((screen) => screen.length === api.length
    && api.every((word, i) => word.includes('{') || word === screen[i]));
}

/** 今の「呼ぶ所が見つからない道」（並べ替え済み）と、点検できない理由を返す。 */
function scan(root) {
  const problems = [];
  const entries = entryFiles(root, problems);
  const { fileCount, paths } = screenPaths(root, entries);
  if (fileCount === 0) problems.push('入口から届くファイルが 1 つも無い');
  const openapiFile = join(root, OPENAPI_PATH);
  const apiPaths = isFile(openapiFile)
    ? Object.keys(JSON.parse(readFileSync(openapiFile, 'utf8')).paths ?? {})
    : [];
  if (apiPaths.length === 0) problems.push(`${OPENAPI_PATH} の道が 0 件`);
  const uncalled = apiPaths.filter((p) => !isCalled(apiSegments(p), paths)).sort();
  return { problems, uncalled, apiCount: apiPaths.length, fileCount };
}

function readBaseline(root) {
  const file = join(root, BASELINE_PATH);
  return isFile(file) ? JSON.parse(readFileSync(file, 'utf8')) : {};
}

function evaluate(root) {
  const result = scan(root);
  if (result.problems.length > 0) return result;
  const baseline = readBaseline(root);
  const uncalled = new Set(result.uncalled);
  for (const path of result.uncalled) {
    if (!Object.hasOwn(baseline, path)) {
      result.problems.push(`呼ぶ所が見つからない: ${path} → ${NEXT_ACTION}`);
    }
  }
  for (const [path, reason] of Object.entries(baseline)) {
    if (!uncalled.has(path)) {
      result.problems.push(`表に残っている: ${path} は呼ばれるようになったか API から消えた → ${BASELINE_PATH} のこの行を消す`);
    } else if (typeof reason !== 'string' || reason.trim() === '') {
      result.problems.push(`理由が空: ${path} → ${NEXT_ACTION}`);
    }
  }
  return result;
}

function selfTest() {
  const root = mkdtempSync(join(tmpdir(), 'uncalled-api-'));
  const put = (path, content) => {
    mkdirSync(dirname(join(root, path)), { recursive: true });
    writeFileSync(join(root, path), content);
  };
  const api = '/api/v1/things/{thing_id}';
  const baseline = (value) => put(BASELINE_PATH, JSON.stringify(value));
  const page = 'export const load = (api, id) => api.get(`/things/${id}`);\n';
  const wired = "import { load } from '@/Page';\nload();\n";
  const green = () => evaluate(root).problems.length === 0;
  try {
    put('index.html', '<script type="module" src="/src/main.ts"></script>\n');
    put('viewer/index.html', '<script type="module" src="/src/viewer.ts"></script>\n');
    put(OPENAPI_PATH, JSON.stringify({ paths: { [api]: {} } }));
    put('src/viewer.ts', 'export {};\n');
    put('src/Page.ts', page);
    put('src/main.ts', wired);
    baseline({});
    const results = [green()];
    put('src/main.ts', 'export {};\n');
    results.push(!green());
    baseline({ [api]: '作り物の理由' });
    results.push(green());
    baseline({ [api]: '' });
    results.push(!green());
    put('src/main.ts', wired);
    baseline({ [api]: '作り物の理由' });
    results.push(!green());
    put('src/Page.ts', '// /things/1\n/** `/things/${id}` */\nexport const load = () => null;\n');
    baseline({});
    results.push(!green());
    put('src/Page.ts', 'export const load = (api, id) => api.get(`/api/v1/things/${id}`);\n');
    results.push(green());
    // 大文字小文字だけ違う名前があっても、書いたつづりのファイルを読む。
    put('src/Thing.tsx', 'export const Thing = () => null;\n');
    put('src/thing.ts', page);
    put('src/main.ts', "import { load } from './thing';\nload();\n");
    results.push(green());
    rmSync(join(root, 'src/Thing.tsx'));
    rmSync(join(root, 'src/thing.ts'));
    return results.every(Boolean);
  } finally {
    rmSync(root, { recursive: true, force: true });
  }
}

function parseArgs(argv) {
  const options = { root: DEFAULT_ROOT, write: false };
  for (let i = 0; i < argv.length; i += 1) {
    if (argv[i] === '--write') options.write = true;
    else if (argv[i] === '--root' && argv[i + 1]) options.root = resolve(argv[++i]);
    else {
      console.log(`❌ uncalled-api: 分からない引数 ${argv[i]}（使える引数は --write と --root <場所>）`);
      process.exit(1);
    }
  }
  return options;
}

if (!selfTest()) {
  console.log('❌ uncalled-api: 自己点検に失敗（見つけ方が壊れている）');
  process.exit(1);
}

const { root, write } = parseArgs(process.argv.slice(2));

if (write) {
  const { problems, uncalled } = scan(root);
  if (problems.length > 0) {
    for (const p of problems) console.log(`❌ ${p}`);
    process.exit(1);
  }
  const old = readBaseline(root);
  const next = Object.fromEntries(uncalled.map((p) => [p, old[p] ?? '']));
  writeFileSync(join(root, BASELINE_PATH), `${JSON.stringify(next, null, 2)}\n`);
  console.log(`✅ uncalled-api: ${BASELINE_PATH} を書いた（${uncalled.length} 本。理由が空の道は、書くまで赤）`);
  process.exit(0);
}

const { problems, uncalled, apiCount, fileCount } = evaluate(root);

if (problems.length === 0) {
  console.log(`✅ uncalled-api: 基準どおり（API の道 ${apiCount} 本・届くファイル ${fileCount}・呼ぶ所が見つからない ${uncalled.length} 本）`);
  process.exit(0);
}

for (const p of problems) console.log(`❌ ${p}`);
console.log(`\n❌ uncalled-api: ${problems.length} 件`);
process.exit(1);
