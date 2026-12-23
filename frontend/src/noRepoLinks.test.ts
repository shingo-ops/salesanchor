/**
 * 出荷するコードに開発リポジトリへのリンクを書かない（PO 2026-12-22）。
 * frontend/src の全ファイルに、開発リポジトリの URL が 0 件であることを確かめる。
 * 試験自身が引っかからないよう、探す文字は組み立てる。
 */
import { describe, expect, it } from "vitest";
import { readdirSync, readFileSync, statSync } from "node:fs";
import { join } from "node:path";

const SRC_ROOT = join(__dirname);
const NEEDLE = ["github.com", "shingo-ops"].join("/");

function walk(dir: string, out: string[] = []): string[] {
  for (const name of readdirSync(dir)) {
    const full = join(dir, name);
    if (statSync(full).isDirectory()) {
      if (name === "node_modules") continue;
      walk(full, out);
    } else if (/\.(ts|tsx|js|jsx|json|css|html)$/.test(name)) {
      out.push(full);
    }
  }
  return out;
}

describe("no development repository links in shipped frontend code", () => {
  it("no file under frontend/src contains the repository URL", () => {
    const hits = walk(SRC_ROOT)
      .filter((file) => readFileSync(file, "utf8").includes(NEEDLE))
      .map((file) => file.replace(SRC_ROOT, "frontend/src"));
    expect(hits).toEqual([]);
  });
});
