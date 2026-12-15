// TASK-38.2(2026-12-16):content-layer 渲染缓存的指纹必须含「可达集」的三样输入。
// 背景:正文链接是活链还是灰显由 isReachable 决定、烙进缓存的 rendered.html;
// 只改别的页面的 published / 切预览构建 / 加 pages 文件时,Astro 自己不会失效,
// build 全绿但 dist 静默复用旧 HTML。这四条用例在临时目录搭最小 site 根,
// 只跑指纹计算(不删缓存、不写指纹文件——钩子被 import 时没有副作用)。
// 只用 node:test,不加 npm 包。运行:node --test site/tests/render-cache.test.mjs
import test from "node:test";
import assert from "node:assert/strict";
import { mkdirSync, mkdtempSync, readFileSync, rmSync, writeFileSync } from "node:fs";
import { tmpdir } from "node:os";
import { join } from "node:path";
import { fileURLToPath } from "node:url";
import { fingerprintText } from "../scripts/invalidate-render-cache.mjs";
import { isPublishedContent, listContentPublished } from "../src/data/reachability.mjs";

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

// ---- 发布态判定的 frontmatter 切分(TASK-38 总 review)----

test("frontmatter 值里夹着行内 ---:发布态判定不被提前截断,翻 published 指纹变", () => {
  // Astro 的 frontmatterRE 以「换行后的 ---」为结束围栏,行内的 `---` 不算;
  // 旧的 text.split('---', 2) 会在 `甲---乙` 处截断,读不到后面的 published
  const page = (published) => `---
title: 甲---乙
slug: a
published: ${published}
---

正文一句话。
`;
  const { root, write } = makeSite();
  try {
    write("src/content/day-master/en/a.md", page(true));
    assert.equal(isPublishedContent(page(true), false), true, "行内 --- 之后的 published: true 须读到");
    assert.equal(isPublishedContent(page(false), false), false, "行内 --- 之后的 published: false 须读到");
    const before = fingerprintText(root, {});
    write("src/content/day-master/en/a.md", page(false));
    assert.notEqual(fingerprintText(root, {}), before, "翻 published 指纹必须变(少清缓存是会出事的方向)");
  } finally {
    rmSync(root, { recursive: true, force: true });
  }
});

test("发布态判定与 Astro 自己的 frontmatter 解析逐文件一致(真实内容 + 边界形态)", async () => {
  // parity 锚:isPublishedContent 读的那一段就是 Astro 解析出的那一段。
  // `@astrojs/markdown-remark` 是 astro 的直接依赖(随 npm ci 一起装),与同目录
  // remark-terms.test.mjs 用到的 unified / remark-parse 同一类;astro 升级改了
  // frontmatterRE 时这里会红 → 同步 reachability.mjs 的 FRONTMATTER_RE。
  const { parseFrontmatter } = await import("@astrojs/markdown-remark");
  const astroPublished = (text) => parseFrontmatter(text).frontmatter.published === true;
  const cases = [
    PAGE(true),
    PAGE(false),
    "---\ntitle: 甲---乙\npublished: true\n---\n\n正文。\n", // 行内 ---
    "title: 甲---乙\npublished: true\n", // 没有 frontmatter:Astro 读成 {} → 未发布
    "  \n---\npublished: true\n---\n正文。\n", // 前导空白行(Astro 允许)
    "---\ntitle: 水平线\npublished: false\n---\n\n正文\n\n---\n\n续\n", // 正文里的 --- 不影响
    "---\ndescription: |\n  多行\npublished: true\n---\n正文。\n",
  ];
  for (const text of cases) {
    assert.equal(isPublishedContent(text, false), astroPublished(text), `夹具:\n${text}`);
  }
  // 真实内容:每个文件的发布态两侧一致
  const siteRoot = fileURLToPath(new URL("..", import.meta.url));
  let checked = 0;
  for (const [rel, published] of listContentPublished(siteRoot, false)) {
    const text = readFileSync(join(siteRoot, "src/content", rel), "utf8");
    assert.equal(published, astroPublished(text), `${rel} 与 Astro 的 published 判定不一致`);
    checked += 1;
  }
  assert.ok(checked > 0, "src/content 下没有内容文件,parity 没有覆盖到任何页面");
});
