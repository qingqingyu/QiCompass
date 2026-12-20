# 合盘分享卡出稿记录(2026-12-19)

用户不满意 2026-12-14 情人节 D4 的墨圆海报版卡面(`PairShareCardView` 初版),当天出了两版对比板,最终拍板 **P1 · 四柱全上**。现行口径在 `DESIGN.md` Decisions Log 2026-12-19 那一行,这里只存过程与证据。

## 文件

| 文件 | 是什么 |
|---|---|
| `board-v2.html` / `board-v2.png` | **第二版对比板(选定)**:照合盘页顶部的样子做。P1 四柱全上 / P2 只露日主,各两行(最佳情形 / 最差情形);顶部有合盘页真机渲染与 HTML 复刻的对照 |
| `board.html` / `board.png` | 第一版对比板(**已否**):现卡 + 三个海报式方向(A 双墨圆 / B 一句话大字 / C 帖式卡框) |
| `page-real-full.png` | 合盘结果页真机渲染(人物牌 / 双盘对比 / 合拍定性 / 五行分布 / 流年同步),第二版的样式基准;`page-real-dual.png` 是只渲双盘表那一段 |
| `current-real-*.png` | 改版前卡面的真机渲染(`ImageRenderer` 2x 导出):第一版「现卡」列的对照基准 |
| `p1-real-*.png` | 落地后的卡面真实渲染,简体 / 繁体 / 英文各一张(相生 · 互补佳 · 显示称呼)。简体与繁体 360×640;**英文 360×743**(文案更长,画布按内容加高) |
| `render.py` | 截图脚本:`python3 docs/design-ref/hepan-card/render.py board-v2.html`,产出同名 `.png`(2x 全页)。用环境自带的 Python Playwright + 本机 Chrome,不新增依赖 |

HTML 里的卡面用相对路径直引 App 打包的思源宋体(`ios/QiCompass/QiCompass/Resources/QiSongti-Regular.otf`),用 Chrome 打开;要看细节把 `:root` 里的 `--k` 从 `.7` 调成 `1`。

## 真实渲染怎么来的(都不进 git)

- 卡面:`PairShareCardContentTests` 里临时加一个用例,`ImageRenderer(content: PairShareCardView(content:).shareCardLightScheme())`、`proposedSize(width: 360, height: nil)`、`scale 2`,把 PNG 写到 `/tmp`;跑完 `git checkout --` 还原。
- 合盘页:临时用例里 `UIHostingController` + 临时 `UIWindow` 挂 `PartnerHeader` / `DualPillarsTable` / `AssessmentCardGrid` / `ElementBalanceSection` / `SyncedFortuneTable`(夹具 = 设计稿例盘 A 甲子 / 丁卯 / 甲寅 / 庚午 × B 己巳 / 庚午 / 丁卯 / 辛丑),等 1.2 秒让 `fadeIn` 落定再 `drawHierarchy(afterScreenUpdates:)`。`ImageRenderer` 不跑 `onAppear`,带 `.fadeIn()` 的页面段用它渲出来是全透明。
- 英文 / 繁体要把模拟器设备语言切过去再渲(解释表与方向短语按进程语言取词),渲完显式写回 `zh-Hans` / `zh_CN`。

## 过程里定下来的几件事

- 四柱上卡 = 让步「不含生辰」这条边界(年柱定出生年份,月柱加日柱定日期,时柱定时辰),用户知情后选的;人物牌不带生日、对方行标的兜底是「对方」。
- 称呼用「我」不用页面上的「你」:卡是发给对方看的。
- 五行卡用枚举值(互补佳 / 互补较弱):页面上的点名串在卡宽下要折行。
- 英文干支保留汉字(§3 决策)+ 带调拼音 + 纳音英文释义;英文装不进 9:16,画布按内容加高——这条偏离待用户过目。
