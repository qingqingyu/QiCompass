// content-layer 渲染缓存失效(S02 #4 配套)。npm run build 的 prebuild 钩子。
//
// 为什么需要:Astro 5 content layer 把条目渲染结果缓存在 node_modules/.astro/
// (data-store.json),失效判据只有**内容文件 digest**(generateDigest(contents))。
// 渲染输出还依赖另一组输入,它们变更**不会**触发重渲染,build 全绿但 dist 静默
// 复用旧 HTML(2026-11-25 实测:改插件一行,重建后 dist 不含改动)。
//
// 指纹的输入(渲染输出的全部输入,除内容文件正文本身):
//   A. 逐文件 SHA-256——config 装配管线,plugins 决定链接,src/lib 是插件的依赖库
//      (headings.mjs 等被插件 import,改它=改插件行为,但不在指纹里就会静默复用
//      旧渲染——2026-11-27 实测),三个 data 文件喂插件(terms/term-defs 喂
//      remark-term-links;launch.json 喂 rehype-gray-links 的灰链判定——markdown
//      侧降级烙进缓存的 rendered.html,翻分区不失效 = 同页模板侧链接已恢复、
//      正文链接滞灰,2026-11-29 review 实测),launch.mjs 是 matchSection 实现
//      (同样被插件 import,与 lib 同理),content.config.ts 是 schema——条目的
//      parseData 结果按文件 digest 缓存,schema 变更(加默认字段/改校验)不会
//      重解析未改动的文件,同样静默复用旧数据(与 2026-11-25 同类缺陷,S07
//      批次一排查 id 撞车时发现)。按目录展开,新增文件无需登记。
//   B. 可达集的三样输入(TASK-38.2,2026-12-16):正文链接是活链还是灰显由
//      rehype-gray-links 按 isReachable 决定,烙进缓存的 rendered.html;而可达
//      = (静态路由(pages/ 下的 .astro)∪ 已发布内容页) ∧ 分区已上线(与 reachability.mjs
//      的 isReachable 同式)。A 组只含
//      launch.json(分区开关),不含「哪些页已发布」「pages/ 下有哪些页」
//      「是不是预览构建」——只改别的页面的 published 时,引用它的页面会复用旧
//      渲染(2026-12-15 实测:先开分区后发页,build 全绿但日主页指向配对页的
//      <a> 是 0 条;反过来页面改回草稿,别页缓存里的活链还在,构建报内链 404)。
//      所以指纹里放:每个内容 md 的(相对路径, 是否已发布)、src/pages/ 下的
//      .astro 文件列表、SITE_PREVIEW_DRAFTS === "1"。判定与枚举直接 import
//      reachability.mjs(单一数据层),本文件不另写一份 published 正则。
//      **只放可达性输入,不放内容全文 hash**:正文变了 Astro 自己按 digest
//      失效;放全文的话改一个字就清全部缓存。
//
// 做法:对上述输入算指纹,与 node_modules/.astro/.render-deps.json 对比;
// 不一致(或指纹缺失)→ 删整个 node_modules/.astro(Astro 下次 build 自建),
// 写新指纹。删除原因显式打印,不静默。
//
// 可测试:指纹计算是接受 (siteRoot, env) 的纯函数导出(测试在临时目录搭最小
// site 根,见 site/tests/render-cache.test.mjs);只有作为脚本直接运行
// (`npm run build` 的 prebuild)时才删缓存、写指纹文件。
//
// 无第三方依赖(node:crypto/fs);失效为幂等操作,重复 build 不再删。
import { createHash } from "node:crypto";
import { existsSync, mkdirSync, readdirSync, readFileSync, realpathSync, rmSync, writeFileSync } from "node:fs";
import { join } from "node:path";
import { fileURLToPath, pathToFileURL } from "node:url";
import { listAstroFiles, listContentPublished } from "../src/data/reachability.mjs";

const SITE_ROOT = fileURLToPath(new URL("..", import.meta.url));
const STORE_DIR = fileURLToPath(new URL("../node_modules/.astro/", import.meta.url));
const DEPS_FILE = STORE_DIR + ".render-deps.json";

// A 组:逐文件取 hash 的渲染依赖(见文件头)。
const HASHED_DEPS = [
  "astro.config.mjs",
  "src/content.config.ts",
  "src/data/terms.json",
  "src/data/term-defs.json",
  "src/data/launch.json",
  "src/data/launch.mjs",
  "src/data/reachability.mjs",
];

// A 组按目录展开的部分。
const HASHED_DIRS = [
  ["src/plugins", [".mjs", ".js"]],
  ["src/lib", [".mjs", ".js"]],
];

function listFilesIn(siteRoot, relDir, exts) {
  // withFileTypes 过滤:目录名碰巧以目标扩展名结尾时 readFileSync 会 EISDIR 炸掉 build
  return readdirSync(join(siteRoot, relDir), { withFileTypes: true })
    .filter((e) => e.isFile() && exts.some((x) => e.name.endsWith(x)))
    .map((e) => `${relDir}/${e.name}`)
    .sort();
}

/** 渲染依赖指纹。siteRoot = site/ 目录;env = 环境变量(测试注入,默认 process.env)。
 *  返回键→值的普通对象(可 JSON 序列化后逐字对比);文件缺失记 "missing"。 */
export function computeRenderFingerprint(siteRoot, env = process.env) {
  const fp = {};
  const hashed = [
    ...HASHED_DEPS,
    ...HASHED_DIRS.flatMap(([relDir, exts]) => listFilesIn(siteRoot, relDir, exts)),
  ];
  for (const rel of hashed) {
    const abs = join(siteRoot, rel);
    if (!existsSync(abs)) {
      fp[rel] = "missing";
      continue;
    }
    fp[rel] = createHash("sha256").update(readFileSync(abs)).digest("hex");
  }
  // B 组:可达集输入(见文件头)。
  fp["reachability:content-published"] = listContentPublished(siteRoot, env.SITE_PREVIEW_DRAFTS === "1");
  fp["reachability:pages-astro"] = listAstroFiles(siteRoot);
  fp["reachability:SITE_PREVIEW_DRAFTS"] = env.SITE_PREVIEW_DRAFTS === "1";
  return fp;
}

/** 指纹文件里存的文本(键顺序稳定,同一输入逐字相同)。 */
export function fingerprintText(siteRoot, env = process.env) {
  return JSON.stringify(computeRenderFingerprint(siteRoot, env), null, 2);
}

/** 作为脚本直接运行(`node scripts/invalidate-render-cache.mjs`,即 prebuild)时
 *  才执行副作用;被 import(测试)时不删缓存、不写文件。 */
function isDirectRun() {
  const entry = process.argv[1];
  if (!entry || !existsSync(entry)) return false;
  return pathToFileURL(realpathSync(entry)).href === import.meta.url;
}

function main() {
  const current = fingerprintText(SITE_ROOT, process.env);
  const stored = existsSync(DEPS_FILE) ? readFileSync(DEPS_FILE, "utf-8") : null;

  if (stored === current) {
    console.log("[prebuild] 渲染依赖未变,content-layer 缓存保留");
    return;
  }
  const reason = stored === null ? "无指纹记录(首次或缓存已清)" : "渲染依赖有变更";
  rmSync(STORE_DIR, { recursive: true, force: true });
  mkdirSync(STORE_DIR, { recursive: true });
  writeFileSync(DEPS_FILE, current, "utf-8");
  console.log(`[prebuild] ${reason},已失效 content-layer 渲染缓存(node_modules/.astro)`);
}

if (isDirectRun()) {
  main();
}
