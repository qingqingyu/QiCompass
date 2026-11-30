import { defineConfig } from 'astro/config';
import { readFileSync } from 'node:fs';
import remarkTermLinks from './src/plugins/remark-term-links.mjs';
import rehypeArticleHeadings from './src/plugins/rehype-article-headings.mjs';
import { rehypeGrayLinks } from './src/plugins/rehype-gray-links.mjs';
import { SITE } from './src/data/site';

// 术语自动内链数据(S02):terms.json 由 tools/export_site_terms.py 生成(进 git);
// defs = term-defs.json(术语键 → { en, zhHant? } 双语释义,结构由插件校验:
// S03/S07 逐术语补 en;zhHant 缺省 = 繁中页不弹卡,禁止英文/简体兜底)
const terms = JSON.parse(readFileSync(new URL('./src/data/terms.json', import.meta.url), 'utf-8'));
let termDefs = {};
try {
  termDefs = JSON.parse(readFileSync(new URL('./src/data/term-defs.json', import.meta.url), 'utf-8'));
} catch (e) {
  if (e.code !== 'ENOENT') throw e; // 文件尚不存在 = 无释义卡(合法);JSON 损坏/权限错误显式失败
  termDefs = {};
}

// knowfate.app — 静态输出;URL 无尾斜杠(规格 README §3)。
// 根路径 / → /en 302 由 public/_redirects(Cloudflare Pages)处理,不用 JS 跳转。
// 注:不用 Astro 内建 i18n 路由配置——static 模式下它只提供与 _redirects 重复的
// 根重定向并强制要求根 index 页;语言路由由 src/data/site.ts 的 stripLang/langPath 手动承担。
// format 必须用 'file'(规格明文二选一):'directory' 在 Cloudflare Pages 上会把 /en
// 308 到 /en/(目录资产规范化),与 _redirects 的 /en/ /en 308 互为死循环
// (wrangler pages dev 实测);'file' 产出 en.html / en/kitchen-sink.html,
// 无斜杠 URL 直接 200,无斜杠变体由 _redirects 归一,Astro 文档推荐 pairing 也是
// file ↔ trailingSlash:'never'。
export default defineConfig({
  // 域名单一事实源 = src/data/site.ts 的 SITE.domain(canonical/og 也从那取),config 这里只消费
  site: SITE.domain,
  output: 'static',
  trailingSlash: 'never',
  build: { format: 'file' },
  markdown: {
    remarkPlugins: [[remarkTermLinks, { terms, defs: termDefs }]],
    // `## 壹|标题` → 锚点 id + 大写数字圆(S03;Astro 内建 heading id 尊重已有 id)
    // gray-links(S07):站内链接目标未发布/未上线 → 构建期降级灰 span,markdown 源不动
    rehypePlugins: [rehypeArticleHeadings, rehypeGrayLinks],
  },
});
