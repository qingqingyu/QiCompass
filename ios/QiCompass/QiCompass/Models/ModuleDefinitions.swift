import Foundation

/// v1 prompt 系统模块标识(Stage 7a 引入)。
///
/// 对齐 backend `app/models/interpret.py:Module` Literal 的 v1 部分
/// (m0_structure ~ m7_manual),以及 `app/config.py:MODULE_TEMPERATURES`。
///
/// 设计决策(2026-08-11 用户拍板):
/// - M0+M1 免费,M2-M7 付费
/// - M4/M5 按需模块,需要用户输入(age+concern / assets+preference)
/// - M0 是 fingerprint 产生者,M1-M7 链式注入 parent_fingerprint
///
/// 现有 InterpretState(单文本态)保留给合盘 / 每日运势继续用,
/// 本 enum 仅服务 v1 模块化路径(DeepAnalysisViewModel 的 moduleStates 字典)。
enum ModuleID: String, CaseIterable, Codable, Sendable {
    // BEGIN GENERATED (tools/gen_swift_contracts.py): ModuleID
    case m0 = "m0_structure"     // 免费:人生主线(rawValue 是 backend module ID,不随章名改)
    case m1 = "m1_talent"        // 免费:天赋本事
    case m2 = "m2_high_low"      // 付费:高配/低配
    case m3 = "m3_system"        // 付费:使用说明
    case m4 = "m4_health"        // 付费:精力曲线(需 age + current_concern)
    case m5 = "m5_wealth"        // 付费:生财之道(需 assets_summary + preference)
    case m6 = "m6_dynamics"      // 付费:升级路线
    case m7 = "m7_manual"        // 付费:落地手册
    // END GENERATED

    /// 显示名称(中文,产品命名层——2026-11-08 目录批起与 v1 模块标题有意分离,
    /// 契约对齐只走 rawValue/backend module ID;en 走 xcstrings 同 key)。
    /// 用于 ModuleCardView 的 header,格式 "M{N} · {标题}" 便于用户识别层级。
    var displayName: String {
        switch self {
        case .m0: return String(localized: "M0 · 人生主线")
        case .m1: return String(localized: "M1 · 天赋本事")
        case .m2: return String(localized: "M2 · 高配 vs 低配")
        case .m3: return String(localized: "M3 · 使用说明")
        case .m4: return String(localized: "M4 · 精力曲线")
        case .m5: return String(localized: "M5 · 生财之道")
        case .m6: return String(localized: "M6 · 升级路线")
        case .m7: return String(localized: "M7 · 落地手册")
        }
    }

    /// 章名(displayName 去「M{N} · 」前缀;目录行/付费墙清单/翻章条同口径,
    /// 2026-09-30 S4 收敛为单一实现)。
    var chapterName: String {
        let name = displayName
        guard let separator = name.range(of: "· ") else { return name }
        return String(name[separator.upperBound...])
    }

    /// 一句话副标题(S4 章名人话化,2026-09-30 BP 内容评审 R8/R12/R13:
    /// 系统分析术语 → 按各章实际产出说人话;en 走 xcstrings 同 key)。
    /// 目录行与 M4 / M5 填写页共用。英文 2026-12-26 收短到目录一行放得下。
    /// 2026-11-07 壹章副题改「你的盘是什么类型」(用户原话定稿,无问号沿
    /// 副题标点风格;与小节③问句构成进门-作答回声,见 docs/命书壹章标题推敲.md)。
    /// 2026-11-08 目录批(外部建议用户整批背书,docs/命书目录批改-2026-11-08.md):
    /// 章名去分析者后缀(结构/系统/动力学)→ 人生主线/使用说明/精力曲线/
    /// 生财之道/升级路线;肆章副题换「·」三段式(与贰统一)。
    /// 2026-11-10 叁章副题改「如有神助和倒霉透顶,差的不是运气」(用户原话
    /// 定稿;与五小节问句门头同批,见 docs/命书叁章标题推敲.md)。
    var subtitle: String {
        switch self {
        case .m0: return String(localized: "你的盘是什么类型")
        case .m1: return String(localized: "天生就会的 · 后天练出的 · 为自保养成、长期在消耗你的")
        // 付费墙首条卖点用同一句中文;英文目录要一行放得下,所以各用各的键
        case .m2: return String(localized: "deepanalysis.toc.m2Subtitle")
        case .m3: return String(localized: "最佳运行条件 · 容易失灵的时候 · 适合你的节奏")
        case .m4: return String(localized: "精力的起落规律，和最有效的恢复方式")
        case .m5: return String(localized: "适合你的赚钱方式，攒什么家底替你挣钱")
        case .m6: return String(localized: "能量怎么转、能量在哪儿使用最值得、往上走卡在哪、分几步走")
        case .m7: return String(localized: "最值得押注的一件事，和接下来 90 天的行动")
        }
    }

    /// 免费模块(对齐用户决策:M0+M1 免费)。
    /// 后端 PAID_MODULES 白名单不含 m0_structure / m1_talent,与本属性一致。
    var isFree: Bool {
        self == .m0 || self == .m1
    }

    /// 付费模块(M2-M7)。
    var isPaid: Bool {
        !isFree
    }

    /// 需要用户输入的按需模块(M4 / M5)。
    /// 决定 ModuleCardView 显示 "提供输入" CTA(.needsInput state)。
    var needsUserInput: Bool {
        self == .m4 || self == .m5
    }

    /// 链式调用契约:M1-M7 必填 parent_fingerprint,M0 自身不需要。
    /// 对齐 backend `app/models/interpret.py:CHAPTERS_WITH_UPSTREAM`。
    var requiresParentFingerprint: Bool {
        self != .m0
    }

    /// v1 §1 temperature 分级(对齐 backend `app/config.py:MODULE_TEMPERATURES`)。
    /// iOS 不直接用(后端 resolve_temperature 决定),保留作 metadata 与文档对齐。
    var temperature: Double {
        switch self {
        case .m0, .m1, .m2: return 0.3
        case .m3, .m4, .m5, .m6, .m7: return 0.6
        }
    }

    /// 链式调用依赖(本模块执行前必须成功的上游模块)。
    /// 对齐 backend/spikes/prompt_validation/run_v1_chain_spike.py 依赖图。
    /// M0 无依赖;M1 needs M0;M2 needs M0+M1;M3 needs M0;
    /// M4 needs M0(+用户输入);M5 needs M0+M1+M3(+用户输入);
    /// M6 needs M0+M1+M2;M7 needs M1+M2+M3+M6(注意不含 M0,M7 模板不读 chart)。
    var dependencies: [ModuleID] {
        switch self {
        case .m0: return []
        case .m1: return [.m0]
        case .m2: return [.m0, .m1]
        // v3(2026-10-10 L1 加粗链条):M3/M4 的 requiredChainFields 加厚,
        // 依赖图随之扩边(M3 消费 m1 的 innate + m2 的 threshold;M4 消费
        // m1 的 innate)。链一致守卫的切断范围(transitiveDependents)自动
        // 跟随本表;M4/M5 仍无人依赖,断链切断语义不变。
        case .m3: return [.m0, .m1, .m2]
        case .m4: return [.m0, .m1]
        case .m5: return [.m0, .m1, .m3]
        case .m6: return [.m0, .m1, .m2]
        case .m7: return [.m1, .m2, .m3, .m6]
        }
    }

    /// 传递依赖方闭包(直接/间接依赖本模块的全部模块;不含自身)。
    /// 链一致守卫的切断范围用(2026-10-08 十六轮 #1):上游 miss 只切断
    /// 真正依赖它的下游,而不是其后所有章——M4/M5 从未生成(用户没填输入)
    /// 不应切断任何章(依赖图上无模块依赖 M4/M5),否则 M5-M7 的本地缓存
    /// 行被误判不可回填,重启后白走网络重取、切语言时被当无原文重新生成。
    /// 全模块数量 8,BFS 短闭包,调用侧(`readAll` 循环)按模块一次计算,
    /// 无性能顾虑。
    var transitiveDependents: Set<ModuleID> {
        var result: Set<ModuleID> = []
        var queue = ModuleID.allCases.filter { $0.dependencies.contains(self) }
        while let next = queue.popLast() {
            guard !result.contains(next) else { continue }
            result.insert(next)
            queue.append(contentsOf: ModuleID.allCases.filter {
                $0.dependencies.contains(next) && !result.contains($0)
            })
        }
        return result
    }

    /// 本模块渲染 prompt 必带的**链式字段**(backend `REQUIRED_FIELDS` 减去
    /// chart / structure_fingerprint / M4/M5 用户输入——那三类由
    /// DeepAnalysisOrchestrator.runV1Module 直接组装)。
    ///
    /// 字段值 = 上游模块 JSON 输出的序列化字符串,VM 从 v1ChainFields 取出后
    /// 经 `runV1Module(chainFields:)` 注入 context。
    /// 2026-09-25 修复:此前这些字段提取后从未随请求发送,m1/m2/m5/m6/m7
    /// 真机必 422"prompt 渲染缺字段"(免费预览 M1 卡永远死卡)。
    ///
    /// 生成区:由 `tools/gen_swift_contracts.py` 从 backend `app/ai/prompts.py` REQUIRED_FIELDS
    /// 写回(改后端后跑脚本,`tools/check.py` 的 swift-contracts 项校验无 diff);case 行的
    /// 行尾注释按 case 保留,可手改。
    var requiredChainFields: [String] {
        switch self {
        // BEGIN GENERATED (tools/gen_swift_contracts.py): requiredChainFields
        case .m0: return []
        case .m1: return ["main_axis", "core_loop"]
        // v3(2026-10-10 L1 加粗链条)起 m2/m3/m4 注入集加厚,与 backend
        // REQUIRED_FIELDS + server_context._CHAPTER_UPSTREAMS 三处镜像,
        // check_prompt_sync ③ 锁相等。M3 是链上最薄一章(此前只有 40 字
        // fingerprint,与 M0-M2 割裂最重);M4 恢复杠杆对齐 energy=gain 天赋。
        case .m2: return ["core_loop", "innate", "defensive"]
        case .m3: return ["main_axis", "core_loop", "innate", "threshold"]
        case .m4: return ["innate"]
        case .m5: return ["innate", "ideal_life_structure"]
        case .m6: return ["core_loop", "innate", "defensive", "threshold"]
        case .m7: return ["one_leverage", "switch_actions", "environment_checklist", "leverage"]
        // END GENERATED
        }
    }
}
