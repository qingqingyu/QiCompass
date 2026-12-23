# prompt 模板版本历史(CHANGELOG)

> 从 `backend/app/ai/prompts.py` 里 `PROMPT_VERSIONS` 上方的版本注释原样搬出(TASK-30.7,2026-12-02)。
> 按模块分节,每节内时间倒序;搬入的条目正文照搬当时的注释,不改写、不补写
> (2026-12-04 D2 起新条目直接写在这里,`prompts.py` 每行只留一句当前版本说明)。
> v1 prompt 系统(M0–M7)的共享 header 升版对 8 个模块同时生效,只记在共享一节,不逐模块重复。
> m5_wealth / m6_dynamics / m7_manual 没有模块单独的历史,只有共享一节里的升版。
>
> 改模板 = `git mv` 三语 `backend/app/ai/prompts/{zh,zh-hant,en}/{module}_v{N}.md` → `_v{N+1}.md` 后改正文
> (目录只留现役版本,历史只在本文件与 git 历史;见 `README.md`)
> + bump `PROMPT_VERSIONS` + 在对应小节顶部记一条。

## 共享(M0–M7 header / 上下文,D6 注记)

- 2026-12-13(TASK-32.1,D6):章节命盘 JSON 改由 `engine/chart_builder.build_v1_chart`
  经 `context_assembler.chapter_chart_json` 直出(`indent=2`,键按插入序;从格盘多出
  `"xiji_detail": null`),删掉为逐字节对齐旧 iOS 而写的镜像版生成函数(名字见 git
  历史)。**模板未改、
  PROMPT_VERSIONS 不 bump**:模板正文零变化;32.3 改 hash v2 后所有缓存键反正全部换新,
  不存在「旧缓存错配新字节」的窗口。评测机同步改用同一函数与 `canonical_chain_value`,
  链字段违约按线上 503 记 error。

## compatibility_free / compatibility_paid(当前 v7)

- v7(2026-12-21 去 AI 味):合盘免费 / 付费读起来 AI 味重,根子在模板指令本身——
  删掉制造同构的指令:开头「你是一位精通八字合婚/合盘的大师」(身份包装,与设计文档
  「不得把 AI 润色写成大师解读」冲突)、「每段聚焦具体 actionable 洞察」、「每段 2-3 句,
  每句 <50 字」、「直言不绕弯」、各章「分 3-5 段,每段 2-3 短句」、免费版「核心术语保留
  但不主动解释」(与 2026-09-30 修订冲突的遗留);新增「写作方式」一节(冷静的观察者:
  讲两人之间反复发生的具体互动 / 具体动作先于命理依据,术语不放段首 / 不写指点句——
  全章至多一句提醒放章末,可不写 / 不比喻不对仗 / 不写段尾总结与金句 / 段长随内容 /
  平常书面语不用俗语 / 术语每章首现附半句白话);各章说明按同一立场改写(去「雷区」
  「需注意」「契合度 + 建议」句式;付费第三章改写两人对钱的具体做法差异,「谁拍板」
  因同节禁用俗语写成「谁做决定」;流年同步仍每年一段)。字数预算与输出格式不变。
  三语同步(zh-hant 逐句转繁,en 按英文 AI 味重写不直译禁词)。
  zh-hant 写作方式里两处大陆口语按用户 2026-12-22 拍板改成台湾说法
  (v7 尚未发布,不另 bump):「……比……管用」→「……比……有效」、「接地氣」→「親切」。
  规格与验收:docs/去AI味-合盘与问事-plan.md(S4 / S5;基线 run 与盲评见 S3 / S7)。

- v6(2026-11-09 联动):XIJI_RULE_VERSION 1→2(xiji v2 旺衰公式,喜忌
  翻转 9/45)改变合盘 five_elements/流年同步标签的输入——按守护栏
  「引擎规则版本 × 合盘 prompt 版本联动」补课 bump;模板内容不变
  (v6 文件 = v5 byte-identical),纯缓存失效(客户端 24h 缓存键含
  prompt_version,老缓存自然 miss 重生成)。

- v5(2026-10-08 联动补课):COMPATIBILITY_RULE_VERSION 1→2(50dc6aa,
  合冲判定序变更)时联动守护栏尚未立,compat prompt 版本未同步 bump——
  旧 v4 解读缓存(判定序变更前生成)继续命中,与新规则评估卡同屏错配
  24h+。按现行守护栏(CLAUDE.md「引擎规则版本×合盘 prompt 版本联动」)
  补课 bump;模板内容不变(v5 文件 = v4 byte-identical),纯缓存失效。

- v4(2026-09-27 合盘结果页修复):header A/B 盘 → {name_a}/{name_b} 名字化
  (iOS 注入,A=「你/you」,B=对方称呼;老客户端 context 无名字由 render_prompt
  setdefault 兜底 A/B) + 干支接地禁令(禁引用盘外干支,修「申位庚金」编造)
  + zh 纯简体中文约束(修「tends to」夹杂) + 章节标题独立成行约定
  (iOS 按行解析分章排版)。alias `compatibility` 供老 iOS,模板不动不 bump。

## daily_fortune(当前 v7)

- v7(F2,2026-11-23):en 变体加「全文用英文作答」显式指令(en 上下文
  本地化后仍可能随历史中文上文漂移,双保险);zh/zh-hant 模板内容不变
  (zh-hant 原有繁体指令);unknown_hour 变体共用本版本号同步 v7。

- v6 主句两短句\n分隔去逗号 + ask_suggestions 三条候选问题(2026-10-25 问事窗 S2)
  v6(2026-10-25 字号梯度+问事窗):headline 改两个短句,之间不用逗号/顿号、
  写 JSON 转义 \n(修外评「全角逗号在大字号里留洞」+小屏主句排满换行;
  iOS 渲染层按换行拆行呈现(AttributedString(markdown:) 会把软换行折叠
  成空格,headlineText 拆行拼回),v5 老缓存单句照常);新增 ask_suggestions 三条
  「问事」候选问题(取材黄历宜/黄历忌/流日关系或冲,用户点选直发,换行
  \n 分隔)——S4 问事窗数据源,五段字数口径不变(suggestions 不计入)。
  变体 unknown_hour 同步 v6(共用版本号)。

- v5(2026-10-18 S7):headline 不加括号;全文最多一处括号白话注释(只给最难
  懂的术语);禁文言缩略(「忌木故」式省略句),每句完整主谓——修订 v4 的
  「术语首现括注 ≤6 字白话」规则(真机外评 M:正文括号注释读起来碎)。
  变体 unknown_hour 同步 v5(共用版本号)。

- v3 Medium voice(50-80 字散文)→ v4 JSON 五段 {headline,work,relationships,
  energy,reminder},总 90-130 字(修订 2026-08-01 Medium voice 决策);术语首现
  附 ≤6 字白话(S7 语言层级原则随本次 bump 落地);喜忌按后端/不逐时辰点评/
  不输出宜忌列表等约束全部保留。iOS 按字段分领域渲染,解析失败走 .failed
  引擎模板降级(不静默吞);老 v3 缓存随 prompt_version 失效。

- v3 2026-08-31 S09 时辰未知降级:unknown_hour context 切降级模板变体
  daily_fortune_unknown_hour_v{version}.md(日柱×流日为轴,删喜忌栏+12 时辰段);
  正常 context 仅「喜忌约束」改条件式(S06 同款,非空语义不变)。
  变体与主模板共用此版本号(同一 module 的两个渲染面,缓存按 prompt_hash 分叉)。
  附带:en context 的 day_master_strength 不再译 label(raw key 原样进
  prompt,与 zh 一致)——该字段是渲染层分支控制信号,翻译会破坏降级判定。

## daily_ask(当前 v4)

- v4(2026-12-21 去 AI 味):开头「你是一位精通流日推断的命理师」→「你根据今天的盘面
  回答命主的问题」(去身份包装);answer 要求删「最后一句收住」(金句收尾),改为
  「说完就停:不写总结句、祝福句、鼓励句」,依据写成「用白话说出依据——从流日对日主的
  关系、黄历宜忌、流日冲里挑最相关的一两项」(原「踩盘作答」并入);通用要求加三条:
  不用比喻和对仗 / 不写客服腔 / 不写「不是……而是……」。JSON 格式、喜忌约束、
  unknown_hour、命主说不符时的处理、重复提问、字段内引号全部不变。三语同步;
  见 docs/去AI味-合盘与问事-plan.md(§4.4 / S5)。

- v3(F2,2026-11-23):①en 加「全文用英文作答」显式指令(修 en 回答
  漂中文,用户拍板「彻底版」);②端点渲染前接 translate_context
  (黄历/时辰/日期/农历本地化,上下文不再全中文)。缓存键含版本号,
  v2 时代按中文上下文生成的 en 答案自然失效。

- v2(2026-11-22 竞品差评对照 T8):①「与今日解读一致」改窄为「不得推翻
  其中的盘面判断(喜忌、日柱关系、宜忌)」——约束盘面结论,不约束命主
  的现实;②新增「命主说解读不符合实际情况时不争辩」条款(先承认、不
  辩解、不说理解错了,顺着真实处境给可做建议)。三语同步建 v2。

- v1(2026-10-25 问事窗 S4b,MONETIZATION.md §问事窗):一对一踩盘问答。
  上下文 = daily_fortune 同款盘面字段(REQUIRED_FIELDS 直接引用同一清单)
  + 服务端注入的 ask 专属字段(daily_interpretation/ask_conversation/
  user_question/ask_mode_note,由端点组装,不走 iOS builder)。
  输出 {answer, follow_up_suggestions}:answer 踩盘直答,follow_ups
  1-3 条「接着问」候选(发散引导,2026-10-25 拍板)。
  重复问口径(②修订版):ask_mode_note 由端点按「是否已问过同题」注入
  点破指令,模板不引用喜忌类/时柱类字段(unknown_hour 盘同模板可用,
  裸 unknown_hour 值由模板通用要求里的时辰未知指令兜住)。

## daily_fortune_image(当前 v3)

- 每日运势插画(gpt-image-2):prompt 由 image_prompt.py 代码拼装(无 .md 模板),
  版本号仍是缓存键维度——意象表/风格后缀改动时 bump 此处。

- v1 纯水墨 / v2 2026-08-31 底色换轨锁 #E7E2D5(与 App paper 同值)/
  v3 2026-09-01 glass-v2 浅绛设色:赭石+花青淡设色,颜色透得过 hero 玻璃
  纱罩(gettoken 双底图实测),底色仍锁 #E7E2D5;意象表未动。

## v1 prompt 系统(M0–M7,共享 header 升版,适用于全部 8 个模块)

- v13/7/8…(2026-11-10 DeepSeek 质量适配批,evalkit 首轮 DeepSeek 全量
  分诊驱动):①共享 header ✓示范占位符化+m0 写法示范占位符化(治照抄×8)
  ②自检块禁词逐句扫+✗样板+片段重合也算抄(治绝对×6/必然/稳赚)
  ③大运写法补「干支+五行」注记 ✗ 样板(治寅木/申金式×5)
  ④m1-m7 补从格诚实告知条款(v7 批记录的欠账,治隐藏降级×12;m7 不接
    盘面,触发改凭上游结论声明而非 useful_god_candidates 字段,勿对齐回)。

- v12/6/7…(2026-11-09 deep×XIJI 联动 bump,review P2 收口):XIJI_RULE_VERSION
  1→2(xiji v2 旺衰公式,喜忌翻转 9/45)改变 m0-m7 的 chart 输入——deep
  缓存无引擎规则维度,翻转盘的旧缓存命书会与新喜忌卡同屏错配(与合盘
  「引擎规则版本×prompt 版本联动」护栏同构问题,review 抓出后用户拍板
  修)。全部 8 模块 +1,三语文件 byte-identical(纯缓存失效,无文案变化);
  daily 族 24h 自愈,不在本批。

- 2026-10-11 EN 质量批(母语者审读外评):m0-m7 **en 模板**加三块——
  ①证据纪律扩全模块(禁机器字段名进任何输出字符串,此前只有 m0 有);
  ②禁裸数据格式("weight 6"/"Eating God = 0" 式引用改 "Seven Killings
  is strong (6) — …" 括号数字格式);③母语风格基准(完整谓语+主谓一致、
  比喻收敛到能量流动一族、plain verbs)。zh/zh-hant v-next 文件
  byte-identical(纯缓存失效,内容不动——本批拍板范围是 EN 质量)。

- v5 2026-10-11 L3 修正(v4 实跑回归:解析失败 1/160→6+/160):自检块
  「删掉重写/违反即返工」措辞诱导 LLM 写出草稿/自检过程 → 改「内部
  完成,绝不写出自检过程 + 只输出最终定稿纯 JSON」;另加「字符串内
  引用词语用中文引号」(glm-5.2 未转义半角引号是解析失败另一半根因,
  快测 m2 解析成功率 2/4→7/8)。

- v4 2026-10-10 L3 模板深化(治空泛,全 8 模块随共享 header 升版):
  _V1_SYSTEM_PROMPT 加【输出前自检】(反通用陈述三查) + m4/m5/m7 列表
  精确化(恰好 N 项)。动机:离线重判显示「绝对/必然」禁词与列表长度
  是 L1 判据最高频失败,且用户自评「空泛套话」——自检指令直击两类。

- v1 prompt 系统(Stage 5 落地;设计源 bazi-prompt-system-v1.md 尚未入库,见 TASK-30 用户动作 U1)
  M0-M7 共 8 模块,双轨保留:老 7 module 不动,iOS 切换后可下线老的
  链式调用:M0 产 structure_fingerprint → M1-M7 各自带 parent_fingerprint 注入
  2026-09-27 全量 1→2:模板内容不变(_v1.md → _v2.md 改名,byte-identical),
  bump 唯一目的是失效「后端 SQLite + iOS SwiftData」双侧已中毒的截断缓存
  (max_tokens 1024→8192 修复前,m1 等 1500-2500 字模块输出被拦腰截断,
  半截 JSON 入了两层缓存,iOS 渲染层 parse 失败退散文 = 正文 JSON 裸奔)。
  M0 重生成后 temp 0.3 非确定性 → fingerprint 变 → 下游缓存键连带失效
  (链式设计如此,行为正确)。iOS 的 promptVersion 从响应学得,无需发版。

## m0_structure(当前 v13)

当前版本说明:免费:识别主线结构 + 产 structure_fingerprint

- v11 2026-10-21 M0 leak 三段化(plan docs/命书阅读页段落排版A′-plan.md
  S2,用户四版对比稿拍板 A′「结论即标题,段首不缩进」):core_loop.leak
  从一段长文改**固定三段、段间 JSON 转义 \n 分隔**——①代价 ②何时会变
  (大运写法照 v10「约 X 岁起的那十年(某某运)」) ③现在怎么做,每段
  1-2 句,不加「代价:」类段首标签(C 方案段首提示词用户没选)。渲染层
  .lead 换行拆段配合(iOS 同批落地)。写法示范 leak 句同步三段化,示例
  岁数改「约 X 岁」占位(不再写三十岁);JSON 换行转义规则写进【输出前
  自检】(与 v5「中文引号」规则同块——直接回车会让整个 JSON 解析失败,
  evalkit 全量 run 的 M0 解析失败数是验收指标)。同步改六处 leak 写法:
  证据纪律短板条款/三层写法第 1 条/四问之 2/字段职责表 leak 行/写法
  示范/文末校验行。三语同步建 v11。

- v10 2026-10-16 大运括注放宽(plan docs/命书M0-v10大运括注与判据
  误报修复-plan.md,用户拍板「不再跟模型对着干」):v9 展开层禁干支
  规则三轮加压不收敛(全量 run 20 盘 7 张违约,evalkit 只是离线兜底,
  生产无拦截,约 1/3 用户读到违规内容)。放宽为「约 X 岁起的那十年
  (某某运)」——干支只许出现在紧跟年龄短语的括注里(括注只写干支+
  「运」),X 必须是那步大运的起运岁数、括号必须同一步干支(与输入
  对账,evalkit 同批加括注岁数对账判据);展开层其他位置照旧禁干支
  与「干支+五行」注记;结论层仍禁任何干支(括注也不行);evidence
  落锚照旧两处都要有。示例只用 X/某某 占位不写真实干支岁数(防照抄)。
  同步改四处旧规则防自相矛盾:证据纪律短板条款/三层写法第 4 条/
  字段职责表 leak 行/文末校验行;写法示范 leak 句同步为 v10 括注
  形态(某某占位,防示范与规范打架),新增占位短语「某某运/某某運/
  such-and-such pillar」登记进防抄清单(照抄占位符=照抄示例)。
  三语同步建 v10。

- v9 2026-10-14 M0 白话结论层(每题三层:白话结论/展开/据;plan
  docs/命书M0白话结论层-plan.md):schema 新增 main_axis.headline/
  body + core_loop/structure_type/capability_source 的 headline;
  十神首现带白话释义(固定表);数字与干支只进据类字段(dominant
  只写十神名);大运写「约 X 岁起的那十年」;结论/展开层禁工程腔
  词表;示例句不得复用;四问改写。三语同步建 v9,v7+v8 规则零删失。

- v8 2026-10-13 M0 v7 批 review 修复(三处,三语同步):
  ①flow 条款与「leak 唯一讲代价」自相矛盾(旧文「直接讲循环的机制
  与代价」vs 字段职责条款「leak 是唯一讲代价的地方」,模型两头都
  照做→代价说两遍,实施记录「输出端弱仍轻提」残留即此)——flow 改
  只讲机制并显式指回 leak;②从格示例写死样本盘大运「壬寅、癸卯运」
  (模型易照抄到别的从格盘,凭空写出该盘没有的干支,M0 无干支接地
  检查兜底)——改「某步运里水势转旺」+「干支必须引用输入实际存在,
  不得照抄示例」;③EN v7 已有「正文禁裸数据/数字只进 evidence 式
  句子」规则,zh/zh-hant 缺(中文正文满屏「权重 6」,与治「生硬」
  初衷相反)——三语对齐。

- v7 2026-10-12 M0 主线结构内容质量修复(docs/命书M0主线结构内容质量修复-
  plan.md S1,来源:用户真机截图「壹 主线结构」生硬 + 代码核查):
  ①第 3 问去「在命理中属于什么类型」诱导,禁一切「格」结尾格局名(含
  复合:杀印相生格/伤官配印格/食神制杀格/财滋弱杀格——v3 词表只列 13 个
  单十神格名,复合漏网,真机实踩 ADR-0006 红线);②dominant/secondary/
  latent 分层必须与权重排序一致(并列最高 6=6 被塞进「潜伏」实踩);
  ③十神五类归属/地支五行/「坐」用法自检(「土支(…午日)」午属火、
  「财星组(偏财、劫财)」劫财属比劫、「年干丙坐于日主」天干无坐);
  ④正偏同类权重都 >0 须都交代(偏印 3 全文未提);⑤数据口径声明:五行
  计数仅透出 8 字、十神权重含藏干,「水0 但伤官2」= 藏而不透,禁「没有/
  缺失」;⑥缺/藏/弱三分法;⑦短板必须配变化条件(引大运实际干支)+当下
  出路,只下判决=不合格;⑧字段职责去重(one_line 不讲代价/leak 唯一讲
  代价/text 只讲优势——「吸入强输出弱」同结论重复 4 次);⑨机器字段名
  禁用清单补 five_elements/day_master/useful_god_candidates/luck_pillars/
  current_luck/shishen_gan/shishen_zhi;⑩名称禁括注(translate 译回产生
  「杀印相生格(杀印相生格)」重复,translate 同步 v2);⑪从格盘条款
  (全量 run 分诊补):喜忌为空须诚实告知一次+大运条件句只作观察禁
  「补X/宜X」推荐措辞——⑦的条件指令在从格盘上被 LLM 写成「补水」,
  撞 special_pattern 编造喜忌判据。三语同步建 v7。

## m1_talent(当前 v8)

当前版本说明:免费:天赋能力(innate/trained/defensive + one_leverage)

- v8(2026-12-23 去 AI 味,与 m2_high_low v9 同一批,三语同步):先拿 M1 / M2 两章试改,
  盲读通过再推到 M3 / M5 / M7。依据是 2026-10 第一轮评测的 GLM 简体原文(124 章 / 19 盘):
  - **字数下限**逼模型换着说法重复(case_00 的 M2 有 21 段,几乎都在讲同一件事)→ 删
    「总输出 1500-2500 字 / 每字段 150-300 字 / 每条目 100-200 字 / 行为句 ≥ 60%」,改成
    每字段 1-3 句、同一个意思全章只说一次、不复述前面章节。修订 2026-08-11 的加长决策
  - **场景要求**逼模型编用户的生活:它不知道用户的职业,19 盘全部写出「方案 / 汇报 / PPT」
    → 删「写行为必须带情境、对象、动作」「具体场景 / 案例」,改成不编场景、对话和数字
  - 「✓ 你会在别人还在【…】的时候，先【…】」示范句一并删:它本身就是一个场景骨架
  JSON 结构、条目数、证据纪律、从格条款都没动。对比工具:`backend/chapter_trial.sh`
  (新版 / 小白删句 / 编辑改句 三份盲读 + 人工划线对照,旧版附后,`evalkit/naive_reader.py`)

- v3 2026-10-08 排版/内容评审收口(证据引用纪律五条):①evidence 禁机器字段名
  (ten_god_weights/year_stem/hour_branch 等裸引四次复现,像看日志);②藏干十神
  归属照 pillars.shishen_zhi 表,正印/偏印不混(用户盘把辰藏癸算进 Direct
  Resource,lunar_python 实测癸=偏印,引擎无罪系 LLM 概率性翻车);③权重并列
  禁「最重」表述(Direct Wealth 9 vs Companion 9 同分矛盾);④flow 不复述
  from→to 链符号(渲染层已单列 from/to);⑤叙事口径随 day_master_strength/
  useful_god_candidates(身旺忌水局把印讲成助力 = 前后矛盾)。老 v2 缓存随
  prompt_version 自然失效;M0 重生成 fingerprint 变 → 下游链式连带失效(既有行为)。

## m2_high_low(当前 v9)

当前版本说明:付费:高配/低配 + 阈值(环境/信念/觉察)

- v9(2026-12-23 去 AI 味):与 m1_talent v8 同一批、同样的改法,说明见上一节。

- v3 2026-10-10 L1 加粗链条(治章节割裂):M2 补注入 core_loop(此前只有
  fingerprint+innate+defensive,高低配分界与核心循环的损耗段各说各话)。

## m3_system(当前 v8)

当前版本说明:付费:人生系统模式(运行模式/失效环境/理想结构);v6=EN 质量批(10-11)

- v3 2026-10-10 L1 加粗链条:M3 是链上上下文最薄的一章(此前只有 40 字
  fingerprint + 原始盘,等于独立重新推一遍结构,与 M0-M2 割裂最重)。
  补注入 main_axis + core_loop + innate + threshold,模板加「结论一致性」
  指令。deps 顺序 m0→m1→m2 保证走查逐层可重建(_V1_SOURCE_WALK_DEPS 同步)。

## m4_health(当前 v8)

当前版本说明:付费:健康续航(需 age + current_concern);v6=EN 质量批(10-11)

- v3 2026-10-10 L1 加粗链条:M4 补注入 innate(恢复杠杆与「能量回升型天赋」
  对齐,不再只凭五行偏性泛泛而谈)。

## m5_wealth(当前 v7)

当前版本说明:付费:财富结构(需 assets_summary + preference);v5=EN 质量批(10-11)

(无模块单独的历史条目,见上方「v1 prompt 系统」共享一节。)

## m6_dynamics(当前 v7)

当前版本说明:付费:结构动力学高阶(能量路径/杠杆/易损点/升级路径);v5=EN 质量批(10-11)

(无模块单独的历史条目,见上方「v1 prompt 系统」共享一节。)

## m7_manual(当前 v7)

当前版本说明:付费:落地手册(true_leverage + 90 天行动);v5=EN 质量批(10-11)

(无模块单独的历史条目,见上方「v1 prompt 系统」共享一节。)

## translate(当前 v4)

- v4 2026-10-21 A′ 排版批 review 修复(plan docs/命书阅读页段落排版A′-
  plan.md):加第 10 条「字符串值内的换行(\n)原样保留」——翻译模板原只
  要求同构 JSON,M0 v11 起 leak 用换行分三段,译后若被合成一段会退回
  单段显示(不出错但丢失分段)。分段位置与段数一一对应,JSON 输出照旧
  \n 转义不得直接回车。三语同步建 v4;按 D10.6 已接受口径,bump 不让
  已缓存译文失效(必要时手动清缓存)。

- v3 2026-10-13 M0 v7 批 review 修复:第 8 条示例原文用的就是复合硬
  格局名「(杀印相生格)」——示例本身在教模型输出 ADR-0006 禁止的格名
  (旧 EN 缓存被翻译时仍会产出格名,且译后内容不经 evalkit 检查)。
  换中性十神示例(Seven Killings (七杀)→七杀),规则语义不变,三语同步。

- v2 2026-10-12 M0 质量批 S3(D2 翻译腔查实:真机截图 zh 内容 = EN v2 时代
  缓存经 translate 译回,en 源 name "Killings-and-Resource Converter
  (杀印相生格)" 译出「杀印相生格(杀印相生格)」括注重复;evidence 的
  "five_elements: Water 0" 裸字段名被忠实搬进 zh)。补两条:①译名与原文
  括注相同时删括注;②字符串值不得保留源语言机器字段名(下划线标识符按
  含义译:five_elements→五行/ten_god_weights→十神权重),三语同步。

- 翻译模板(D10.2,2026-10-01):/api/interpret/translate 专用,按**目标语言**
  取文件(zh/zh-hant/en 三份)。translate 不进 v1 module 清单(不影响
  check_prompt_sync ② 组 ^m\d_ 匹配),也不进 REQUIRED_FIELDS(不消费
  context,渲染走 translate 端点自建的 _render_translate_prompt——原文
  含 JSON 花括号,不能进 str.format_map)。
  译后内容存目标 module 的缓存键下,translate 版本 bump 不会让已缓存译文
  失效(D10.6 已接受;必要时手动清缓存)。
