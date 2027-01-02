# App Store 上架素材（KnowFate · 观命）

> 位置:`tmp/app-store-launch/`(`tmp/` 里白名单放行的目录,进 git)
> 用途:App Store Connect 上架所需的全部文案与素材的**草稿工作区**。所有文案都是 v0.1 草稿,定稿前需用户逐条拍板。
> 事实源:产品定位见 `STRATEGIC_DIFF.md` + `bazi-app-design-doc.md`;视觉见 `DESIGN.md`;付费见 `MONETIZATION.md`。

## 文件索引

| 文件 | 内容 | 状态 |
|---|---|---|
| `listing-zh.md` | 旧版中国区商店文案 | **已作废**,以 `docs/appstore-metadata.md` 三语版为准 |
| `iap-listing.md` | 三个内购的三语显示名称 / 描述 + 审核备注 | v0.3(2027-01-02 合盘价改 $12.99),待用户过目 |
| `privacy-policy.md` | 隐私政策可发布正文 | v0.5(2026-12-30 第五、六章不再收集输入、分级 9+;生效日期 2026-12-30、联系邮箱 hello@knowfate.app;官网页 `site/src/pages/{en,zh-hant}/privacy.astro` 对称维护;公开 URL 2026-12-18 已上线);**v0.5 待重新部署官网** |
| `review-compliance.md` | 审核合规要点(话术边界 / 隐私 / IAP / 年龄分级) | v0.4(2026-12-30) |
| `screenshots-plan.md` | 截图与预览视频规划 | 草稿 v0.1(规划完,图未做) |
| `review-notes.md` | App Review 备注(测试步骤 / 4.3 差异说明 / AI 授权位置) | v0.3(2026-12-30),提交前确认项见文末 |

## 上架流程清单(v1 不上中国大陆;三语同时上)

- [ ] 1. 定稿 `docs/appstore-metadata.md` + `iap-listing.md` 全部文案(用户拍板)
- [ ] 2. Apple Developer 账号确认 + App Store Connect 建 App(_bundle id / SKU_)
- [ ] 3. 截图制作(按 `screenshots-plan.md`,可用 promo-site 生成内容 + 模拟器截图)
- [ ] 4. 重新部署官网,让隐私政策 v0.5 上线(网址 knowfate.app/en/privacy 与 /zh-hant/privacy 已在线)
- [x] 5. 技术支持 URL:https://knowfate.app/en/support(2026-12-28 实测在线)
- [ ] 6. IAP 商品配置:深度 $17.99 / 合盘 $12.99 / 问事 15 问 $4.99(消耗型,文案见 `iap-listing.md`;合盘价 2027-01-02 按 App Store Connect 实配由 $11.99 更新)
- [ ] 7. 年龄分级问卷(按 `review-compliance.md` §年龄分级作答)
- [ ] 8. TestFlight 内测(已有 M6 流程)→ 提交审核

## 硬性字数上限(App Store Connect)

| 字段 | 上限 |
|---|---|
| App 名称 | 30 字符 |
| 副标题 | 30 字符 |
| 关键词 | 100 字符 |
| 推广文本 | 170 字符 |
| 描述 | 4000 字符 |
| 新功能(What's New) | 4000 字符 |
