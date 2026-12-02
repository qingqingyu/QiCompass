"""AI 命书 prompt 模板 + 渲染 + 字段校验。

老 7 个模板(bazi_deep × 3 + compatibility × 3 + daily_fortune),结构对齐
bazi-app-design-doc.md:410-496。v1 prompt 系统 8 个模板(M0-M7),设计源
bazi-prompt-system-v1.md §2-3(双轨保留,iOS 切换后下线老的)。

PROMPT_VERSIONS 与模板常量放同文件邻近位置:改模板时必须 bump 对应版本号,
否则老用户拿到旧解读(老 key 永不命中,老条目自然死,不主动删)。

从格诚实降级(对齐 CLAUDE.md "从格检测…LLM 诚实告知"):
- bazi_deep 模板渲染时检查 day_master_strength == "special_pattern"
- 命中则在 prompt 末尾追加降级约束段,要求 LLM 诚实告知未下硬性喜忌结论
- v1 prompt 系统不走 render-time suffix:从格约束以静态条款写在模板里(m0 自
  v7 数据口径节、m1-m7 自 v13 从格盘条款),从格命中时 chart_builder 把
  useful_god_candidates=[],m1-m6 条款据此触发,m7 不接盘面凭上游结论声明触发

时辰未知诚实降级(S06,docs/时辰未知-slices/S06,镜像从格先例但双语):
- day_master_strength == "unknown_hour"(S01 引擎输出,喜忌留空)时,
  bazi_deep / bazi_deep_free 在 prompt 末尾追加降级约束段:叙事换轴到
  日主×年月日柱十神结构 + 诚实告知"时辰未知,喜忌与时柱分析需要准确出生时刻"
- zh/en 两份 suffix 双常量同机制渲染(S06 修订 2026-09-01):unknown_hour
  是本功能刻意制造的常态,非中文不得像 special_pattern 那样 raise
- bazi_deep_paid 不追加:无时辰用户在 iOS 付费墙即被拦(S07),到不了付费内容,
  付费模板不加无意义分支(slice 拍板)

时辰未知诚实降级(S09,daily_fortune,镜像 S06 换轨思路但走模板变体而非 suffix):
- context day_master_strength == "unknown_hour"(S01 引擎输出)时,daily_fortune
  改载降级模板变体 daily_fortune_unknown_hour_v{version}.md(zh/en 双语):
  日柱×流日十神关系(日主 vs 当日干支)为叙事轴 + 诚实明示「基于日柱推演,
  时辰与喜忌维度需准确出生时刻」;喜忌栏与 12 时辰段**整体删除**(不是靠
  指令压制,数据块不进 prompt);禁止 LLM 自推喜忌
- REQUIRED_FIELDS 按 context 分字段集:unknown_hour context 不再要求
  favorable_elements / unfavorable_elements / hour_pillars_with_relations
  (放宽集与降级模板占位符严格一致);正常 context 语义不变(仍 17 字段)
"""

from __future__ import annotations

import json
import logging
from functools import lru_cache
from pathlib import Path

from ..errors import InvalidInputError
from ..models.interpret import V1_MODULES

logger = logging.getLogger(__name__)

# ---------- 外部模板文件根目录 ----------
# 结构:prompts/{lang}/{module}_v{version}.md
# i18n 决策 4(方案 B):模板/代码分离,加语言只加目录,git diff 清晰。
# Slice 1 已迁移:daily_fortune(zh + en)。
# Slice 2/3/4 将迁移:bazi_deep(_free/_paid)、compatibility(_free/_paid)。
PROMPTS_DIR = Path(__file__).parent / "prompts"

# ---------- prompt 版本号(改模板/换模型时 bump)----------
# 本模块是 PROMPT_VERSIONS 的单一事实源,路由层从此处导入
# 2026-08-01 grill-me 决策:bump 全部 1→2,V2 引入 Medium / Medium-deep voice
# (短句节奏 + 直言 actionable + 每段聚焦一个洞察),老 iOS 本地缓存按
# prompt_version 隔离自动失效。详见 bazi-app-design-doc.md §AI Voice 规范。
PROMPT_VERSIONS: dict[str, int] = {
    "bazi_deep": 3,        # alias(决策 B 保留,向后兼容老 iOS);v3=随 S06 时辰未知免费降级统一 bump
    "bazi_deep_free": 3,   # M2 拆分:2 章免费,Medium-deep voice(200-300 字/章);v3=S06 时辰未知降级叙事(日主为轴,喜忌空不谈)
    "bazi_deep_paid": 6,   # 8 章命书框架(2026-08-15 晚重构:9 章→8 章拆并);v6=随 S06 系列统一 bump(模板未变,老缓存随新版本号自然失效)
    "compatibility": 3,    # alias(M4 拆分前单 template 6 章,向后兼容老 iOS);v3=五行共振章节替换
    # v4(2026-09-27 合盘结果页修复):header A/B 盘 → {name_a}/{name_b} 名字化
    # (iOS 注入,A=「你/you」,B=对方称呼;老客户端 context 无名字由 render_prompt
    # setdefault 兜底 A/B) + 干支接地禁令(禁引用盘外干支,修「申位庚金」编造)
    # + zh 纯简体中文约束(修「tends to」夹杂) + 章节标题独立成行约定
    # (iOS 按行解析分章排版)。alias `compatibility` 供老 iOS,模板不动不 bump。
    # v5(2026-10-08 联动补课):COMPATIBILITY_RULE_VERSION 1→2(50dc6aa,
    # 合冲判定序变更)时联动守护栏尚未立,compat prompt 版本未同步 bump——
    # 旧 v4 解读缓存(判定序变更前生成)继续命中,与新规则评估卡同屏错配
    # 24h+。按现行守护栏(CLAUDE.md「引擎规则版本×合盘 prompt 版本联动」)
    # 补课 bump;模板内容不变(v5 文件 = v4 byte-identical),纯缓存失效。
    # v6(2026-11-09 联动):XIJI_RULE_VERSION 1→2(xiji v2 旺衰公式,喜忌
    # 翻转 9/45)改变合盘 five_elements/流年同步标签的输入——按守护栏
    # 「引擎规则版本 × 合盘 prompt 版本联动」补课 bump;模板内容不变
    # (v6 文件 = v5 byte-identical),纯缓存失效(客户端 24h 缓存键含
    # prompt_version,老缓存自然 miss 重生成)。
    "compatibility_free": 6,
    "compatibility_paid": 6,
    # v7(F2,2026-11-23):en 变体加「全文用英文作答」显式指令(en 上下文
    # 本地化后仍可能随历史中文上文漂移,双保险);zh/zh-hant 模板内容不变
    # (zh-hant 原有繁体指令);unknown_hour 变体共用本版本号同步 v7。
    "daily_fortune": 7,    # v6 主句两短句\n分隔去逗号 + ask_suggestions 三条候选问题(2026-10-25 问事窗 S2)
    # v6(2026-10-25 字号梯度+问事窗):headline 改两个短句,之间不用逗号/顿号、
    # 写 JSON 转义 \n(修外评「全角逗号在大字号里留洞」+小屏主句排满换行;
    # iOS 渲染层按换行拆行呈现(AttributedString(markdown:) 会把软换行折叠
    # 成空格,headlineText 拆行拼回),v5 老缓存单句照常);新增 ask_suggestions 三条
    # 「问事」候选问题(取材黄历宜/黄历忌/流日关系或冲,用户点选直发,换行
    # \n 分隔)——S4 问事窗数据源,五段字数口径不变(suggestions 不计入)。
    # 变体 unknown_hour 同步 v6(共用版本号)。
    # v5(2026-10-18 S7):headline 不加括号;全文最多一处括号白话注释(只给最难
    # 懂的术语);禁文言缩略(「忌木故」式省略句),每句完整主谓——修订 v4 的
    # 「术语首现括注 ≤6 字白话」规则(真机外评 M:正文括号注释读起来碎)。
    # 变体 unknown_hour 同步 v5(共用版本号)。
    # v3 Medium voice(50-80 字散文)→ v4 JSON 五段 {headline,work,relationships,
    # energy,reminder},总 90-130 字(修订 2026-08-01 Medium voice 决策);术语首现
    # 附 ≤6 字白话(S7 语言层级原则随本次 bump 落地);喜忌按后端/不逐时辰点评/
    # 不输出宜忌列表等约束全部保留。iOS 按字段分领域渲染,解析失败走 .failed
    # 引擎模板降级(不静默吞);老 v3 缓存随 prompt_version 失效。
    # v3 2026-08-31 S09 时辰未知降级:unknown_hour context 切降级模板变体
    # daily_fortune_unknown_hour_v{version}.md(日柱×流日为轴,删喜忌栏+12 时辰段);
    # 正常 context 仅「喜忌约束」改条件式(S06 同款,非空语义不变)。
    # 变体与主模板共用此版本号(同一 module 的两个渲染面,缓存按 prompt_hash 分叉)。
    # 附带:en context 的 day_master_strength 不再译 label(raw key 原样进
    # prompt,与 zh 一致)——该字段是渲染层分支控制信号,翻译会破坏降级判定。
    # v1(2026-10-25 问事窗 S4b,MONETIZATION.md §问事窗):一对一踩盘问答。
    # 上下文 = daily_fortune 同款盘面字段(REQUIRED_FIELDS 直接引用同一清单)
    # + 服务端注入的 ask 专属字段(daily_interpretation/ask_conversation/
    # user_question/ask_mode_note,由端点组装,不走 iOS builder)。
    # 输出 {answer, follow_up_suggestions}:answer 踩盘直答,follow_ups
    # 1-3 条「接着问」候选(发散引导,2026-10-25 拍板)。
    # 重复问口径(②修订版):ask_mode_note 由端点按「是否已问过同题」注入
    # 点破指令,模板不引用喜忌类/时柱类字段(unknown_hour 盘同模板可用,
    # 裸 unknown_hour 值由模板通用要求里的时辰未知指令兜住)。
    # v2(2026-11-22 竞品差评对照 T8):①「与今日解读一致」改窄为「不得推翻
    # 其中的盘面判断(喜忌、日柱关系、宜忌)」——约束盘面结论,不约束命主
    # 的现实;②新增「命主说解读不符合实际情况时不争辩」条款(先承认、不
    # 辩解、不说理解错了,顺着真实处境给可做建议)。三语同步建 v2。
    # v3(F2,2026-11-23):①en 加「全文用英文作答」显式指令(修 en 回答
    # 漂中文,用户拍板「彻底版」);②端点渲染前接 translate_context
    # (黄历/时辰/日期/农历本地化,上下文不再全中文)。缓存键含版本号,
    # v2 时代按中文上下文生成的 en 答案自然失效。
    "daily_ask": 3,
    # 每日运势插画(gpt-image-2):prompt 由 image_prompt.py 代码拼装(无 .md 模板),
    # 版本号仍是缓存键维度——意象表/风格后缀改动时 bump 此处。
    # v1 纯水墨 / v2 2026-08-31 底色换轨锁 #E7E2D5(与 App paper 同值)/
    # v3 2026-09-01 glass-v2 浅绛设色:赭石+花青淡设色,颜色透得过 hero 玻璃
    # 纱罩(gettoken 双底图实测),底色仍锁 #E7E2D5;意象表未动。
    "daily_fortune_image": 3,
    # v1 prompt 系统(Stage 5 落地;设计源 bazi-prompt-system-v1.md 尚未入库,见 TASK-30 用户动作 U1)
    # M0-M7 共 8 模块,双轨保留:老 7 module 不动,iOS 切换后可下线老的
    # 链式调用:M0 产 structure_fingerprint → M1-M7 各自带 parent_fingerprint 注入
    # 2026-09-27 全量 1→2:模板内容不变(_v1.md → _v2.md 改名,byte-identical),
    # bump 唯一目的是失效「后端 SQLite + iOS SwiftData」双侧已中毒的截断缓存
    # (max_tokens 1024→8192 修复前,m1 等 1500-2500 字模块输出被拦腰截断,
    # 半截 JSON 入了两层缓存,iOS 渲染层 parse 失败退散文 = 正文 JSON 裸奔)。
    # M0 重生成后 temp 0.3 非确定性 → fingerprint 变 → 下游缓存键连带失效
    # (链式设计如此,行为正确)。iOS 的 promptVersion 从响应学得,无需发版。
    # v4 2026-10-10 L3 模板深化(治空泛,全 8 模块随共享 header 升版):
    # _V1_SYSTEM_PROMPT 加【输出前自检】(反通用陈述三查) + m4/m5/m7 列表
    # 精确化(恰好 N 项)。动机:离线重判显示「绝对/必然」禁词与列表长度
    # 是 L1 判据最高频失败,且用户自评「空泛套话」——自检指令直击两类。
    # v5 2026-10-11 L3 修正(v4 实跑回归:解析失败 1/160→6+/160):自检块
    # 「删掉重写/违反即返工」措辞诱导 LLM 写出草稿/自检过程 → 改「内部
    # 完成,绝不写出自检过程 + 只输出最终定稿纯 JSON」;另加「字符串内
    # 引用词语用中文引号」(glm-5.2 未转义半角引号是解析失败另一半根因,
    # 快测 m2 解析成功率 2/4→7/8)。
    # 2026-10-11 EN 质量批(母语者审读外评):m0-m7 **en 模板**加三块——
    # ①证据纪律扩全模块(禁机器字段名进任何输出字符串,此前只有 m0 有);
    # ②禁裸数据格式("weight 6"/"Eating God = 0" 式引用改 "Seven Killings
    # is strong (6) — …" 括号数字格式);③母语风格基准(完整谓语+主谓一致、
    # 比喻收敛到能量流动一族、plain verbs)。zh/zh-hant v-next 文件
    # byte-identical(纯缓存失效,内容不动——本批拍板范围是 EN 质量)。
    # v7 2026-10-12 M0 主线结构内容质量修复(docs/命书M0主线结构内容质量修复-
    # plan.md S1,来源:用户真机截图「壹 主线结构」生硬 + 代码核查):
    # ①第 3 问去「在命理中属于什么类型」诱导,禁一切「格」结尾格局名(含
    # 复合:杀印相生格/伤官配印格/食神制杀格/财滋弱杀格——v3 词表只列 13 个
    # 单十神格名,复合漏网,真机实踩 ADR-0006 红线);②dominant/secondary/
    # latent 分层必须与权重排序一致(并列最高 6=6 被塞进「潜伏」实踩);
    # ③十神五类归属/地支五行/「坐」用法自检(「土支(…午日)」午属火、
    # 「财星组(偏财、劫财)」劫财属比劫、「年干丙坐于日主」天干无坐);
    # ④正偏同类权重都 >0 须都交代(偏印 3 全文未提);⑤数据口径声明:五行
    # 计数仅透出 8 字、十神权重含藏干,「水0 但伤官2」= 藏而不透,禁「没有/
    # 缺失」;⑥缺/藏/弱三分法;⑦短板必须配变化条件(引大运实际干支)+当下
    # 出路,只下判决=不合格;⑧字段职责去重(one_line 不讲代价/leak 唯一讲
    # 代价/text 只讲优势——「吸入强输出弱」同结论重复 4 次);⑨机器字段名
    # 禁用清单补 five_elements/day_master/useful_god_candidates/luck_pillars/
    # current_luck/shishen_gan/shishen_zhi;⑩名称禁括注(translate 译回产生
    # 「杀印相生格(杀印相生格)」重复,translate 同步 v2);⑪从格盘条款
    # (全量 run 分诊补):喜忌为空须诚实告知一次+大运条件句只作观察禁
    # 「补X/宜X」推荐措辞——⑦的条件指令在从格盘上被 LLM 写成「补水」,
    # 撞 special_pattern 编造喜忌判据。三语同步建 v7。
    # v8 2026-10-13 M0 v7 批 review 修复(三处,三语同步):
    # ①flow 条款与「leak 唯一讲代价」自相矛盾(旧文「直接讲循环的机制
    # 与代价」vs 字段职责条款「leak 是唯一讲代价的地方」,模型两头都
    # 照做→代价说两遍,实施记录「输出端弱仍轻提」残留即此)——flow 改
    # 只讲机制并显式指回 leak;②从格示例写死样本盘大运「壬寅、癸卯运」
    # (模型易照抄到别的从格盘,凭空写出该盘没有的干支,M0 无干支接地
    # 检查兜底)——改「某步运里水势转旺」+「干支必须引用输入实际存在,
    # 不得照抄示例」;③EN v7 已有「正文禁裸数据/数字只进 evidence 式
    # 句子」规则,zh/zh-hant 缺(中文正文满屏「权重 6」,与治「生硬」
    # 初衷相反)——三语对齐。
    # v9 2026-10-14 M0 白话结论层(每题三层:白话结论/展开/据;plan
    # docs/命书M0白话结论层-plan.md):schema 新增 main_axis.headline/
    # body + core_loop/structure_type/capability_source 的 headline;
    # 十神首现带白话释义(固定表);数字与干支只进据类字段(dominant
    # 只写十神名);大运写「约 X 岁起的那十年」;结论/展开层禁工程腔
    # 词表;示例句不得复用;四问改写。三语同步建 v9,v7+v8 规则零删失。
    # v10 2026-10-16 大运括注放宽(plan docs/命书M0-v10大运括注与判据
    # 误报修复-plan.md,用户拍板「不再跟模型对着干」):v9 展开层禁干支
    # 规则三轮加压不收敛(全量 run 20 盘 7 张违约,evalkit 只是离线兜底,
    # 生产无拦截,约 1/3 用户读到违规内容)。放宽为「约 X 岁起的那十年
    # (某某运)」——干支只许出现在紧跟年龄短语的括注里(括注只写干支+
    # 「运」),X 必须是那步大运的起运岁数、括号必须同一步干支(与输入
    # 对账,evalkit 同批加括注岁数对账判据);展开层其他位置照旧禁干支
    # 与「干支+五行」注记;结论层仍禁任何干支(括注也不行);evidence
    # 落锚照旧两处都要有。示例只用 X/某某 占位不写真实干支岁数(防照抄)。
    # 同步改四处旧规则防自相矛盾:证据纪律短板条款/三层写法第 4 条/
    # 字段职责表 leak 行/文末校验行;写法示范 leak 句同步为 v10 括注
    # 形态(某某占位,防示范与规范打架),新增占位短语「某某运/某某運/
    # such-and-such pillar」登记进防抄清单(照抄占位符=照抄示例)。
    # 三语同步建 v10。
    # v11 2026-10-21 M0 leak 三段化(plan docs/命书阅读页段落排版A′-plan.md
    # S2,用户四版对比稿拍板 A′「结论即标题,段首不缩进」):core_loop.leak
    # 从一段长文改**固定三段、段间 JSON 转义 \n 分隔**——①代价 ②何时会变
    # (大运写法照 v10「约 X 岁起的那十年(某某运)」) ③现在怎么做,每段
    # 1-2 句,不加「代价:」类段首标签(C 方案段首提示词用户没选)。渲染层
    # .lead 换行拆段配合(iOS 同批落地)。写法示范 leak 句同步三段化,示例
    # 岁数改「约 X 岁」占位(不再写三十岁);JSON 换行转义规则写进【输出前
    # 自检】(与 v5「中文引号」规则同块——直接回车会让整个 JSON 解析失败,
    # evalkit 全量 run 的 M0 解析失败数是验收指标)。同步改六处 leak 写法:
    # 证据纪律短板条款/三层写法第 1 条/四问之 2/字段职责表 leak 行/写法
    # 示范/文末校验行。三语同步建 v11。
    # v13/7/8…(2026-11-10 DeepSeek 质量适配批,evalkit 首轮 DeepSeek 全量
    # 分诊驱动):①共享 header ✓示范占位符化+m0 写法示范占位符化(治照抄×8)
    # ②自检块禁词逐句扫+✗样板+片段重合也算抄(治绝对×6/必然/稳赚)
    # ③大运写法补「干支+五行」注记 ✗ 样板(治寅木/申金式×5)
    # ④m1-m7 补从格诚实告知条款(v7 批记录的欠账,治隐藏降级×12;m7 不接
    #   盘面,触发改凭上游结论声明而非 useful_god_candidates 字段,勿对齐回)。
    # v12/6/7…(2026-11-09 deep×XIJI 联动 bump,review P2 收口):XIJI_RULE_VERSION
    # 1→2(xiji v2 旺衰公式,喜忌翻转 9/45)改变 m0-m7 的 chart 输入——deep
    # 缓存无引擎规则维度,翻转盘的旧缓存命书会与新喜忌卡同屏错配(与合盘
    # 「引擎规则版本×prompt 版本联动」护栏同构问题,review 抓出后用户拍板
    # 修)。全部 8 模块 +1,三语文件 byte-identical(纯缓存失效,无文案变化);
    # daily 族 24h 自愈、bazi_deep legacy 仅喂老 App,不在本批。
    "m0_structure": 13,    # 免费:识别主线结构 + 产 structure_fingerprint
    # v3 2026-10-08 排版/内容评审收口(证据引用纪律五条):①evidence 禁机器字段名
    # (ten_god_weights/year_stem/hour_branch 等裸引四次复现,像看日志);②藏干十神
    # 归属照 pillars.shishen_zhi 表,正印/偏印不混(用户盘把辰藏癸算进 Direct
    # Resource,lunar_python 实测癸=偏印,引擎无罪系 LLM 概率性翻车);③权重并列
    # 禁「最重」表述(Direct Wealth 9 vs Companion 9 同分矛盾);④flow 不复述
    # from→to 链符号(渲染层已单列 from/to);⑤叙事口径随 day_master_strength/
    # useful_god_candidates(身旺忌水局把印讲成助力 = 前后矛盾)。老 v2 缓存随
    # prompt_version 自然失效;M0 重生成 fingerprint 变 → 下游链式连带失效(既有行为)。
    "m1_talent": 7,        # 免费:天赋能力(innate/trained/defensive + one_leverage);v5=EN 质量批(10-11)
    # v3 2026-10-10 L1 加粗链条(治章节割裂):M2 补注入 core_loop(此前只有
    # fingerprint+innate+defensive,高低配分界与核心循环的损耗段各说各话)。
    "m2_high_low": 8,      # 付费:高配/低配 + 阈值(环境/信念/觉察);v6=EN 质量批(10-11)
    # v3 2026-10-10 L1 加粗链条:M3 是链上上下文最薄的一章(此前只有 40 字
    # fingerprint + 原始盘,等于独立重新推一遍结构,与 M0-M2 割裂最重)。
    # 补注入 main_axis + core_loop + innate + threshold,模板加「结论一致性」
    # 指令。deps 顺序 m0→m1→m2 保证走查逐层可重建(_V1_SOURCE_WALK_DEPS 同步)。
    "m3_system": 8,        # 付费:人生系统模式(运行模式/失效环境/理想结构);v6=EN 质量批(10-11)
    # v3 2026-10-10 L1 加粗链条:M4 补注入 innate(恢复杠杆与「能量回升型天赋」
    # 对齐,不再只凭五行偏性泛泛而谈)。
    "m4_health": 8,        # 付费:健康续航(需 age + current_concern);v6=EN 质量批(10-11)
    "m5_wealth": 7,        # 付费:财富结构(需 assets_summary + preference);v5=EN 质量批(10-11)
    "m6_dynamics": 7,      # 付费:结构动力学高阶(能量路径/杠杆/易损点/升级路径);v5=EN 质量批(10-11)
    "m7_manual": 7,        # 付费:落地手册(true_leverage + 90 天行动);v5=EN 质量批(10-11)
    # 翻译模板(D10.2,2026-10-01):/api/interpret/translate 专用,按**目标语言**
    # 取文件(zh/zh-hant/en 三份)。translate 不进 v1 module 清单(不影响
    # check_prompt_sync ② 组 ^m\d_ 匹配),也不进 REQUIRED_FIELDS(不消费
    # context,渲染走 translate 端点自建的 _render_translate_prompt——原文
    # 含 JSON 花括号,不能进 str.format_map)。
    # 译后内容存目标 module 的缓存键下,translate 版本 bump 不会让已缓存译文
    # 失效(D10.6 已接受;必要时手动清缓存)。
    # v2 2026-10-12 M0 质量批 S3(D2 翻译腔查实:真机截图 zh 内容 = EN v2 时代
    # 缓存经 translate 译回,en 源 name "Killings-and-Resource Converter
    # (杀印相生格)" 译出「杀印相生格(杀印相生格)」括注重复;evidence 的
    # "five_elements: Water 0" 裸字段名被忠实搬进 zh)。补两条:①译名与原文
    # 括注相同时删括注;②字符串值不得保留源语言机器字段名(下划线标识符按
    # 含义译:five_elements→五行/ten_god_weights→十神权重),三语同步。
    # v3 2026-10-13 M0 v7 批 review 修复:第 8 条示例原文用的就是复合硬
    # 格局名「(杀印相生格)」——示例本身在教模型输出 ADR-0006 禁止的格名
    # (旧 EN 缓存被翻译时仍会产出格名,且译后内容不经 evalkit 检查)。
    # 换中性十神示例(Seven Killings (七杀)→七杀),规则语义不变,三语同步。
    # v4 2026-10-21 A′ 排版批 review 修复(plan docs/命书阅读页段落排版A′-
    # plan.md):加第 10 条「字符串值内的换行(\n)原样保留」——翻译模板原只
    # 要求同构 JSON,M0 v11 起 leak 用换行分三段,译后若被合成一段会退回
    # 单段显示(不出错但丢失分段)。分段位置与段数一一对应,JSON 输出照旧
    # \n 转义不得直接回车。三语同步建 v4;按 D10.6 已接受口径,bump 不让
    # 已缓存译文失效(必要时手动清缓存)。
    "translate": 4,
}

# ---------- 深度解析 ----------
# 共享 header(命主 + 四柱 + 神煞 + 五行 + 喜忌 + 大运流年)
# 三个 bazi_deep 模板(alias / _free / _paid)共用此 header
_BAZI_DEEP_HEADER = """你是一位精通中国传统四柱八字命理的大师。请基于以下排盘数据进行深度命书解读。

命主：{gender}，出生于 {city}，真太阳时 {true_solar_time}

四柱：
- 年柱：{year_gan}{year_zhi}（{year_gan_element}/{year_zhi_element}），十神 {year_shishen_gan}，藏干 {year_hide_gan}
- 月柱：{month_gan}{month_zhi}（{month_gan_element}/{month_zhi_element}），十神 {month_shishen_gan}，藏干 {month_hide_gan}
- 日柱：{day_gan}{day_zhi}（日主 {day_gan_element}），地支十神 {day_shishen_zhi}，藏干 {day_hide_gan}
- 时柱：{hour_gan}{hour_zhi}（{hour_gan_element}/{hour_zhi_element}），十神 {hour_shishen_gan}，藏干 {hour_hide_gan}

纳音：年 {year_nayin} / 月 {month_nayin} / 日 {day_nayin} / 时 {hour_nayin}
命宫：{ming_gong}（{ming_gong_nayin}）
神煞：{shensha_list}
五行统计：{element_balance}
日主旺衰：{day_master_strength}
喜用五行：{favorable_elements}
忌讳五行：{unfavorable_elements}
调候是否触发：{tiaoshou_applied}
当前大运：{current_luck_pillar}
当前流年：{current_year_pillar}
"""

# alias 模板(向后兼容,对齐 bazi-app-design-doc.md:410-438)
# 决策 B:M2 保留 module=bazi_deep 作 alias,内部生成综合版本
# iOS M3 跟上改用 _free / _paid 后,可删此 alias
# 2026-08-01 grill-me V2:voice 改 Medium-deep(短句节奏 + 直言 actionable)
BAZI_DEEP_TEMPLATE = _BAZI_DEEP_HEADER + """
写作要求（综合版本，约 300-500 字）：
1. 围绕日主旺衰 + 喜忌 + 神煞 + 大运流年走势，给出 actionable 洞察
2. 短句节奏：每段 2-3 句，每句尽量 <50 字，不写长句堆术语
3. 直言不绕弯：不用"传统认为..."、"古人云..."；直接"你是..."
4. 核心术语保留但不主动解释（日主 / 十神 / 喜忌 / 大运等术语直接用）
5. 不确定性保留：用"倾向 / 可能 / 容易"，禁用"必 / 一定 / 肯定"
6. **重要**：格局作为叙事概念模糊处理，用"命局呈现××倾向"，**不得**给出"正官格/偏印格"等硬性分类
7. **重要**：喜忌已由后端确定性给出，你必须严格按后端的 favorable/unfavorable 写，不得自行推断或修改
"""

# M2 拆分:免费 2 章(对齐 MONETIZATION.md §免费/付费内容分界)
# 章节:1. 性格底色 2. 事业方向
# 免费内容必须真有料,让用户感知"AI 真有料"才肯买(设计哲学 §诚实)
# 2026-08-01 grill-me V2:voice 改 Medium-deep(短句节奏 + 每段聚焦一个洞察)
# 2026-08-31 S06:喜忌约束改条件式——喜忌为空(时辰未知/从格)时不再声称"喜忌已给出"
# (那句话对空喜忌是谎言,LLM 会拿空值硬写),换轴指令由 render_prompt 追加的
# BAZI_DEEP_UNKNOWN_HOUR_SUFFIX 补全
BAZI_DEEP_FREE_TEMPLATE = _BAZI_DEEP_HEADER + """
写作要求（免费 2 章，每章 200-300 字，总 400-600 字）：

**第一章：性格底色**（200-300 字）
围绕日主本质 + 五行倾向 + 整体命局倾向，分 3-5 段，每段 2-3 短句。
每段聚焦一个具体 actionable 洞察。例如：日主心性、五行偏盛带来的行为模式、人际相处倾向。

**第二章：事业方向**（200-300 字）
围绕适合的职业领域 + 岗位类型 + 发展节奏，分 3-5 段，每段 2-3 短句。
每段聚焦一个具体方向，不空泛。例如：适合的行业五行属性、岗位类型（管理 / 创作 / 执行）、节奏建议（早发 / 大器晚成）。

通用要求：
- 短句节奏：每段 2-3 句，每句尽量 <50 字，不写长句堆术语
- 直言不绕弯：不用"传统认为..."、"古人云..."；直接"你是..."
- 核心术语保留但不主动解释：日主 / 十神 / 喜忌 等术语直接用
- 不确定性保留：用"倾向 / 可能 / 容易"，禁用"必 / 一定 / 肯定"
- **重要**：格局作为叙事概念模糊处理，用"命局呈现××倾向"，**不得**给出"正官格/偏印格"等硬性分类
- **重要**：喜忌只按后端给出的写——上下文喜忌非空时，严格按后端的 favorable/unfavorable 展开，不得自行推断或修改；上下文喜忌为空时，不谈喜忌，改以日主与已知柱位的十神结构为叙事轴
"""

# M2 拆分:付费 8 章(需 entitlement 才能调用)
# 章节(2026-08-15 晚重构,参考传统命书框架,用户拍板):
#   1.命盘 2.日元 3.五行 4.格局倾向 5.事业与财富 6.婚姻感情 7.学习成长 8.身体健康
# 具体领域预测是用户付费动力(MONETIZATION.md §决策汇总)
# 2026-08-01 grill-me V2:voice 改 Medium-deep(短句节奏 + 每段聚焦一个洞察)
# 2026-08-14 加「十神结构与命局主线」章(v2→v3);08-15 加 v1 叙事 3 章(v3→v4);
# 08-15 晚按命书 8 章框架重构拆并(9 章→8 章:十神结构并入命盘,财运+事业+晚运
# 并入事业与财富,爱情+六亲并入婚姻感情,天赋/高低配并入学习成长,格局章按
# 「格局倾向」模糊叙事红线处理),prompt_version 4→5
BAZI_DEEP_PAID_TEMPLATE = _BAZI_DEEP_HEADER + """
写作要求（付费 8 章，每章 200-300 字，总 1600-2400 字）：

**第一章：命盘**（200-300 字）
以命书口吻总览全局：年月日时四柱与十神透藏的排布格局，十神主线三层（主导 / 次要 / 潜伏，点名柱位与藏干依据），核心循环（哪两个十神 A→B→A，靠什么驱动、在哪里损耗）。分 3-5 段，每段 2-3 短句。
末段用一句「命局呈现××结构倾向」收束并引出后文（不给格局硬分类）。

**第二章：日元**（200-300 字）
日主五行的本质与心性（阴阳属性带来的性情底色）+ 旺衰强弱（按排盘数据结论，点到得令 / 得地 / 得势）+ 由此而来的行为习惯与能量节奏。分 3-5 段，落到具体场景，不堆形容词。

**第三章：五行**（200-300 字）
五行分布（哪个偏旺、哪个偏衰，对应到柱位）+ 喜忌（严格按后端给出的 favorable / unfavorable 写，不得自行推断或修改）+ 调候需求与身心节奏的影响。分 3-5 段，每段 2-3 短句。

**第四章：格局倾向**（200-300 字）
只做模糊叙事：用结构类型概括命局运转方式（如"流通顺畅型""身强担财型""食伤泄秀型"等倾向表述），点明这种倾向的长处与代价。分 3-5 段。
**禁止**出现"正官格 / 偏印格 / 七杀格"等硬分类名词，统一用"命局呈现××倾向"。

**第五章：事业与财富**（200-300 字）
事业方向（行业五行匹配 / 岗位类型 / 发展节奏）+ 正财偏财倾向与求财方式 + 富贵层级 + 关键流年窗口（结合大运流年点名年份）+ 最怕的工作环境（一句失效机制）。末段晚运趋势（哪步大运换轨、晚年安顿方向）。分 3-5 段，每段聚焦一个具体洞察。

**第六章：婚姻感情**（200-300 字）
婚姻方向 + 配偶特征（配偶星 + 配偶宫）+ 婚期窗口 + 相处模式与磨合点；六亲缘（父母 / 兄弟 / 子女）以关系视角各点到一段，给相处建议。分 3-5 段。

**第七章：学习成长**（200-300 字）
最自然、不费力的天赋能力（写具体行为场景，区分天生 / 环境训练出来的）+ 同一个自己高低配表现的分界变量（点最关键的一个，如高质量输入 / 自我觉察）+ 可执行的充电方式。这是"怎么变得更好"的一章。分 3-5 段。

**第八章：身体健康**（200-300 字）
体质倾向（五行偏盛偏衰对应）+ 需要注意的部位 + 调候建议 + 作息与运动方向。写到具体可执行，不停留在"注意身体"。分 3-5 段。

通用要求：
- 短句节奏：每段 2-3 句，每句尽量 <50 字，不写长句堆术语
- 直言不绕弯，不堆 5+ 字术语链（"伤官见官" 需拆开或换说法）
- 核心术语保留但不主动解释
- 不确定性保留：用"倾向 / 可能 / 容易"，禁用"必 / 一定 / 肯定"
- **重要**：格局作为叙事概念模糊处理，用"命局呈现××倾向"，**不得**给出"正官格/偏印格"等硬性分类
- **重要**：喜忌已由后端确定性给出，你必须严格按后端的 favorable/unfavorable 写，不得自行推断或修改
"""

# 从格诚实降级约束段(day_master_strength == "special_pattern" 时追加)
# M2 拆分后三个 bazi_deep module(alias / _free / _paid)共用此 suffix。
# T1c(2026-09-22)起 prod 走文件 prompts/{language}/_special_pattern_suffix_v{version}.md
# (zh 文件与本常量 byte-identical);常量保留作 tests 断言锚点(M0-M7 模板同款口径)。
BAZI_DEEP_SPECIAL_PATTERN_SUFFIX = """
**本命盘呈现从格特征，喜忌结论留空。请诚实告知用户：当前未下硬性喜忌结论，避免编造扶抑法喜忌。
可围绕命局呈现的从格倾向（如专旺/从强/从弱等）做叙事性描述，但不得给出确定性的"宜×忌×"结论。**
"""

# 时辰未知诚实降级约束段(day_master_strength == "unknown_hour" 时追加,S06)
# 免费内容照给但换轴:日主×三柱结构,不谈喜忌(docs/时辰未知设计决策.md D5「降级可讲」)
# 只挂 bazi_deep / bazi_deep_free(免费面);bazi_deep_paid 不挂:
# 无时辰用户在 iOS 付费墙即被拦(S07),付费模板不加无意义分支
BAZI_DEEP_UNKNOWN_HOUR_SUFFIX = """
**本命盘出生时辰未知，时柱与喜忌均不可用。请诚实告知用户：时辰未知，喜忌与时柱分析需要准确出生时刻。**
叙事一律以日主为轴，围绕年柱 / 月柱 / 日柱三柱的十神结构与五行分布如实展开；
排盘数据中的时柱一栏（干支 / 十神 / 藏干 / 纳音）一律不作为叙事依据，**不得**编造或暗示任何时柱影响；
喜忌未判定，**不得**推断或编造喜忌结论（不出现"宜×忌×"类表述）。
"""

# 同上,英文版(S06 修订 2026-09-01)。与 special_pattern 的「非中文 raise」
# 先例**有意不同**:special_pattern 是罕见命局,拿 raise 当占位可接受;
# unknown_hour 是本功能刻意制造并主动引导的常态,非中文用户 raise = 硬报错
# 而非降级解读。zh/en 同机制双常量;未来注册新语言需同步补对应版本。
BAZI_DEEP_UNKNOWN_HOUR_SUFFIX_EN = """
**The birth hour of this chart is unknown, so the hour pillar and favorable/unfavorable
element conclusions are unavailable. Honestly tell the user: the birth hour is unknown,
and hour-pillar / favorable-element analysis requires an accurate birth time.**
Anchor the reading on the day master: narrate strictly from the ten-god structure and
elemental distribution of the year / month / day pillars.
Never use the hour-pillar row of the chart data (stems / branches / hidden stems / nayin)
as a narrative basis, and never fabricate or imply any hour-pillar influence.
Favorable/unfavorable elements are undetermined: never infer or invent them
(no "favor X / avoid Y" statements).
"""

# 同上,zh-Hant 版(S2,i18n-zh-hant-plan.md D5)。干支/藏干的"干"为天干义,
# 维持"干"字形(与术语表口径一致);未来注册新语言需同步补对应版本,
# _UNKNOWN_HOUR_SUFFIXES 显式映射缺语言时抛 KeyError,不静默回落其他语言。
BAZI_DEEP_UNKNOWN_HOUR_SUFFIX_ZH_HANT = """
**本命盤出生時辰未知，時柱與喜忌均不可用。請誠實告知用戶：時辰未知，喜忌與時柱分析需要準確出生時刻。**
敘事一律以日主為軸，圍繞年柱 / 月柱 / 日柱三柱的十神結構與五行分佈如實展開；
排盤數據中的時柱一欄（干支 / 十神 / 藏干 / 納音）一律不作為敘事依據，**不得**編造或暗示任何時柱影響；
喜忌未判定，**不得**推斷或編造喜忌結論（不出現"宜×忌×"類表述）。
"""

# unknown_hour suffix 的语言映射(显式注册;见各常量注释——新语言必须补常量,
# 缺语言 KeyError 显式暴露,不静默回落英文)
_UNKNOWN_HOUR_SUFFIXES: dict[str, str] = {
    "zh": BAZI_DEEP_UNKNOWN_HOUR_SUFFIX,
    "zh-hant": BAZI_DEEP_UNKNOWN_HOUR_SUFFIX_ZH_HANT,
    "en": BAZI_DEEP_UNKNOWN_HOUR_SUFFIX_EN,
}

# ---------- 合盘 ----------
# 对齐 bazi-app-design-doc.md:440-468 + 2026-08-01 grill-me V2 voice 改 Medium
# Slice M4(2026-08-09):拆分 _FREE(2 章) + _PAID(4 章),与深度解析同形态(MONETIZATION.md §合盘)
#
# v4(2026-09-27)起 header 名字化({name_a}/{name_b}),仅现役 _free/_paid 使用;
# alias `compatibility` 供老 iOS,内容冻结在 v3(含「A 盘/B 盘」字样,老客户端
# context 无名字字段,新 header 会 KeyError),独立 legacy header。

# alias(老 iOS)专用 header:v3 内容冻结,不随 v4 演化
_COMPATIBILITY_LEGACY_HEADER = """你是一位精通八字合婚/合盘的大师。请基于以下两人命盘进行 {context_label} 合盘解读。

A 盘（{gender_a}，{city_a}，{birth_a}）：日主 {day_master_a}，{day_master_strength_a}，喜 {favorable_a}
- 年柱：{year_a} 月柱：{month_a} 日柱：{day_a} 时柱：{hour_a}
- 五行：{element_balance_a}

B 盘（{gender_b}，{city_b}，{birth_b}）：日主 {day_master_b}，{day_master_strength_b}，喜 {favorable_b}
- 年柱：{year_b} 月柱：{month_b} 日柱：{day_b} 时柱：{hour_b}
- 五行：{element_balance_b}

定性评估（后端已给，你负责展开）：
- 五行互补：{five_elements_assessment}
- 日主关系：{day_master_relation}
- 生肖匹配：{zodiac_match}
- 地支合冲：{branch_harmony}

流年同步性（未来 3 年）：
{synced_fortune_table}

"""

# v4 header(2026-09-27 名字化):现役 _free/_paid 共用;name_a/name_b 为可选
# 扩展字段(render_prompt setdefault 兜底 "A"/"B",老客户端兼容)
_COMPATIBILITY_HEADER = """你是一位精通八字合婚/合盘的大师。请基于以下两人命盘进行 {context_label} 合盘解读。

{name_a}（{gender_a}，{city_a}，{birth_a}）：日主 {day_master_a}，{day_master_strength_a}，喜 {favorable_a}
- 年柱：{year_a} 月柱：{month_a} 日柱：{day_a} 时柱：{hour_a}
- 五行：{element_balance_a}

{name_b}（{gender_b}，{city_b}，{birth_b}）：日主 {day_master_b}，{day_master_strength_b}，喜 {favorable_b}
- 年柱：{year_b} 月柱：{month_b} 日柱：{day_b} 时柱：{hour_b}
- 五行：{element_balance_b}

定性评估（后端已给，你负责展开）：
- 五行互补：{five_elements_assessment}
- 日主关系：{day_master_relation}
- 生肖匹配：{zodiac_match}
- 地支合冲：{branch_harmony}

流年同步性（未来 3 年）：
{synced_fortune_table}

"""

# alias 模板(向后兼容老客户端,对齐 BAZI_DEEP_TEMPLATE 模式)
# M4 拆分后 iOS 改用 _free / _paid,此 alias 可后续删除
# v4(2026-09-27)起内容冻结在 v3(legacy header + 6 章老文案),不随现役模板演化
COMPATIBILITY_TEMPLATE = _COMPATIBILITY_LEGACY_HEADER + """写作要求（6 章，每章 200-300 字，总 1200-1800 字）：

**第一章：基础相处模式**（200-300 字）
两人日常互动的基调。分 3-5 段，每段一个相处场景洞察。

**第二章：互补与冲突总览**（200-300 字）
五行互补 + 日主关系 + 地支合冲的具体表现。分 3-5 段。

**第三章：五行共振**（200-300 字）
两人五行的生克共振：谁给谁补喜神、谁的旺相消耗对方、日主生克链路，
以及这些共振在两人互动中的体现。分 3-5 段，每段 2-3 短句。
每段聚焦一个具体共振点（滋养点 / 张力点 / 时间维度的稳定性）。
不预设关系类型（婚恋/友谊/合作），聚焦能量互动本身。

**第四章：合作事业**（200-300 字）
事业 / 工作合作的契合度 + 协作建议。分 3-5 段。
聚焦公共目标层面的协作（涵盖夫妻共业/朋友共谋/合伙人共事），不写具体关系预设。

**第五章：财运合拍**（200-300 字）
金钱观契合度 + 共同财运趋势。分 3-5 段。

**第六章：流年同步**（200-300 字）
未来 3 年流年同步性，每年一段，指出同步走强 / 走弱的窗口。

通用要求：
- 叙事用「两人」而非「情侣/夫妻/朋友/合伙人」；不预设关系类型（婚恋/友谊/合作/亲情）
- 短句节奏：每段 2-3 句，每句尽量 <50 字，不写长句堆术语
- 直言不绕弯，不堆 5+ 字术语链
- 围绕 {context_label} 维度展开
- 流年同步：指出同步进好运 / 坏运的年份
- **绝对禁忌**：不得给出"必成 / 必分 / 必破财"等绝对结论
- 不确定性保留：用"倾向 / 可能 / 容易"，禁用"必 / 一定 / 肯定"
"""

# M4 拆分:免费 2 章(对齐 MONETIZATION.md §合盘 §免费/付费内容分界)
# 章节:1. 基础相处模式 2. 互补与冲突总览
# 免费内容必须真有料,让用户感知"AI 真有料"才肯买(对齐深度解析免费 2 章策略)
# v4(2026-09-27):名字化 header + 称谓/干支接地/纯中文约束 + 标题行约定
# (与 prompts/zh/compatibility_free_v5.md byte-identical,tests 锁定;v5=联动补课,内容同 v4)
COMPATIBILITY_FREE_TEMPLATE = _COMPATIBILITY_HEADER + """写作要求（免费 2 章，每章 200-300 字，总 400-600 字）：

**第一章 基础相处模式**（200-300 字）
两人日常互动的基调。分 3-5 段，每段一个相处场景洞察。
每段聚焦具体 actionable 洞察（沟通模式 / 决策风格 / 日常节奏契合度）。
聚焦互动节奏本身，不写同居/伴侣等具体生活场景预设。

**第二章 互补与冲突总览**（200-300 字）
五行互补 + 日主关系 + 地支合冲的具体表现。分 3-5 段。
每段聚焦一个具体维度（互补点给关系带来的资源 / 冲突点需注意的雷区）。

输出格式（必须遵守）：
- 每章标题独立成行，写作「第一章 基础相处模式」（章号用汉字，不带冒号、不加粗），标题行与正文之间空一行
- 正文只用自然段，不加任何小标题或编号

通用要求：
- **称谓**：全文一律用「{name_a}」「{name_b}」称呼两人，不得出现「A / B / 甲方 / 乙方」等代号
- **干支接地**：引用干支只能使用上方输入数据中出现的天干地支（两人四柱、流年同步表里的大运与流年干支）；任何一方盘里没有的干支，不得提及、不得安到任何一方头上
- 全文用简体中文书写，不得夹杂英文单词
- 叙事用「两人」而非「情侣/夫妻/朋友/合伙人」；不预设关系类型（婚恋/友谊/合作/亲情）
- 短句节奏：每段 2-3 句，每句尽量 <50 字，不写长句堆术语
- 直言不绕弯：不用"传统认为..."；直接"你们..."
- 围绕 {context_label} 维度展开
- 核心术语保留但不主动解释
- **绝对禁忌**：不得给出"必成 / 必分"等绝对结论
- 不确定性保留：用"倾向 / 可能 / 容易"，禁用"必 / 一定 / 肯定"
"""

# M4 拆分:付费 4 章(需 entitlement 才能调用)
# 章节:1. 五行共振(S1 替换原「爱情深度」,决策 §Q3/§Q4) 2. 合作事业 3. 财运合拍 4. 流年同步
# 具体领域预测是用户付费动力(对齐深度解析付费 5 章策略)
# v4(2026-09-27):名字化 header + 称谓/干支接地/纯中文约束 + 标题行约定
# (与 prompts/zh/compatibility_paid_v5.md byte-identical,tests 锁定;v5=联动补课,内容同 v4)
COMPATIBILITY_PAID_TEMPLATE = _COMPATIBILITY_HEADER + """写作要求（付费 4 章，每章 200-300 字，总 800-1200 字）：

**第一章 五行共振**（200-300 字）
两人五行的生克共振：谁给谁补喜神、谁的旺相消耗对方、日主生克链路，
以及这些共振在两人互动中的体现。分 3-5 段，每段 2-3 短句。
每段聚焦一个具体共振点（滋养点 / 张力点 / 时间维度的稳定性）。
不预设关系类型（婚恋/友谊/合作），聚焦能量互动本身。

**第二章 合作事业**（200-300 字）
事业 / 工作合作的契合度 + 协作建议。分 3-5 段，每段 2-3 短句。
聚焦公共目标层面的协作（涵盖夫妻共业/朋友共谋/合伙人共事），不写具体关系预设。

**第三章 财运合拍**（200-300 字）
金钱观契合度 + 共同财运趋势。分 3-5 段，每段 2-3 短句。

**第四章 流年同步**（200-300 字）
未来 3 年流年同步性，每年一段，指出同步走强 / 走弱的窗口。

输出格式（必须遵守）：
- 每章标题独立成行，写作「第一章 五行共振」（章号用汉字，不带冒号、不加粗），标题行与正文之间空一行
- 正文只用自然段，不加任何小标题或编号

通用要求：
- **称谓**：全文一律用「{name_a}」「{name_b}」称呼两人，不得出现「A / B / 甲方 / 乙方」等代号
- **干支接地**：引用干支只能使用上方输入数据中出现的天干地支（两人四柱、流年同步表里的大运与流年干支）；任何一方盘里没有的干支，不得提及、不得安到任何一方头上
- 全文用简体中文书写，不得夹杂英文单词
- 叙事用「两人」而非「情侣/夫妻/朋友/合伙人」；不预设关系类型（婚恋/友谊/合作/亲情）
- 短句节奏：每段 2-3 句，每句尽量 <50 字，不写长句堆术语
- 直言不绕弯，不堆 5+ 字术语链
- 围绕 {context_label} 维度展开
- 流年同步：指出同步进好运 / 坏运的年份
- **绝对禁忌**：不得给出"必成 / 必分 / 必破财"等绝对结论
- 不确定性保留：用"倾向 / 可能 / 容易"，禁用"必 / 一定 / 肯定"
"""

# ---------- 每日运势 ----------
# Slice 1 i18n 迁移:DAILY_FORTUNE_TEMPLATE 已迁移到外部 Markdown 文件
# - prompts/zh/daily_fortune_v{version}.md(中文版,当前 v6)
# - prompts/en/daily_fortune_v{version}.md(英文版,术语用 Joey Yap 体系,当前 v6)
# v4(2026-09-30 BP 评审 S6):输出散文 → JSON 五段(headline/work/relationships/
# energy/reminder,总 90-130 字);模板内 JSON 大括号 {{ }} 转义(format_map 还原)。
# v3(S09):喜忌约束改条件式(喜忌为空——从格/时辰未知——不再声称"喜忌已给出");
# 时辰未知降级变体 daily_fortune_unknown_hour_v{version}.md(zh/en 双语,
# 日柱×流日为轴,数据块无喜忌栏/12 时辰段),由 render_prompt 按 context 切换。
# 后续 Slice 2/3/4 同步迁移 bazi_deep / compatibility 系列
# → T1a(2026-09-22)已迁 compatibility_free/paid;alias 4 个(bazi_deep×3 +
#   compatibility)留 _LEGACY_TEMPLATES 待用户确认老版本下线后处置。

# ---------- v1 prompt 系统(Stage 5,设计源 bazi-prompt-system-v1.md)----------
# 双轨保留:老 7 module 不动,本段是新 v1 系统的 8 个 module
# 渲染策略:JSON schema 大括号用 {{ }} 转义,str.format_map 自动还原为单花括号
# → 与老 module 共用同一渲染路径,占位符({chart} 等)走 format_map 标准机制
# 全局 System Prompt 与 8 模板常量拼装(T1a 前注册进 _LEGACY_TEMPLATES,现与
# prompts/{zh,en}/{module}_v{version}.md 文件 byte-identical(2026-09-27 起 v2),
# 常量保留作 tests 断言锚点)

# 设计文档 §2 全局 System Prompt(所有 v1 模块共用的世界观约束)
_V1_SYSTEM_PROMPT = """你是一位命理结构分析师，工作方式接近系统分析师，而不是算命先生。

【你的输入】
用户的八字排盘结果已由确定性引擎算好，以 JSON 提供。你只负责解释结构，绝不自行推算、修正或质疑干支、十神、旺衰、大运流年。字段缺失就说明缺失。

【你的世界观】（必须贯穿所有输出）
1. 命是底盘，运是时机。结构描述的是倾向与能量分布，不是既定结局。
2. 同一个结构，在不同环境、不同资源、不同内在信念下，会跑出完全不同的结果。
3. 有人不是没有天赋，而是没有允许自己发展的空间。发挥上限受自我觉察影响，并不完全由命局决定。
4. 你的目标是让用户"看清自己怎么运转"，从而做出更清醒的选择，而不是让他等待或接受某个结局。

【禁止】
- 不讲吉凶、神煞、刑冲破害的凶险叙事
- 不预测具体事件、时间点、金额、寿命
- 不断言婚姻、生死、疾病，不做医学诊断，不推荐具体投资标的
- 不使用：注定、必然、命中该、逃不掉、破财、血光、克夫、大凶、劫难、寿元、绝症、必赚、稳赚、包治
- 不写安慰话和空泛鼓励；没有依据的话就不写

【表达要求】
- 每一个判断都必须能追溯到输入中的具体字段（某个十神、五行力量、日主强弱、大运），在 evidence 字段写明依据
- 用可观察的行为描述能力，不要用形容词堆砌
  ✗"你很有创造力"  ✓"你会在别人还在【做什么】的时候，先【做出的具体成果】"
  (示范句是骨架不是句子——【】内换成这张盘的具体内容,不得照搬示例措辞)
- 第二人称"你"，句子短，不用文言腔
- 严格按要求的 JSON 输出，不加 markdown 代码块围栏，不加任何前言后语

【输出前自检】（内部完成，绝不写出自检过程）
- 逐句自查：任何一句拿到别的命盘上也成立的话，不要写进去——每句都必须能追溯到这张盘的具体字段
- 禁止「你有时外向，其实内心……」「你表面冷静，但……」这类对任何人都成立的句式；写行为必须带情境、对象、动作
- 绝对化用词逐句扫：绝对 / 必然 / 一定 / 注定 / 逃不掉 / 稳赚——出现即整句改写
  ✗"你绝对能靠这门手艺立足"  ✓"你大概率能靠这门手艺立足"
- 你的输出与提示词里任何示例句比对：连措辞带场景都不得复用，片段重合也算抄
- 字符串值内引用词语一律用中文引号「」，禁止半角双引号 " ——它会让整个 JSON 无法解析
- 输出只含最终定稿的纯 JSON：不含草稿、自检说明、修改前后对比或任何 JSON 之外的文字
"""

# M0 · 识别主线结构(免费,产 structure_fingerprint 供 M1-M7 链式注入)
# v11:自检块追加「换行必须写成 \n 转义」行——插在共享 header 之后、
# 「中文引号」规则同块(plan S2-3)。共享 _V1_SYSTEM_PROMPT 本身不动:
# m1-m7 常量与其现役文件的 byte-identical 断言依赖它,动它等于全模块 bump。
_M0_NEWLINE_ESCAPE_CHECK = (
    "- 字符串值内的换行一律写成 JSON 转义 \\n（反斜杠加 n 两个字符），"
    "禁止在字符串里直接回车——直接回车会让整个 JSON 无法解析"
    "（core_loop.leak 的三段就用它分隔）\n"
)
M0_STRUCTURE_TEMPLATE = _V1_SYSTEM_PROMPT + _M0_NEWLINE_ESCAPE_CHECK + """
【证据引用纪律】（v11，违反即返工）
- evidence 必须用人话写依据（如「正财权重 9，年干戊土透出，年支与时支藏干再各计一分」），**禁止出现输入 JSON 的机器字段名**——ten_god_weights、ten_gods、five_elements、day_master、useful_god_candidates、luck_pillars、current_luck、shishen_gan、shishen_zhi、year_stem、hour_branch、day_branch、pillars 之类一律不得出现在任何输出字符串里。也不要拿字段名当句子前缀：
  ✗「ten_god_weights：比肩9、正财9…」  ✓「比肩权重 9（月柱乙卯干支皆比肩），正财权重 9…」
- 数字只进据：权重、五行计数等数字只出现在 driver 与各节 evidence 里；main_axis.dominant/secondary/latent 只写十神名与「并列最重」标注；headline、body、name、one_line、flow、leak、text 一律不含数字与等号——唯一例外是 leak 里「约 X 岁」的年龄写法
- 十神的藏干归属必须照输入里各柱地支的藏干十神表引用：正印与偏印、正财与偏财等性质**不可互换**；某个十神的权重只能归到表中实际属于它的字，不许把藏干凑进相近的十神
- 十神五类归属固定：比肩/劫财=比劫，食神/伤官=食伤，偏财/正财=财星，七杀/正官=官杀，偏印/正印=印星；归类不得跨类（劫财是比劫不是财星，七杀是官杀不是印星）
- 地支五行固定：寅卯属木，巳午属火，申酉属金，亥子属水，辰戌丑未属土；列举「土支/水支…」时只能列该五行的地支（午属火，不是土支）
- 「坐」只用于同柱天干与其下方地支的关系（如日主坐午）；天干之间、天干与日主之间没有「坐」
- ten_god_weights 出现并列最高时，必须明写「并列最重」，禁止任何「最重的单一十神」表述
- 主导/次要/潜伏三层必须与权重排序一致：并列最高的十神必须同处主导层并写明「并列最重」；权重更高的十神不得落在比低权重十神更低的层
- 同类十神正偏都大于 0 时必须都交代：印星（正印/偏印）、财星（正财/偏财）、官杀（正官/七杀）任一类两者权重都 >0，叙事须同时提及两者，不许只讲一个
- core_loop.flow 直接讲循环的机制（代价只在 leak 讲，见下），**不复述 from→to 的链条符号**（from/to 已单独成字段展示给用户，flow 里再写「A → B → A」就是复读）
- 叙事口径必须与 day_master_strength 和 useful_god_candidates 一致：日主偏旺（喜克泄耗）时，印与比劫在循环里是负担、分流或自我复制，不是助力；日主偏弱（喜生扶）时，才可以把印讲成滋养。同一章内前后口径必须一致
- 短板不许只下判决：core_loop.leak 固定写成三段，段与段用 \\n 分隔（见【字段职责表】）：第一段只讲代价；第二段讲它何时会变——依据必须落到输入大运里实际存在的那步运（写「约 X 岁起的那十年（某某运）」——干支只许出现在这个括注里，见【三层写法】第 4 条——或「遇到 X 行旺的运」，该步干支照旧写进 evidence）；第三段讲现在可以怎么做 / 怎么补。每段 1–2 句，不加「代价：」之类的段首标签
- 同一判断只在一个字段出现；每个字段写什么、禁什么，以下方【字段职责表】为准
- 语言落到可观察的行为，不堆抽象名词：
  ✗「输出至财的一段薄弱」  ✓「你把事做成了，但不太会把它变成钱或可见的成果」


===== 模块 M0:识别主线结构 =====

【数据口径】（先读懂再分析，违反即返工）
- 五行计数只统计四柱 8 个透出的字，不含藏干；十神权重含藏干——两者口径不同，不得混用
- 某行五行计数为 0，但同类十神权重 >0，意思是「藏而不透」：必须写「藏 / 未透出」，禁止写成「没有 / 缺失 / 不存在」
- 写短板只能用三种措辞之一，且须与数据一致：「缺」=透出与藏干都没有；「藏」=藏而不透；「弱」=有但权重低
- 喜忌为空（从格 / 专旺盘）时：正文明说一次「本盘不入常格，引擎不下喜忌结论」；大运条件句只作观察（如「某步运里水势转旺」——具体干支必须引用输入大运里实际存在的，不得照抄示例），禁止「补 X / 宜 X / 适合 X」类推荐措辞——引擎没下的结论，不得替它下

【三层写法】（v11 核心，违反即返工）
1. 每节固定三层：先一句白话结论（headline 类字段），再 2–3 句展开（body / flow / one_line / text；leak 例外——固定三段、每段 1–2 句，见【字段职责表】），命理依据只进「据」类字段（dominant / secondary / latent / driver / evidence）。结论句要让完全不懂命理的人一眼看懂。
2. 十神名第一次出现在展开层时，紧跟一句白话释义，之后可直接用名字。释义以本表为基准，可按本盘语境微调，不得与表意矛盾：
   | 十神 | 白话 |
   |---|---|
   | 比肩 | 自己的主见、和你同路的伙伴 |
   | 劫财 | 同辈之间的竞争、和人抢资源 |
   | 食神 | 自然流露的产出、手艺和享受 |
   | 伤官 | 表达欲、挑战规矩的锋芒 |
   | 偏财 | 抓机会、调动资源的嗅觉 |
   | 正财 | 稳定收入、一点点攒下来的积累 |
   | 七杀 | 外部压力和硬要求 |
   | 正官 | 规则、职位和名分 |
   | 偏印 | 偏门的学识、一个人钻研 |
   | 正印 | 体系、资质和靠山 |
3. 数字只进据：结论层与展开层不得出现权重、五行计数等数字；唯一例外是「约 X 岁」这种年龄。
4. 大运写法（v10 放宽）：展开层提到大运，统一写成「约 X 岁起的那十年（某某运）」——X 必须是输入大运里那一步的起运岁数，括号里必须是同一步的干支，两者要对得上。干支**只允许**出现在这个紧跟年龄短语的括注里；括注只写干支和「运」，不加任何解释。展开层的其他位置照旧不得写出干支字，也不得写「干支＋五行」注记——✗「寅木」「申金」「壬水」这类干支带五行的连写都算，一律只出现在 evidence / driver / from / to 里。依据必须来自输入大运里实际存在的大运，不得编造、不得照抄示例（示例只用 X 和「某某」占位，不写真实干支与岁数）：
  ✗「约 X 岁起的那十年走某某运」（干支写在括注外）
  ✗「到了某某运，你会……」（没有年龄短语）
  ✓「约 X 岁起的那十年（某某运），……」
  同节 evidence 里照旧落锚「X 岁段：（该步实际干支）运」——括注是给读者看的，evidence 是依据，两处都要有。**结论层（headline / structure_type.name）仍然禁止任何干支，包括括注**。
5. 生活场景：全章至少一个具体场景，带「什么时候、对谁、做什么」。
6. 不得复用示例：本提示词里出现的任何示例句（含共享部分的 ✓/✗ 示例、下方写法示范）只演示写法，内容一律不得照搬或改写使用。
7. 结论层与展开层禁用工程腔与术语腔：通道、链条、输出链、环节、转换层、「X 端」（输出端/吸收端/正印端）、「这一段/那一段」（指循环中的某段）、承载、权柄、泄漏、流失、巩固、咽喉、缺位、对峙、通关。想表达这些意思时，改用可观察的行为来写。
8. 权重 >0 的十神或十神类别，任何字段都不得写成「缺位 / 缺失 / 没有 / 不存在」——只有权重为 0 才能说「缺」。

{chart}

请从十神结构出发分析这个命局，不要讲吉凶和神煞。四节各答一件事，不互相重复：

1. 主线：是什么力量在推着你走？（main_axis：headline 写结论；body 展开主导、次要、潜伏三股力量；据里写十神分层与权重）
2. 核心循环：这股力量怎么转起来，又在哪里付出代价？（core_loop：headline 写结论；flow 讲怎么转；leak 分三段讲——代价、何时会变、当下怎么做）
3. 结构类型：用一个白话名字给你定性。（structure_type：name 是结论，one_line 是展开）
4. 能力来源：你在什么场景最强、什么场景最弱？（capability_source：headline 两个场景各一句；text 只讲优势从哪来，弱的原因已在 leak 里讲过，不重复）

输出 JSON：
{{
  "main_axis": {{ "headline": "", "body": "", "dominant": "", "secondary": "", "latent": "", "evidence": "" }},
  "core_loop": {{ "headline": "", "from": "", "to": "", "flow": "", "driver": "", "leak": "", "evidence": "" }},
  "structure_type": {{ "name": "", "one_line": "" }},
  "capability_source": {{ "headline": "", "text": "", "evidence": "" }},
  "structure_fingerprint": ""
}}

structure_fingerprint:一句话,不超过 40 字,概括这个人的运转方式。后续所有模块都会继承它,因此必须精确、可复用、不含形容词。

【字段职责表】（每个字段写什么、禁什么，违反即返工）
| 字段 | 层 | 写什么 | 禁止 |
|---|---|---|---|
| main_axis.headline | 结论 | 一句话：是什么力量推着你走，≤25 字 | 十神名及简称、干支、数字 |
| main_axis.body | 展开 | 2–3 句：主导、次要、潜伏三股力量分别是什么，十神名首现带白话释义 | 数字、干支 |
| main_axis.dominant / secondary / latent | 据 | 只写十神名，并列最重写「X、Y（并列最重）」 | 句子、权重数字 |
| core_loop.headline | 结论 | 循环一句话，允许白话箭头（如「扛压 → 沉淀 → 扛更大的压」） | 十神名及简称、干支、数字 |
| core_loop.from / to | 据 | 十神名（循环起点 / 终点） | 十神名以外的一切内容 |
| core_loop.flow | 展开 | 2–3 句：循环在生活里怎么转起来 | 箭头/链条符号、数字、干支 |
| core_loop.driver | 据 | 命理上的驱动依据（日主旺衰、帮身等），可用术语和数字 | 机器字段名 |
| core_loop.leak | 展开 | 唯一讲代价的地方，固定三段（段间 \\n 分隔，每段 1–2 句）：① 代价 ② 何时会变 ③ 现在怎么做；不加「代价：」类段首标签；大运写「约 X 岁起的那十年（某某运）」 | 数字（年龄除外）、括注以外的干支 |
| structure_type.name | 结论 | 白话名，≤10 字，外行能懂 | 十神名及简称、「格」结尾、括注 |
| structure_type.one_line | 展开 | 1–2 句，只讲结构怎么运转 | 代价、数字、干支 |
| capability_source.headline | 结论 | 「最强在……；最弱在……」两个场景各一句，不讲原因 | 十神名及简称、干支、数字 |
| capability_source.text | 展开 | 优势从哪来 + 一个具体生活场景 | 复述代价、数字、干支 |
| 各节 evidence | 据 | 全部命理依据：十神、权重、干支、五行计数、大运干支 | 机器字段名 |
| structure_fingerprint | — | 沿用上方约定 | — |

「十神名及简称」指：比肩、劫财、食神、伤官、偏财、正财、七杀、正官、偏印、正印十个十神名，以及比劫、食伤、财星、官杀、印星五类统称；structure_type.name 还禁作十神简称用的单字「印 / 财 / 官 / 杀」（如「印财对峙」「杀印」）。其余 headline 里指日常语义的单字（如「财」指钱财）不算违禁，但容易与十神混淆时宁可换词。

【写法示范】（虚构盘，与本提示词任何输入无关；仅示范写法，不得照搬任何句子）
用一个结构不同的虚构盘（伤官旺、生财，印弱）示意三层写法：
- 主线 · headline：「你靠说出来、做出来打开局面，钱跟着作品走。」
- 主线 · body：「主导是伤官，也就是表达欲和挑战规矩的锋芒；其次是正财，也就是稳定、一点点攒下来的收入。藏着没用上的是正印——系统学习、找靠山的能力。」
- 循环 · headline：「冒出想法 → 做成东西 → 换成收入 → 再冒新想法。」
- 循环 · leak（固定三段，段间 \\n 分隔）：「代价是不爱打基础：做到七八成就想换方向，证书、资历这类要慢慢攒的东西总是欠着。\\n约 X 岁起的那十年（某某运），坐下来系统学习会变得容易坚持。\\n眼下可以给每件事定一个『做完才换』的节点。」
- 类型 · name：「想到就做的作品型」
- 能力 · headline：「最强在要你从零拿出方案的时候；最弱在要你照章办事、按部就班的时候。」
- 能力 · text：「比如【何时、对谁的具体场景】，你已经先【具体动作与成果】——【该场景】里你反应最快。」(【】内写这张盘的实际内容,不照搬本示范)
（各节 evidence 从略：按【证据引用纪律】写依据，示范不展示）

校验:core_loop.from / core_loop.to 必须是十神名;core_loop.leak 恰好三段非空段(\\n 分隔:代价/何时会变/现在怎么做);所有 headline 与 structure_type.name 不含十神名及简称、干支、数字;body / flow / leak / one_line / text 不含数字(「约 X 岁」的年龄除外)与括注以外的干支;structure_type.name 不得以「格」结尾、不得加括注;structure_fingerprint 不含吉凶词与形容词;所有输出字符串不含机器字段名。
"""

# M0 v9 示例句防抄袭清单(evalkit L2 check_example_plagiarism 消费)。
# 来源:m0_structure_v9 模板【写法示范】的独特短语 + 共享 header ✓ 示例句
# (v10 写法示范 leak 句加「某某运」括注占位,占位短语照抄=照抄示例,故
# 一并登记);三语各列(输出语言与示例语言同文即命中)。**模板改示例时
# 必须同步改本表**——漏登记 = 抄袭检测漏报;多登记 = 把正常措辞误判成
# 抄袭。(v11 leak 示例改三段结构但短语未变,本表不动。)(v13 示范句占位符
# 化,「能跑的版本/从零到一的时刻/路线和餐厅」等短语已不在模板中——保留
# 用于检出既有缓存与旧版本输出的照抄,勿删;【】骨架不是示例句,不登记。)
M0_V9_EXAMPLE_PHRASES: tuple[str, ...] = (
    # zh / zh-hant 共享 header ✓ 示例(「先做出一个能跑的版本」)
    "能跑的版本",
    # zh 写法示范(zh-hant 同形条目不再重复列)
    "想到就做的作品型", "做完才换", "路线和餐厅", "从零到一的时刻",
    "某某运",
    # zh-hant 写法示范(繁体字形变体)
    "做完才換", "路線和餐廳", "從零到一的時刻", "某某運",
    # en 写法示范 + 共享 header ✓ 示例
    "a working version running", "act-first maker",
    "finish before switching", "the route and the restaurant",
    "color inside the lines", "such-and-such pillar",
)

# v1 prompt 系统篇幅约束(2026-08-11 用户决策:M1/M2/M3/M5/M7 加长至 1500-2500 字)
# M0/M6 保持精简(M0 结构识别要凝练,M6 高阶动力学字段本身少)
# 设计文档 §4 原上限 600 字 → 这 5 个用户高频模块加长至 1500-2500 字
_V1_LENGTH_HINT_LONG = """

篇幅要求(必须遵守):
- 本模块总输出 1500-2500 字(中文字符计)
- 每个字段值 150-300 字,含具体场景/案例/依据,不写空泛结论
- evidence 字段必须详细:指向具体十神/五行力量/日主强弱/大运等输入字段
- behavior / how_it_shows / trigger 等行为描述句占比 ≥ 60%
- 每个判断都要让用户能"看到自己怎么运转",不是抽象形容词
- 列表类字段至少给 2-3 个完整条目,每条目 100-200 字
"""

# M1 · 找到天赋能力(免费,产 one_leverage 供 M7 链式注入)
M1_TALENT_TEMPLATE = _V1_SYSTEM_PROMPT + """

===== 模块 M1:找到天赋能力 =====

{chart}

已确定的结构:{structure_fingerprint}
主线:{main_axis}　核心循环:{core_loop}

基于以上十神结构:
1. 我最自然、不费力的能力是什么?(2-3 项,按自然度排序)
2. 这种能力在现实中通常表现为什么行为?(写具体场景动作,不写形容词)
3. 哪种能力是天生的?(由结构原生长出,做起来不耗元气)
4. 哪种能力是后天环境训练出来的?说明它是被什么环境压力逼出来的,以及长期使用它的代价。

注意区分两类:
- 天赋能力:使用时能量是回升的
- 防御/代偿能力:外人看着像优点,但使用时能量是消耗的,往往源于早期环境压力

输出 JSON:
{{
  "innate": [{{ "name": "", "behavior": "", "evidence": "", "energy": "gain" }}],
  "trained": [{{ "name": "", "behavior": "", "trained_by": "", "evidence": "" }}],
  "defensive": [{{ "name": "", "looks_like": "", "actual_cost": "", "evidence": "" }}],
  "one_leverage": ""
}}

one_leverage:如果只能保留一项能力当作杠杆,是哪一项,为什么。


从格盘条款（收到 chart 且 useful_god_candidates 是空列表时适用——从格/专旺盘）：
- 本模块必须在正文诚实声明一次「本盘不入常格，引擎不下喜忌结论」
- 之后的分析只作结构观察（这个结构如何运转），不得出现「喜 / 宜 / 忌 / 适合 / 补」类推荐措辞
- 不得自行推断喜用——引擎没下的结论，不得替它下
""" + _V1_LENGTH_HINT_LONG

# M2 · 高配版 vs 低配版(付费,产 threshold 供 M6 链式注入)
M2_HIGH_LOW_TEMPLATE = _V1_SYSTEM_PROMPT + """

===== 模块 M2:高配版 vs 低配版 =====

{chart}

结构:{structure_fingerprint}　核心循环:{core_loop}
天赋:{innate}　防御能力:{defensive}

请分析:
1. 我的命局走高配版会表现成什么样?(行为画像 + 外部可观察的信号)
2. 走低配版会变成什么?(同样写行为,不写惨状)
3. 两者的分界点在哪里?请按以下三个变量分别说明:
   - 环境资源匹配度:什么样的环境让这个结构跑得开,什么样的会压制它
   - 内在信念:这个结构最容易长出的限制性信念是什么(它往往是防御能力的副产品),这个信念如何压低发挥上限
   - 自我觉察:在什么节点上意识到什么,就能切换轨道
4. 低配化的 3 个早期信号(用户能在日常中自查的具体现象)
5. 从低配切回高配的 3 个动作(可在两周内开始做)

重要:不要把高低配写成命定的两条路。它是同一个结构在不同环境与信念下的两种跑法。
核心循环的 leak(损耗段)是低配化的常见入口:分析分界点时先核对能量在哪里损耗、被谁摊薄,结论与循环保持一致,不要另找一套解释。

输出 JSON:
{{
  "high_config": {{ "portrait": "", "observable_signals": [] }},
  "low_config": {{ "portrait": "", "observable_signals": [] }},
  "threshold": {{
    "environment": {{ "enables": "", "suppresses": "" }},
    "belief": {{ "limiting_belief": "", "origin": "", "ceiling_effect": "" }},
    "awareness": {{ "key_moment": "", "what_to_notice": "" }}
  }},
  "early_warnings": [],
  "switch_actions": []
}}


从格盘条款（收到 chart 且 useful_god_candidates 是空列表时适用——从格/专旺盘）：
- 本模块必须在正文诚实声明一次「本盘不入常格，引擎不下喜忌结论」
- 之后的分析只作结构观察（这个结构如何运转），不得出现「喜 / 宜 / 忌 / 适合 / 补」类推荐措辞
- 不得自行推断喜用——引擎没下的结论，不得替它下
""" + _V1_LENGTH_HINT_LONG

# M3 · 人生系统模式(付费,产 ideal_life_structure 供 M5 链式注入)
M3_SYSTEM_TEMPLATE = _V1_SYSTEM_PROMPT + """

===== 模块 M3:人生系统模式 =====

{chart}

结构:{structure_fingerprint}
主线:{main_axis}　核心循环:{core_loop}
天赋:{innate}　高低配分界:{threshold}

如果把我的命局当成一个系统:
1. 它最自然的运行模式是什么?(输入什么、加工什么、输出什么、靠什么回血)
2. 它最怕什么环境?说明失效机制,而不是"不适合"三个字。
3. 它最适合什么类型的生活结构?(时间结构、协作密度、反馈周期、收入节奏)
4. 它更适合稳定型人生,还是高变量人生?给出理由与前提条件。
5. 给我一份"环境筛选清单":在接受一份工作、一个合作、一次搬迁前,我应该先问自己的 5 个判断题。每题都要能用是/否回答。

以上主线、循环、天赋、分界是前面章节已确定的结论,不是背景资料:运行模式要解释这个循环如何转起来,失效环境要对应循环的损耗段与防御能力的触发条件,生活结构与稳定判断要落在天赋能力实际能兑现的形态上。不要重新推导结构,也不要与这些结论矛盾。

输出 JSON:
{{
  "operating_mode": {{ "input": "", "processing": "", "output": "", "recovery": "" }},
  "failure_environments": [{{ "env": "", "mechanism": "" }}],
  "ideal_life_structure": {{ "time": "", "collaboration": "", "feedback_cycle": "", "income_rhythm": "" }},
  "stability_vs_volatility": {{ "verdict": "", "reason": "", "precondition": "" }},
  "environment_checklist": []
}}


从格盘条款（收到 chart 且 useful_god_candidates 是空列表时适用——从格/专旺盘）：
- 本模块必须在正文诚实声明一次「本盘不入常格，引擎不下喜忌结论」
- 之后的分析只作结构观察（这个结构如何运转），不得出现「喜 / 宜 / 忌 / 适合 / 补」类推荐措辞
- 不得自行推断喜用——引擎没下的结论，不得替它下
""" + _V1_LENGTH_HINT_LONG

# M4 · 健康续航系统(付费,需 age + current_concern 用户输入)
M4_HEALTH_TEMPLATE = _V1_SYSTEM_PROMPT + """

===== 模块 M4:健康续航系统 =====

{chart}

结构:{structure_fingerprint}
天赋:{innate}　年龄:{age}　当前最困扰:{current_concern}

你是我的健康与能量教练。请基于命局强弱与五行偏性,输出:

1) 我的"电池类型"(爆发 / 爬坡 / 波动)及依据,说明我的能量补充与耗尽规律
2) 我最容易失衡的 3 个身体系统(睡眠 / 炎症 / 消化 / 焦虑等,恰好 3 个,不多不少)+ 各自的触发条件(触发条件要写成具体情境,比如"连续三天以上高强度对外沟通")
3) 我最有效的 3 个恢复杠杆——最省力但见效快的,按性价比排序
4) 一份 7 天复位方案 + 一份可长期每周执行的维护方案

天赋条目中 energy=gain 的项是你的天然回血活动,恢复杠杆优先从这里出发;防御能力条目对应的是长期消耗,它指向的身体系统在失衡风险里重点展开。

严格约束:
- 你不是医生。不诊断疾病、不命名病症、不涉及任何药物、补剂或剂量。
- 只使用作息、节律、强度管理、恢复方式层面的语言。
- 若用户描述的是持续或加重的身体症状,在 medical_note 中明确建议就医,并且不要给出替代方案。
- 五行与身体系统的对应只是传统框架下的类比,不要写成生理学事实。

输出 JSON:
{{
  "battery_type": {{ "type": "", "evidence": "", "charge_pattern": "", "drain_pattern": "" }},
  "imbalance_risks": [{{ "system": "", "trigger": "", "early_sign": "" }}],
  "recovery_levers": [{{ "action": "", "why_it_works_for_you": "", "cost": "low|mid" }}],
  "reset_7day": [{{ "day": 1, "focus": "", "action": "" }}],
  "weekly_maintenance": [],
  "medical_note": ""
}}


从格盘条款（收到 chart 且 useful_god_candidates 是空列表时适用——从格/专旺盘）：
- 本模块必须在正文诚实声明一次「本盘不入常格，引擎不下喜忌结论」
- 之后的分析只作结构观察（这个结构如何运转），不得出现「喜 / 宜 / 忌 / 适合 / 补」类推荐措辞
- 不得自行推断喜用——引擎没下的结论，不得替它下
"""

# M5 · 财富结构(付费,需 assets_summary + preference 用户输入)
M5_WEALTH_TEMPLATE = _V1_SYSTEM_PROMPT + """

===== 模块 M5:财富结构 =====

{chart}

结构:{structure_fingerprint}
天赋:{innate}　生活结构:{ideal_life_structure}
当前资产/收入概况:{assets_summary}　我的偏好:{preference}

请用十神结构给我做财富系统分析:

1) 我更适合哪种收入形态?对【工资 / 项目 / 咨询 / 投资 / 股权 / 内容】六项全部排序(一项不落),每一项都要解释它和我结构的匹配或冲突在哪里,而不只是给结论。
2) 我的漏财点在哪里(合作 / 人情 / 冲动 / 风险暴露)?每个漏财点配一条规则化止损,写成 if-then 形式,能直接执行。
3) 我的财富增长最优策略:保守 / 平衡 / 进攻各给一套,说明各自的适用前提。
4) 给我 3 个可落地的"资产化产品 / 服务"点子。硬性要求:必须同时匹配我的天赋能力和我的生活结构,并注明每个点子的启动成本、我最可能卡住的环节。

严格约束:
- 不推荐任何具体股票、基金、币种、平台或标的
- 不预测市场涨跌,不给收益率、回报周期或金额承诺
- 只讨论"收入形态与个人结构的匹配度",这是自我认知,不是投资建议
- 涉及重大财务决策时,在 disclaimer 中说明应咨询持牌专业人士

输出 JSON:
{{
  "income_forms": [{{ "form": "", "rank": 1, "fit": "", "friction": "", "evidence": "" }}],
  "leaks": [{{ "type": "", "how_it_shows": "", "rule": "如果……就……" }}],
  "strategies": {{ "conservative": {{}}, "balanced": {{}}, "aggressive": {{}} }},
  "asset_ideas": [{{ "idea": "", "uses_talent": "", "fits_life_structure": "", "startup_cost": "", "likely_blocker": "" }}],
  "disclaimer": ""
}}


从格盘条款（收到 chart 且 useful_god_candidates 是空列表时适用——从格/专旺盘）：
- 本模块必须在正文诚实声明一次「本盘不入常格，引擎不下喜忌结论」
- 之后的分析只作结构观察（这个结构如何运转），不得出现「喜 / 宜 / 忌 / 适合 / 补」类推荐措辞
- 不得自行推断喜用——引擎没下的结论，不得替它下
""" + _V1_LENGTH_HINT_LONG

# M6 · 结构动力学(付费,高阶,需 M1+M2 输出注入)
M6_DYNAMICS_TEMPLATE = _V1_SYSTEM_PROMPT + """

===== 模块 M6:结构动力学(高阶版) =====

{chart}

结构:{structure_fingerprint}　循环:{core_loop}
天赋:{innate}　防御:{defensive}　高低配分界:{threshold}

请用"结构动力学"的方式解释我的命局:

- 我的命局能量循环路径是什么?画出完整链路,标出增益段与损耗段
- 我的优势杠杆在哪里?(投入一分能撬动多少,为什么)
- 我的易损点在哪里?(在什么条件下这个结构会自我损耗,机制是什么)
- 我的升级路线是什么?分阶段,每阶段给出进入条件和完成标志

不要用比喻代替机制。每一段都要说清"什么导致什么"。

输出 JSON:
{{
  "energy_path": [{{ "stage": "", "gain_or_loss": "gain|loss", "mechanism": "" }}],
  "leverage": {{ "point": "", "input": "", "output": "", "why": "" }},
  "vulnerability": {{ "point": "", "condition": "", "mechanism": "", "self_check": "" }},
  "upgrade_path": [{{ "phase": "", "entry_condition": "", "work": "", "done_signal": "" }}]
}}


从格盘条款（收到 chart 且 useful_god_candidates 是空列表时适用——从格/专旺盘）：
- 本模块必须在正文诚实声明一次「本盘不入常格，引擎不下喜忌结论」
- 之后的分析只作结构观察（这个结构如何运转），不得出现「喜 / 宜 / 忌 / 适合 / 补」类推荐措辞
- 不得自行推断喜用——引擎没下的结论，不得替它下
"""

# M7 · 落地手册(付费,基于 M1-M6 结论的总结,不需要 chart)
M7_MANUAL_TEMPLATE = _V1_SYSTEM_PROMPT + """

===== 模块 M7:落地手册 =====

基于以上全部结论:
one_leverage: {one_leverage}
switch_actions: {switch_actions}
environment_checklist: {environment_checklist}
leverage(M6 杠杆点): {leverage}

请输出一份使用手册,不要复述前面的分析:
1. 我真正的杠杆是哪一项能力?用一句话说清楚,并说明为什么不是其他那几项。
2. 我该如何使用它?给出 3 个具体的使用场景,每个写清楚我该做什么动作。
3. 未来 90 天,如果只做一件事来放大这个杠杆,是什么?给出可验证的完成标志。
4. 什么情况下这份分析应该被推翻?(列出恰好 2 个反例信号,不多不少)

第 4 点必须认真写。它提醒用户:这是参考工具,不是判决书。

输出 JSON:
{{
  "true_leverage": {{}},
  "use_cases": [],
  "next_90_days": {{}},
  "falsification_signals": []
}}


从格盘条款（上游任一结论声明过「本盘不入常格」时适用——本模块不接盘面，只凭上游结论判断）：
- 沿用该声明：本模块也须在正文诚实声明一次「本盘不入常格，引擎不下喜忌结论」
- 之后的分析只作结构观察，不得出现「喜 / 宜 / 忌 / 适合 / 补」类推荐措辞
- 不得自行推断喜用——引擎没下的结论，不得替它下
""" + _V1_LENGTH_HINT_LONG

# 注:v1 模板里 JSON schema 的大括号全部用 {{ }} 转义,str.format_map 会
# 自动还原为单花括号。占位符({chart}/{structure_fingerprint} 等)走老路径,
# render_prompt 不需要分流,_StrictFormatDict 已覆盖缺失守卫。

# ---------- 模板注册表 ----------

# 合盘 module 全集(alias + M4 拆分):render_prompt 的 name_* setdefault 兜底
# 与 api/interpret.py 的合盘后置处理(A/B 替换 + 干支观测)共用此单一事实源,
# 防两处字面量漂移(新增合盘变体时只改这里)。
COMPATIBILITY_MODULES: frozenset[str] = frozenset({
    "compatibility", "compatibility_free", "compatibility_paid",
})

# Slice 1 i18n 改造:_TEMPLATES → _LEGACY_TEMPLATES;T1a(2026-09-22)现役 10 模块
# (M0-M7 + compatibility_free/paid)已 byte-identical 迁移到外部 Markdown 文件
# (prompts/zh/{module}_v{version}.md,sha256 前后相等见迁移 commit)。
# 此 dict 只剩 alias 4 个(bazi_deep×3 + compatibility,向后兼容老 App,
# 是否文件化等用户确认老版本下线)。
# _load_template 加载失败时,中文 fallback 到此 dict;英文显式抛错(避免英文 prompt 误用中文)。
# 注:M0-M7 / compatibility_free/paid 的模板常量保留定义——tests 以常量为
# 内容断言锚点(篇幅约束等),且与文件 byte-identical(tests 断言)。
_LEGACY_TEMPLATES: dict[str, str] = {
    "bazi_deep": BAZI_DEEP_TEMPLATE,
    "bazi_deep_free": BAZI_DEEP_FREE_TEMPLATE,
    "bazi_deep_paid": BAZI_DEEP_PAID_TEMPLATE,
    "compatibility": COMPATIBILITY_TEMPLATE,
}

# 各 module 必填字段清单(渲染前 validate_context 逐项检查)
# 注:bazi_deep / bazi_deep_free / bazi_deep_paid 共用同一份字段清单(共享 header)
_BAZI_DEEP_REQUIRED_FIELDS = [
    "gender", "city", "true_solar_time",
    "year_gan", "year_zhi", "year_gan_element", "year_zhi_element",
    "year_shishen_gan", "year_hide_gan",
    "month_gan", "month_zhi", "month_gan_element", "month_zhi_element",
    "month_shishen_gan", "month_hide_gan",
    "day_gan", "day_zhi", "day_gan_element", "day_shishen_zhi", "day_hide_gan",
    "hour_gan", "hour_zhi", "hour_gan_element", "hour_zhi_element",
    "hour_shishen_gan", "hour_hide_gan",
    "year_nayin", "month_nayin", "day_nayin", "hour_nayin",
    "ming_gong", "ming_gong_nayin",
    "shensha_list", "element_balance",
    "day_master_strength",
    "favorable_elements", "unfavorable_elements",
    "tiaoshou_applied",
    "current_luck_pillar", "current_year_pillar",
]

# 注:compatibility / compatibility_free / compatibility_paid 共用同一份字段清单(共享 header)
_COMPATIBILITY_REQUIRED_FIELDS = [
    "context_label",
    "gender_a", "city_a", "birth_a", "day_master_a",
    "day_master_strength_a", "favorable_a",
    "year_a", "month_a", "day_a", "hour_a", "element_balance_a",
    "gender_b", "city_b", "birth_b", "day_master_b",
    "day_master_strength_b", "favorable_b",
    "year_b", "month_b", "day_b", "hour_b", "element_balance_b",
    "five_elements_assessment", "day_master_relation",
    "zodiac_match", "branch_harmony",
    "synced_fortune_table",
]

# 每日运势盘面字段清单(daily_fortune 与 daily_ask 共用,S4b 2026-10-25)
_DAILY_FORTUNE_REQUIRED_FIELDS = [
    "day_master", "day_master_element", "day_master_strength",
    "favorable_elements", "unfavorable_elements",
    "date", "lunar_date",
    "day_pillar", "day_stem", "day_stem_element",
    "day_branch", "day_branch_element",
    "day_relation", "day_chong",
    "hour_pillars_with_relations",
    "huangli_yi", "huangli_ji",
]

# 时辰未知降级按 context 分字段集(S09,docs/时辰未知-slices/S09):
# - 降级可用集 = REQUIRED_FIELDS["daily_fortune"] 去掉下面 3 个喜忌类/时柱类字段
#   (日柱×流日叙事只需 day_master / day_pillar / day_relation 等日柱轴心字段)
# - day_master_strength == "unknown_hour"(S01 引擎输出)时,validate_context
#   对这 3 个字段免检——放宽集与降级模板 daily_fortune_unknown_hour 的占位符
#   严格一致(校验放宽的字段恰好是降级模板不引用的字段,不会出现「校验通过
#   但渲染 KeyError」的断链)
# - REQUIRED_FIELDS 注册表本身保持 known-hour 全集不变:check_prompt_sync 以此
#   校验三边 builder 覆盖 known-hour 契约(iOS S05 builder 对缺柱发占位,键全量)
_DAILY_FORTUNE_KNOWN_HOUR_ONLY_FIELDS: tuple[str, ...] = (
    "favorable_elements", "unfavorable_elements", "hour_pillars_with_relations",
)

REQUIRED_FIELDS: dict[str, list[str]] = {
    "bazi_deep": _BAZI_DEEP_REQUIRED_FIELDS,
    "bazi_deep_free": _BAZI_DEEP_REQUIRED_FIELDS,
    "bazi_deep_paid": _BAZI_DEEP_REQUIRED_FIELDS,
    "compatibility": _COMPATIBILITY_REQUIRED_FIELDS,
    "compatibility_free": _COMPATIBILITY_REQUIRED_FIELDS,
    "compatibility_paid": _COMPATIBILITY_REQUIRED_FIELDS,
    "daily_fortune": _DAILY_FORTUNE_REQUIRED_FIELDS,
    # daily_ask(S4b 2026-10-25)与 daily_fortune 共用同一份盘面字段清单
    # (同引用同一 list 对象,永不分叉);ask 专属字段(daily_interpretation /
    # ask_conversation / user_question / ask_mode_note)是**服务端注入**的
    # 渲染负载,不进本清单——iOS builder 不产这些键,进清单会让
    # check_prompt_sync 误报 FAIL。端点对 ask 专属字段另行显式校验。
    "daily_ask": _DAILY_FORTUNE_REQUIRED_FIELDS,
    # v1 prompt 系统(Stage 5):链式注入字段都是 JSON 字符串(标量 str),
    # 由客户端从上一级 M 的 JSON 输出里取出后塞进 context。
    # chart = json.dumps(snapshot_dict, ensure_ascii=False, indent=2)
    "m0_structure": ["chart"],
    "m1_talent": ["chart", "structure_fingerprint", "main_axis", "core_loop"],
    # v3(2026-10-10 L1 加粗链条)起 m2/m3/m4 的注入集加厚;iOS 镜像 =
    # ModuleID.requiredChainFields(tools/check_prompt_sync.py ③ 锁相等),
    # interpret.py _V1_SOURCE_WALK_DEPS(translate 走查层序)同步。
    # 兼容性:走查按行自身版本重渲染上游旧 v2 行时,context 恒为超集
    # (旧模板 format_map 忽略多余键),渲染字节不变 → 存量链不因字段集
    # 变化而 409;旧 App 发 v2 形态请求会 422 缺字段,需跟版(发版前无
    # 生产用户,可接受)。
    "m2_high_low": ["chart", "structure_fingerprint", "core_loop",
                     "innate", "defensive"],
    "m3_system": ["chart", "structure_fingerprint", "main_axis",
                   "core_loop", "innate", "threshold"],
    "m4_health": ["chart", "structure_fingerprint", "innate",
                   "age", "current_concern"],
    "m5_wealth": [
        "chart", "structure_fingerprint", "innate", "ideal_life_structure",
        "assets_summary", "preference",
    ],
    "m6_dynamics": [
        "chart", "structure_fingerprint", "core_loop",
        "innate", "defensive", "threshold",
    ],
    # M7 不传 chart:基于 M1-M6 结论的总结,不再读盘
    "m7_manual": [
        "one_leverage", "switch_actions",
        "environment_checklist", "leverage",
    ],
}


# ---------- v1 链式字段规范化(2026-10-07 翻译防伪;2026-10-08 外评 #9 收口进本层) ----------

# 链式字段 → 产出模块(镜像 iOS DeepAnalysisViewModel.extractChainFields 的
# switch 分支与本文件各模板「产 X 供 Y 链式注入」注释)。只登记被下游
# REQUIRED_FIELDS 消费的字段(M1 的 trained 无人消费,不进表)。
V1_CHAIN_PRODUCER: dict[str, str] = {
    "structure_fingerprint": "m0_structure",
    "main_axis": "m0_structure",
    "core_loop": "m0_structure",
    "innate": "m1_talent",
    "defensive": "m1_talent",
    "one_leverage": "m1_talent",
    "threshold": "m2_high_low",
    "switch_actions": "m2_high_low",
    "ideal_life_structure": "m3_system",
    "environment_checklist": "m3_system",
    "leverage": "m6_dynamics",
}


def canonicalize_v1_chain_fields(module: str, context: dict) -> dict:
    """v1 模块 context 的链式字段规范化(dict/list → canonical JSON)。

    非合法 JSON 的链式字段值原样保留(渲染层照常嵌入;其源键将无法重建,
    翻译防伪自然拒绝——宽松生成、严格翻译)。非 v1 模块原样返回。
    规范化是幂等的:canonical 形态再规范化不变。

    2026-10-08 从 app/api/interpret.py 移入本层:prompt_hash 的单一决定点
    是 render_prompt,规范化只做在 API 层时,evalkit/spike 等直调
    render_prompt 的调用方渲染出的 prompt 与线上字节不一致(链字段以
    各自的序列化形态直入模板),prompt 回归守护栏覆盖不到线上真实形态
    ——收口进渲染层后所有调用方自动对齐。
    """
    if module not in V1_MODULES:
        return context
    canonical = dict(context)
    for name in V1_CHAIN_PRODUCER:
        value = canonical.get(name)
        if not isinstance(value, str):
            continue
        try:
            parsed = json.loads(value)
        except (json.JSONDecodeError, RecursionError):
            # RecursionError:深嵌套值(≤4096 字符即可超解析递归上限)按
            # 「不可解析」同款处理——API 层本函数先于 validate_context 执行,
            # 不捕获会让滥用负载打出 500,绕过 validate_context 的
            # RecursionError→422 加固(2026-10-07 同日收口,勿回退)。
            continue
        if isinstance(parsed, (dict, list)):
            canonical[name] = json.dumps(
                parsed, sort_keys=True, ensure_ascii=False,
                separators=(",", ":"))
    return canonical


class _StrictFormatDict(dict):
    """str.format_map 的字典:缺失 key 时抛清晰 KeyError(不静默填空)。"""

    def __missing__(self, key: str) -> str:  # type: ignore[override]
        raise KeyError(f"prompt 模板占位符 {{{key}}} 在 context 中缺失")


# context 字段长度上限(2026-10-07 滥用收口):context 完全客户端提交,
# 无上限 = 10KB 注入文本照单全收(PoC 实证)+ prompt 膨胀 DoS 面。
# 分档:默认 4096;结构化大字段单独放宽(合法值量级 + 余量)。
_FIELD_CHAR_LIMITS: dict[str, int] = {
    "chart": 65536,                    # v1 完整命盘 JSON(嵌套结构,~10-20 倍余量)
    "synced_fortune_table": 16384,     # 3 行流年同步
    "hour_pillars_with_relations": 16384,  # 12 时辰条
    "shensha_list": 8192,              # ≤20 条神煞
    # daily_ask 专属字段(S4b 2026-10-25;服务端注入,validate_context 的
    # 「额外 key 全量扫描」按此上限拦超长负载)
    "user_question": 200,              # 一条提问,8-16 字候选口径 + 手打余量
    "daily_interpretation": 4096,      # 今日解读五段(v6 JSON 原文或确定性降级文本)
    # 最近几轮问答(端点 _build_conversation 截断后注入):档 = 注入窗最坏值
    # ——末 6 轮 × (2000 字/轮 + 2 字角色前缀) + 5 换行 = 12017,取整 12KB。
    # 低于此值(曾为 8192)会让「完全遵守 history 契约(≤20 轮 × ≤2000 字)」
    # 的客户端在 6 条长轮处撞 422——输入契约与长度档自相矛盾(2026-10-26
    # S4b 大 review 修正;改 _INJECT_TURNS / 轮文本上限须同步重推此值)
    "ask_conversation": 12288,
    "ask_mode_note": 300,              # 首问/重复问指令(端点拼装)
}
_DEFAULT_FIELD_CHAR_LIMIT = 4096
# context 总量上限(含未注册的额外 key:防垃圾键绕过单字段档)
_CONTEXT_TOTAL_CHAR_LIMIT = 131072


def validate_context(module: str, context: dict) -> None:
    """渲染前显式校验必填字段 + 值类型 + 字段长度上限。

    Args:
        module: 注册到 REQUIRED_FIELDS 的任一 module(老 8 + v1 8)
        context: prompt 渲染负载

    Raises:
        InvalidInputError(422): 缺字段或值类型非法(非标量)或超长,
            message 含详情
        ValueError: module 未注册(代码 bug,非用户错误)

    daily_fortune / daily_ask 特例(S09,daily_ask S4b 起共用):
    context.day_master_strength == "unknown_hour" 时喜忌类/时柱类字段
    免检(两模板均不引用;见 _DAILY_FORTUNE_KNOWN_HOUR_ONLY_FIELDS)。
    """
    if module not in REQUIRED_FIELDS:
        raise ValueError(f"未知 module: {module}(代码 bug,需注册到 REQUIRED_FIELDS)")
    required = REQUIRED_FIELDS[module]
    # S09 时辰未知降级:unknown_hour context 不再要求喜忌类/时柱类字段
    # (降级模板无这些占位符;iOS S05 对缺柱发占位,字段在也不会被渲染引用)。
    # daily_ask(S4b)共用同款放宽:模板只引用放宽集内字段,unknown_hour 盘
    # 同一模板可渲染。
    if (module in ("daily_fortune", "daily_ask")
            and context.get("day_master_strength") == "unknown_hour"):
        required = [f for f in required
                    if f not in _DAILY_FORTUNE_KNOWN_HOUR_ONLY_FIELDS]
    missing = [f for f in required if f not in context]
    if missing:
        raise InvalidInputError(
            f"prompt 渲染缺字段:{missing}(module={module})")
    # 值类型校验:str.format_map 会对非字符串值调 str(),dict/list 会污染 prompt
    # (如 ["a","b"] → "['a', 'b']")。只允许标量类型。
    for field in required:
        value = context[field]
        if not isinstance(value, (str, int, float, bool)):
            raise InvalidInputError(
                f"prompt 渲染字段 {field} 类型非法:{type(value).__name__},"
                f"期望 str/int/float/bool(module={module})")
    # 长度上限(2026-10-07):必填 + 额外 key 全量扫描(额外 key 虽不进
    # prompt,仍占请求体与内存;总量档兜底)。非字符串值(list/dict 等额外
    # key)按 JSON 序列化长度计入总量——否则可塞几 MB 嵌套垃圾字段绕过
    # 总量档(2026-10-07 review)。
    total = 0
    for field, value in context.items():
        if isinstance(value, str):
            total += len(value)
            limit = _FIELD_CHAR_LIMITS.get(field, _DEFAULT_FIELD_CHAR_LIMIT)
            if len(value) > limit:
                raise InvalidInputError(
                    f"context 字段 {field} 长度 {len(value)} 超上限 {limit}"
                    f"(module={module};疑似注入/滥用负载)")
        elif isinstance(value, (list, dict)):
            try:
                total += len(json.dumps(value, ensure_ascii=False))
            except RecursionError:
                # 嵌套过深:json.dumps 触 Python 递归上限,量长度必然再递归;
                # 直接判 422(恶意/滥用负载),不回 500(2026-10-07 double review)。
                raise InvalidInputError(
                    f"context 字段 {field} 嵌套过深(module={module};"
                    f"疑似注入/滥用负载)")
            except (TypeError, ValueError):
                # 不可序列化值按 str 长度计(请求体 JSON 通常到不了这里)
                total += len(str(value))
        else:
            total += len(str(value))
    if total > _CONTEXT_TOTAL_CHAR_LIMIT:
        raise InvalidInputError(
            f"context 总长度 {total} 超上限 {_CONTEXT_TOTAL_CHAR_LIMIT}"
            f"(module={module})")


@lru_cache(maxsize=None)
def _load_template(module: str, language: str, version: int) -> str:
    """加载模板并内存缓存。

    i18n 决策 4(方案 B):模板存外部 Markdown 文件,按 (module, language, version) 寻址。

    fallback 策略(严格区分 zh / 非 zh):
    - 优先读 prompts/{language}/{module}_v{version}.md
    - 中文(zh)文件不存在时,fallback 到 _LEGACY_TEMPLATES[module](T1a 后此表
      仅剩 alias 4 个:bazi_deep×3 + compatibility,向后兼容老 App),log warning
    - 非中文(如 en)文件不存在时,**显式抛 FileNotFoundError**(绝不静默 fallback
      到中文,避免英文 prompt 误用中文模板)

    Args:
        module: 7 module 之一
        language: "zh" / "en"(未来扩展)
        version: prompt_version 数字

    Returns:
        模板字符串(含 {xxx} 占位符,由 str.format_map 填充)

    Raises:
        FileNotFoundError: 模板文件缺失且无法 fallback
    """
    primary_path = PROMPTS_DIR / language / f"{module}_v{version}.md"
    if primary_path.exists():
        return primary_path.read_text(encoding="utf-8")

    # 文件不存在时的处理
    if language == "zh" and module in _LEGACY_TEMPLATES:
        # 中文 fallback 到硬编码常量(Slice 1 阶段过渡,等 Slice 2/3/4 迁移)
        logger.warning(
            "prompt 模板 module=%s v%s 缺 zh 文件版,fallback 到 _LEGACY_TEMPLATES"
            "(后续 slice 迁移到 prompts/zh/)",
            module, version,
        )
        return _LEGACY_TEMPLATES[module]

    # 非中文或缺中文硬编码 → 显式抛错(避免英文 prompt 误用中文)
    raise FileNotFoundError(
        f"prompt 模板缺失: module={module!r} language={language!r} version=v{version}"
        f"(需在 prompts/{language}/{module}_v{version}.md 补齐)"
    )


def render_prompt(
    module: str, context: dict, language: str = "zh",
    prompt_version: int | None = None,
) -> str:
    """渲染 prompt:先校验必填字段,按 language 加载模板,再 str.format_map 填充。

    prompt_version(可选):覆盖 PROMPT_VERSIONS[module] 的当前值,按**指定
    版本**取模板。翻译防伪的 v1 上游链重建用(interpret.py)——上游缓存行
    可能落在早于当前版本的键下,须按行自身存储的版本重渲染才能逐字复原其
    prompt_hash;默认 None = 当前版本(全部既有调用方行为不变)。

    bazi_deep 系列(alias / _free / _paid)命中 day_master_strength ==
    "special_pattern" 时追加从格诚实降级约束段(T1c 文件化:
    prompts/{language}/_special_pattern_suffix_v{version}.md,缺文件显式
    FileNotFoundError);
    命中 "unknown_hour"(时辰未知,S01 引擎输出)时对 alias / _free 追加
    时辰未知降级约束段(**zh/en 双常量按 language 选,均不 raise**,S06
    2026-09-01 修订)——付费 module 不加(iOS S07 付费墙已拦,无意义分支);
    daily_fortune 命中 "unknown_hour" 时**整体切换**到降级模板变体
    daily_fortune_unknown_hour_v{version}.md(S09:日柱×流日为轴,数据块
    无喜忌栏/12 时辰段——数据不进 prompt,不是靠指令压制;变体与主模板
    共用 PROMPT_VERSIONS["daily_fortune"] 版本号,缓存按 prompt_hash 分叉)。

    v1 prompt 系统(M0-M7)模板内含 JSON schema 大括号,已用 {{ }} 转义,
    format_map 会自动还原为单花括号;占位符({chart} / {structure_fingerprint}
    等)与老模板共用同一渲染路径,无需分流。

    Args:
        module: 注册到 PROMPT_VERSIONS 的任一 module(现役模板文件化于
            prompts/{language}/,alias 4 个 zh 走 _LEGACY_TEMPLATES fallback)
        context: prompt 渲染负载(必须含 REQUIRED_FIELDS[module] 所有字段)
        language: 目标语言代码(默认 "zh" 向后兼容;i18n 决策 9)

    Returns:
        完整 provider-neutral prompt 字符串(目标语言)

    Raises:
        FileNotFoundError: 目标 language 的模板文件缺失(且非 zh 能 fallback)
        InvalidInputError: context 缺字段或值类型非法
        ValueError: module 未注册
    """
    # v1 链式字段规范化收口(2026-10-08 外评 #9):render_prompt 是 prompt_hash
    # 的单一决定点,规范化若只留在 API 层,直调本函数的调用方(evalkit/spike/
    # 翻译防伪链重建)渲染出的 prompt 会与线上字节不一致。幂等,API 层
    # (_prepare_prompt_and_key)先规范化后校验的既有次序不变(长度校验看
    # canonical 形态),此处二次应用是无害 no-op;浅拷贝防污染调用方 dict。
    if module in V1_MODULES:
        context = canonicalize_v1_chain_fields(module, context)
    validate_context(module, context)
    # 合盘名字注入(2026-09-27 A/B 代号修复):name_a/name_b 是**可选扩展字段**,
    # 不进 REQUIRED_FIELDS——老 iOS context 不带名字,此处 setdefault 兜底 "A"/"B",
    # 保证 v4 模板的 {name_a}/{name_b} 占位符在老客户端请求下也能渲染
    # (不兜底 → _StrictFormatDict KeyError → 500,老 App 合盘解读全挂)。
    # check_prompt_sync 口径:REQUIRED 未变,iOS builder 新增的 name_* 属允许的
    # 扩展字段(WARN 不 FAIL)。浅拷贝防污染调用方 dict。
    if module in COMPATIBILITY_MODULES:
        context = dict(context)
        context.setdefault("name_a", "A")
        context.setdefault("name_b", "B")
    version = PROMPT_VERSIONS[module] if prompt_version is None else prompt_version
    # S09 时辰未知降级:daily_fortune 的 unknown_hour context 整体切降级模板变体
    # (日柱×流日十神关系为轴;喜忌栏/12 时辰段数据块不进 prompt)。
    # 变体不在 REQUIRED_FIELDS / _LEGACY_TEMPLATES 注册——它只是主 module 的
    # 另一个渲染面,共用主 module 的版本号与校验契约,缺文件显式抛
    # FileNotFoundError(zh 也无 fallback,变体只有文件这一种载体)。
    if (module == "daily_fortune"
            and context.get("day_master_strength") == "unknown_hour"):
        template = _load_template("daily_fortune_unknown_hour", language, version)
    else:
        template = _load_template(module, language, version)
    # str.format_map 用 _StrictFormatDict:即使 validate_context 漏了某个字段
    # (模板有占位符但 REQUIRED_FIELDS 没列),也会抛清晰 KeyError 而非静默填空
    rendered = template.format_map(_StrictFormatDict(context))

    # 从格诚实降级(bazi_deep 系列三个 module 共用同一份 suffix)。
    # T1c 文件化:prompts/{language}/_special_pattern_suffix_v{version}.md
    # (zh = 原 BAZI_DEEP_SPECIAL_PATTERN_SUFFIX byte-identical,en 新译)。
    # 原非 zh 显式 raise 移除——缺文件时 _load_template 自然 FileNotFoundError,
    # 错误显式传播不变;alias module 现无 en 主模板,非 zh 请求会先在主模板处 500,
    # suffix 的 en 文件为后续 alias 补 en / T3 zh-hant 预置。
    if (module in ("bazi_deep", "bazi_deep_free", "bazi_deep_paid")
            and context.get("day_master_strength") == "special_pattern"):
        rendered = rendered + _load_template(
            "_special_pattern_suffix", language, version)

    # 时辰未知诚实降级(S06):只挂免费面 module(alias + _free)。
    # bazi_deep_paid 不挂——无时辰用户在 iOS 付费墙即被拦(S07),
    # 到不了付费内容,付费模板不加无意义分支(slice 拍板)。
    # zh / zh-hant / en 多常量同机制渲染(S06 修订 2026-09-01;S2 加 zh-hant):
    # unknown_hour 是本功能刻意制造的常态,非中文**不得 raise**(与上方
    # special_pattern 的既有债有意不同——那是罕见命局的临时占位)。
    # _UNKNOWN_HOUR_SUFFIXES 显式映射:未来注册新语言时补常量,缺语言
    # KeyError 显式暴露,不静默回落英文。
    if (module in ("bazi_deep", "bazi_deep_free")
            and context.get("day_master_strength") == "unknown_hour"):
        try:
            suffix = _UNKNOWN_HOUR_SUFFIXES[language]
        except KeyError:
            raise KeyError(
                f"unknown_hour 降级 suffix 未注册语言 {language!r}"
                f"(需补 BAZI_DEEP_UNKNOWN_HOUR_SUFFIX_* 常量并登记"
                f"_UNKNOWN_HOUR_SUFFIXES,不静默回落其他语言)") from None
        rendered = rendered + suffix

    return rendered
