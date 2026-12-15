// TASK-38.2(2026-12-16):content-layer 渲染缓存的指纹必须含「可达集」的三样输入。
// 背景:正文链接是活链还是灰显由 isReachable 决定、烙进缓存的 rendered.html;
// 只改别的页面的 published / 切预览构建 / 加 pages 文件时,Astro 自己不会失效,
// build 全绿但 dist 静默复用旧 HTML。这四条用例在临时目录搭最小 site 根,
// 只跑指纹计算(不删缓存、不写指纹文件——钩子被 import 时没有副作用)。
// 只用 node:test,不加 npm 包。运行:node --test site/tests/render-cache.test.mjs
import test from "node:test";
import assert from "node:assert/strict";
import { mkdirSync, mkdtempSync, rmSync, writeFileSync } from "node:fs";
import { tmpdir } from "node:os";
import { join } from "node:path";
import { fingerprintText } from "../scripts/invalidate-render-cache.mjs";

const PAGE = (published) => `---
title: 测试页
published: ${published}
---

正文一句话。
`;

/** 最小 site 根:两个内容页 + 一个静态页 + 钩子按目录展开的两个(空)目录。
 *  钩子里逐文件 hash 的其余依赖缺失记 "missing",对指纹对比没有影响。 */
function makeSite() {
  const root = mkdtempSync(join(tmpdir(), "render-cache-"));
  const write = (rel, text) => {
    const abs = join(root, rel);
    mkdirSync(join(abs, ".."), { recursive: true });
    writeFileSync(abs, text);
  };
  for (const dir of ["src/plugins", "src/lib"]) mkdirSync(join(root, dir), { recursive: true });
  write("src/content/day-master/en/a.md", PAGE(true));
  write("src/content/day-master/en/b.md", PAGE(false));
  write("src/pages/en/index.astro", "---\n---\n<html></html>\n");
  return { root, write };
}

test("改一个页面的 published,指纹变", () => {
  const { root, write } = makeSite();
  try {
    const before = fingerprintText(root, {});
    write("src/content/day-master/en/b.md", PAGE(true));
    assert.notEqual(fingerprintText(root, {}), before);
  } finally {
    rmSync(root, { recursive: true, force: true });
  }
});

test("切换 SITE_PREVIEW_DRAFTS,指纹变(页面文件一个字没动)", () => {
  const { root } = makeSite();
  try {
    const off = fingerprintText(root, {});
    const on = fingerprintText(root, { SITE_PREVIEW_DRAFTS: "1" });
    assert.notEqual(on, off);
    // 值不是 "1" 时与未设置同义(与 reachability.mjs 的 === '1' 同口径)
    assert.equal(fingerprintText(root, { SITE_PREVIEW_DRAFTS: "true" }), off);
  } finally {
    rmSync(root, { recursive: true, force: true });
  }
});

test("在 src/pages/ 加一个 .astro,指纹变", () => {
  const { root, write } = makeSite();
  try {
    const before = fingerprintText(root, {});
    write("src/pages/en/compatibility/index.astro", "---\n---\n<html></html>\n");
    assert.notEqual(fingerprintText(root, {}), before);
  } finally {
    rmSync(root, { recursive: true, force: true });
  }
});

test("只改某页正文(不动 published),指纹不变", () => {
  const { root, write } = makeSite();
  try {
    const before = fingerprintText(root, {});
    write(
      "src/content/day-master/en/a.md",
      PAGE(true).replace("正文一句话。", "正文换了另一个说法,还长了不少。"),
    );
    assert.equal(fingerprintText(root, {}), before);
  } finally {
    rmSync(root, { recursive: true, force: true });
  }
});
