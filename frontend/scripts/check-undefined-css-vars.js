#!/usr/bin/env node
/**
 * check-undefined-css-vars.js（docs/handoff/undefined-css-vars/design.md「検査の仕様」）
 *
 * 「定義の無い CSS 変数の使用」を増やさない見張り。
 *
 * 見る場所: src・viewer・index.html・.storybook・public の
 *   .css .ts .tsx .js .jsx .html .mdx .svg（node_modules と dist は見ない）。
 * 使用: `var(--名前` の後ろが `,` か `)` のもの。`${` を含む動く名前は数えない。
 * 定義: CSS の `--名前:` と `@property --名前`。TS などの `"--名前":`・`["--名前" as string]:`・
 *   `setProperty("--名前"`・行頭の `--名前:`。
 * コメント（ブロックコメントと、CSS 以外の行頭の `//`）は使用にも定義にも数えない。
 * 基準: scripts/undefined-css-vars-baseline.json（frontend からの道すじ → 名前 → 数）。
 *   基準に無いものは基準 0。増えても減っても赤。
 * 自己点検: 動くたびに、まず一時フォルダの作り物で確かめる。
 * 限界: 定義がどこかに 1 つあれば「定義あり」とみなす。限られた場所だけの定義を外で使った場合は見つけない。
 *
 * 使い方: node scripts/check-undefined-css-vars.js
 * CI: npm run check:undefined-css-vars（check:all に入っている）
 */

import { existsSync, mkdirSync, mkdtempSync, readFileSync, readdirSync, rmSync, statSync, writeFileSync } from 'fs';
import { tmpdir } from 'os';
import { dirname, extname, join, relative, sep } from 'path';
import { fileURLToPath } from 'url';

const __dirname = dirname(fileURLToPath(import.meta.url));
const ROOT_DIR = join(__dirname, '..');
const BASELINE_FILE = join(__dirname, 'undefined-css-vars-baseline.json');
const TARGETS = ['src', 'viewer', 'index.html', '.storybook', 'public'];
const EXTENSIONS = new Set(['.css', '.ts', '.tsx', '.js', '.jsx', '.html', '.mdx', '.svg']);
const SKIP_DIRS = new Set(['node_modules', 'dist']);

/** 部品が動かして値を入れる変数（定義の形がコードに現れないもの）。 */
const RUNTIME_VARS = [
  {
    name: '--comp-table-fit-zoom',
    reason: '表を幅に合わせる倍率を、定数に入れた名前で setProperty する',
    setIn: 'src/hooks/useFitTableZoom.ts',
  },
];
const RUNTIME_NAMES = new Set(RUNTIME_VARS.map((v) => v.name));

const USE = /var\(\s*(--[A-Za-z0-9_-]+)\s*(?=[,)])/g;
const CSS_DEFINITIONS = [
  /(?<=^|[\s{;"'])(--[A-Za-z0-9_-]+)\s*:/gm,
  /@property\s+(--[A-Za-z0-9_-]+)/g,
];
const SCRIPT_DEFINITIONS = [
  /["'](--[A-Za-z0-9_-]+)["']:/g,
  /\[\s*["'](--[A-Za-z0-9_-]+)["'](?:\s+as\s+string)?\s*\]\s*:/g,
  /setProperty\(\s*["'`](--[A-Za-z0-9_-]+)["'`]/g,
  /^\s*(--[A-Za-z0-9_-]+)\s*:/gm,
];
const CSS_COMMENT = /\/\*[\s\S]*?\*\//g;
// CSS 以外は、文字列の中の "image/*" などをコメントの始まりと取り違えないよう、直前の文字を限る。
const SCRIPT_COMMENT = /^[ \t]*\/\/.*$|(?<=^|[\s{}();,=])\/\*[\s\S]*?\*\//gm;

function collectFiles(path) {
  if (!statSync(path).isDirectory()) return EXTENSIONS.has(extname(path)) ? [path] : [];
  return readdirSync(path)
    .filter((entry) => !SKIP_DIRS.has(entry))
    .flatMap((entry) => collectFiles(join(path, entry)));
}

function definitionPatterns(ext) {
  if (ext === '.css') return CSS_DEFINITIONS;
  if (ext === '.html' || ext === '.svg') return [...CSS_DEFINITIONS, ...SCRIPT_DEFINITIONS];
  return SCRIPT_DEFINITIONS;
}

function countUndefined(rootDir) {
  const defined = new Set();
  const uses = [];
  const files = TARGETS.map((t) => join(rootDir, t)).filter(existsSync).flatMap(collectFiles);
  for (const file of files) {
    const ext = extname(file);
    const text = readFileSync(file, 'utf8').replace(ext === '.css' ? CSS_COMMENT : SCRIPT_COMMENT, ' ');
    for (const pattern of definitionPatterns(ext)) {
      for (const m of text.matchAll(pattern)) defined.add(m[1]);
    }
    const path = relative(rootDir, file).split(sep).join('/');
    for (const m of text.matchAll(USE)) uses.push([path, m[1]]);
  }

  const counts = {};
  for (const [path, name] of uses) {
    if (defined.has(name) || RUNTIME_NAMES.has(name)) continue;
    counts[path] ??= {};
    counts[path][name] = (counts[path][name] ?? 0) + 1;
  }
  return counts;
}

function compare(counts, baseline) {
  const problems = [];
  const paths = [...new Set([...Object.keys(counts), ...Object.keys(baseline)])].sort();
  for (const path of paths) {
    const names = [...new Set([...Object.keys(counts[path] ?? {}), ...Object.keys(baseline[path] ?? {})])].sort();
    for (const name of names) {
      const now = counts[path]?.[name] ?? 0;
      const base = baseline[path]?.[name] ?? 0;
      if (now > base) {
        problems.push(`増えた: ${path} ${name} 基準 ${base} → 今 ${now}（正本（src/index.css・src/tokens.css）にある名前を使う）`);
      } else if (now < base) {
        problems.push(`減った: ${path} ${name} 基準 ${base} → 今 ${now}（固定一覧のこの行を下げる。0 なら行を消す）`);
      }
    }
  }
  return problems;
}

function selfTest() {
  const root = mkdtempSync(join(tmpdir(), 'undefined-css-vars-'));
  try {
    mkdirSync(join(root, 'src'));
    const write = (name, text) => writeFileSync(join(root, 'src', name), text);
    const baseline = { 'src/A.css': { '--missing': 2 } };
    const base = ':root { --ok: red; }\n.a--mod:hover { color: var(--ok); }\n.b { color: var(--missing); border-color: var(--missing, red); }\n';
    const redCount = (css) => {
      write('A.css', css);
      return compare(countUndefined(root), baseline).length;
    };
    write('B.tsx', [
      'const s = { "--from-ts": 1 };',
      'el.style.setProperty("--from-set", "1px");',
      'const g = "image/*"; const u = "var(--from-ts) var(--from-set) var(--comp-table-fit-zoom)";',
      '// var(--line-comment)',
      'const d = `var(--dyn-${x})`; /* var(--block-comment) */',
      '',
    ].join('\n'));
    const same = redCount(base) === 0;
    const added = redCount(`${base}.c { color: var(--missing); }\n`) === 1;
    const removed = redCount(base.replace('var(--missing, red)', 'red')) === 1;
    const commentOnly = redCount(`${base}/* --mod: 1; var(--missing) */\n`) === 0;
    const fallback = redCount(`${base}.c { color: var(--other, red); }\n`) === 1;
    const modifier = redCount(`${base}.c { color: var(--mod); }\n`) === 1;
    const runtime = redCount(`${base}.c { zoom: var(--comp-table-fit-zoom, 1); }\n`) === 0;
    return same && added && removed && commentOnly && fallback && modifier && runtime;
  } finally {
    rmSync(root, { recursive: true, force: true });
  }
}

if (!selfTest()) {
  console.log('❌ undefined-css-vars: 自己点検に失敗（数え方が壊れている）');
  process.exit(1);
}

const baseline = JSON.parse(readFileSync(BASELINE_FILE, 'utf8'));
const counts = countUndefined(ROOT_DIR);
const problems = compare(counts, baseline);
const total = Object.values(counts)
  .flatMap((names) => Object.values(names))
  .reduce((sum, n) => sum + n, 0);

if (problems.length === 0) {
  console.log(`✅ undefined-css-vars: 基準どおり（${Object.keys(counts).length} ファイル・合計 ${total}）`);
  process.exit(0);
}

for (const p of problems) console.log(`❌ ${p}`);
console.log(`\n❌ undefined-css-vars: ${problems.length} 件（今の合計 ${total}）`);
process.exit(1);
