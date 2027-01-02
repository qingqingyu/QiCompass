import Foundation

// MARK: - 章节正文结构化模型(2026-09-02)
//
// 背景:v1 prompt 系统 M0-M7 的后端契约=输出 JSON(链式注入载体:structure_fingerprint /
// main_axis 等字段要喂给下游模块),字段值本身是丰富中文长文(篇幅约束 150-300 字/字段)。
// 阅读页(盘面小景 ⑤)此前按纯散文直排 `.ok(text)`,JSON 原文裸奔。本模型把模块 JSON
// 规范化为节点树,供 ChapterContentView 排版;解析失败返回 nil,调用方退回散文排版
// 并记日志(错误显式传播:不静默丢章,也不吞解析异常)。
//
// 节点映射规则:
// - 顶层标量字符串          → 引言段(.lead,如 structure_fingerprint / one_leverage)
// - 对象(含非标量值)      → 小节(.section,递归),小节题走中文标签表
// - 对象(值全为标量)      → 键值组(.fields,保持 JSON 书写顺序)
// - 字符串数组              → 条目列(.bullets)
// - 对象数组                → 条目卡(.items,按 titleKeys 优先级取首字段作题)
// - evidence / medical_note / disclaimer → 小字注(「据 · 」/「注 · 」);
//   按章解析(module 非 nil)时 evidence 一律收进章末「据」折叠(2026-12-25,
//   见 foldingEvidence),正文里只剩 medical_note / disclaimer 两种注

/// 章节节点树(纯值类型,Equatable 供单测)。
enum ChapterNode: Equatable {
    /// 顶层标量字符串:章首引言。
    case lead(String)
    /// 小节:题 + 子节点(对象里混有结构值时降级为小节)。
    case section(String, [ChapterNode])
    /// 键值组:对象且值全标量;evidence 类字段标记 isNote 供小字排版。
    case fields([ChapterField])
    /// 条目列:字符串数组。
    case bullets([String])
    /// 条目卡:对象数组(每项 title 可空 + 键值组 + 条目列)。
    case items([ChapterItem])
    /// 顶层小字注(medical_note / disclaimer / 顶层 evidence):标签 + 正文。
    case note(label: String, text: String)
    /// 行内标签段(M0 专用,2026-10-12 S4-A):段首小标签 + 正文连排,
    /// 取代逐行 caption 键值行——8 个小标签连排像表单不像命书(E1)。
    case inlineLabel(label: String, text: String)
    /// 结论句(M0 v9 白话结论层专用,2026-10-14):每节第一层的白话结论,
    /// 不带任何标签、不缩进——宋体 .custom 不吃 weight(BaziFont.songti),
    /// 靠字号 + 浓墨与正文区分(样式经用户真机确认,plan S3-4)。
    case headline(String)
    /// 循环起止行(M0 专用):from/to 两个孤立标签行合成一行小字。
    case loopFromTo(from: String, to: String)
    /// 章末「据」折叠区:各小节的 evidence 收拢,默认收起(M0 起,2026-12-25
    /// 扩到 M1–M7)。
    case evidenceFold([ChapterNote])
    /// 十神分层表(M0 v9+ 主线节专用,2026-11-28 从「据」折叠里拆出;
    /// 2026-12-25 三栏改三行表,白话短释为主、十神名为辅):结论句之下、
    /// 展开段之上一眼扫完。仅当各层值全部识别为十神名时产出,否则照旧进据 fold。
    case layers([ChapterLayer])
}

/// 十神分层表的一行(主导 / 次要 / 潜伏)。
struct ChapterLayer: Equatable {
    /// 层名(已本地化:主导/次要/潜伏)。
    let role: String
    /// 模型输出的十神名(原样,已是用户语言;并列时多个)。
    let names: [String]
    /// 对应的稳定术语 id(BaziTerms zh 键),供释义查表;与 names 一一对应。
    let termKeys: [String]
    /// 是否标注了「并列最重」。
    let tied: Bool
}

/// 折叠区里的单条注(M0 evidence 收拢用)。
struct ChapterNote: Equatable {
    let label: String
    let text: String
}

/// 键值行(结构体而非元组:元组带标签不合成 Equatable,单测要断言全树)。
struct ChapterField: Equatable {
    /// 原始 schema key(按章组装时认字段用;标签是本地化后的字,不拿来判断)。
    let key: String
    let label: String
    let value: String
    let isNote: Bool
}

/// 对象数组里的单个条目卡。
struct ChapterItem: Equatable {
    /// 条目题(按 titleKeys 优先级从对象字段提取;无命中则为 nil)。
    let title: String?
    /// 题下直接写的正文(不带标签;M1 的 behavior,见 m1Node)。
    var prose: [String] = []
    let fields: [ChapterField]
    let bullets: [String]
}

/// 章节正文(解析产物)。
struct ChapterContent: Equatable {
    var nodes: [ChapterNode]

    /// 解析模块正文。非 JSON / 顶层非对象 / 非法 JSON → nil(调用方退回散文)。
    /// 容错:剥掉 LLM 违约附加的 ```json 围栏(prompt 已禁但防御)。
    static func parse(_ text: String) -> ChapterContent? {
        parse(text, for: nil)
    }

    /// 按模块解析(2026-10-12 S4-A):M0/M1 各自特化组装,M2-M6 共用问句
    /// 门头数组装配,其余模块走通用节点树。module 为 nil = 通用(中毒判读
    /// 等不关心排版)。特化章缺关键结构(老缓存/违约)→ 回落通用渲染,
    /// 不静默丢内容。M1–M7(含回落路径)的 evidence 再统一收进章末折叠。
    static func parse(_ text: String, for module: ModuleID?) -> ChapterContent? {
        guard let root = OrderedJSONParser.parse(OrderedJSONParser.stripCodeFences(text)) else { return nil }
        guard case .object(let pairs) = root else { return nil }
        let nodes: [ChapterNode]
        if module == .m0, let specialized = m0Nodes(from: pairs) {
            nodes = specialized
        } else if module == .m1, let specialized = m1Nodes(from: pairs) {
            nodes = specialized
        } else if (module == .m2 || module == .m3 || module == .m4 || module == .m5
                  || module == .m6),
                  let specialized = questionArrayNodes(from: pairs) {
            nodes = specialized
        } else if module == .m7, let specialized = m7Nodes(from: pairs) {
            nodes = specialized
        } else {
            nodes = pairs.compactMap { node(key: $0.0, value: $0.1) }
        }
        guard !nodes.isEmpty else { return nil }
        // M0 的据由各自组装收拢(节序、起止、驱动有固定顺序);module 为 nil
        // 的通用解析保持原样
        guard let module, module != .m0 else { return ChapterContent(nodes: nodes) }
        return ChapterContent(nodes: foldingEvidence(nodes))
    }

    // MARK: 章末「据」折叠(M1–M7,2026-12-25)

    /// 把散在各节的 evidence 抽出来,收成章末一个「据」折叠(M0 同款)。
    /// 每条注带上出处:条目卡用条目题,键值组用所在小节的短名词。
    /// 没有 evidence 的章原样返回。
    private static func foldingEvidence(_ nodes: [ChapterNode]) -> [ChapterNode] {
        var notes: [ChapterNote] = []
        let body = extractingEvidence(from: nodes, owner: label("evidence"), into: &notes)
        return notes.isEmpty ? body : body + [.evidenceFold(notes)]
    }

    private static func extractingEvidence(
        from nodes: [ChapterNode], owner: String, into notes: inout [ChapterNote]
    ) -> [ChapterNode] {
        var result: [ChapterNode] = []
        for node in nodes {
            switch node {
            case .section(let title, let children):
                let rest = extractingEvidence(
                    from: children, owner: shortLabel(forSectionTitle: title), into: &notes)
                if !rest.isEmpty { result.append(.section(title, rest)) }
            case .fields(let fields):
                let rest = extractingEvidence(from: fields, owner: owner, into: &notes)
                if !rest.isEmpty { result.append(.fields(rest)) }
            case .items(let items):
                result.append(.items(items.map { item in
                    ChapterItem(
                        title: item.title,
                        prose: item.prose,
                        fields: extractingEvidence(
                            from: item.fields, owner: item.title ?? owner, into: &notes),
                        bullets: item.bullets)
                }))
            case .note(let noteLabel, let text) where noteLabel == label("evidence"):
                if hasVisibleText(text) { notes.append(ChapterNote(label: owner, text: text)) }
            default:
                result.append(node)
            }
        }
        return result
    }

    private static func extractingEvidence(
        from fields: [ChapterField], owner: String, into notes: inout [ChapterNote]
    ) -> [ChapterField] {
        var rest: [ChapterField] = []
        for field in fields {
            if field.key == "evidence" {
                // 空白的据没有可显示的内容,不占一行
                if hasVisibleText(field.value) {
                    notes.append(ChapterNote(label: owner, text: field.value))
                }
            } else {
                rest.append(field)
            }
        }
        return rest
    }

    /// 小节门头 → 该节的短名词(据注的出处用:「高分低谷 · 印星通关」,不写整句
    /// 问句)。门头本就是短名词的节原样返回。
    private static func shortLabel(forSectionTitle title: String) -> String {
        guard let key = sectionQuestions.keys.first(where: { sectionTitle($0) == title }) else {
            return title
        }
        return label(key)
    }

    /// 引言/散文段落拆分(A′ 2026-10-21):按换行拆段,非空行各成一段,
    /// 空行忽略——`.lead` 文本可能含文内换行(M0 v11 leak 三段 / M1-M7
    /// 偶发换行的旧内容),结构化渲染与散文回退态共用本拆分,渲染层统一
    /// 段间距 16pt;正文自此不再有全角空格首行缩进,段与段靠间距分层。
    static func leadParagraphs(_ text: String) -> [String] {
        text.components(separatedBy: .newlines)
            .map { $0.trimmingCharacters(in: .whitespaces) }
            .filter { !$0.isEmpty }
    }

    /// 章内是否含结论层节点 `.headline`(A′ 2026-10-21):目前仅 M0 v9+
    /// 组装产出。含 → 阅读层级以结论句为主角(结论句占节标题的字号,小节题
    /// 降为句上短标签);v7/v8 老缓存无此节点 → 小节题自己就是节标题。
    /// 递归查找(headline 是小节子节点,不在顶层)。
    var containsHeadline: Bool {
        func has(_ nodes: [ChapterNode]) -> Bool {
            nodes.contains { node in
                switch node {
                case .headline: return true
                case .section(_, let children): return has(children)
                default: return false
                }
            }
        }
        return has(nodes)
    }

    /// 开篇结论句(M0 v9+:`main_axis.headline`,章首下面第一句大字)。
    ///
    /// 判定与阅读页把首节升为开篇**完全同一条**(2026-12-15 收口为单一实现,
    /// TASK-35 起付费墙的主线桥接也从这里取):首节的首个子节点是 `.headline`,
    /// 且章内确实含结论句。漏写 headline 的首节不算,照常小标渲染 → nil。
    /// 结论句去首尾空白后为空(TASK-38.8)也 → nil,
    /// 作第二道防线:付费墙不出「你的主线:」后面空着的桥接。
    var openingHeadline: String? {
        guard containsHeadline, case .section(_, let children)? = nodes.first,
              case .headline(let text)? = children.first,
              Self.hasVisibleText(text) else { return nil }
        return text
    }

    /// 去首尾空白后还有字。
    private static func hasVisibleText(_ text: String) -> Bool {
        !text.trimmingCharacters(in: .whitespacesAndNewlines).isEmpty
    }

    /// 结论句节点(TASK-38.8):`text` 去首尾空白后为空 → 不生成 `.headline` 节点,
    /// 留一条 warning(空字符串会渲染成一个空的大字结论,付费墙上是「你的主线:」
    /// 后面什么都没有);其余原样。`path` 只进日志(main_axis / core_loop / …)。
    private static func headlineNode(_ text: String, path: String) -> ChapterNode? {
        guard hasVisibleText(text) else {
            AppLogger.app.warning(
                "op=chapter.headlineBlank path=\(path, privacy: .public) — 空白结论句不生成 headline 节点")
            return nil
        }
        return .headline(text)
    }

    /// 结论句的显示文字(2026-12-25):「→」与后一个词之间换成不换行空格,折行时
    /// 箭头跟着下一步走,不会孤零零挂在行尾。只用于渲染,模型里的原文不变。
    static func headlineDisplayText(_ text: String) -> String {
        text.replacingOccurrences(of: "→ ", with: "→\u{00A0}")
    }

    /// 主导十神(M0 v9+ 十神分层表里层名为「主导」的那一行)。阅读页只在三层
    /// **全部**识别为十神名时才产出 `.layers`,这里同一规则:产不出 → nil
    /// (调用方不显示)。按 `role` 取而不是取第一栏——`dominant` 键缺失而次要 /
    /// 潜伏各自成行时表仍会产出,此时第一行是次要,不能当主导写进付费墙。
    /// 并列最重时 `names` 有多个,由调用方决定怎么连接。
    var dominantLayer: ChapterLayer? {
        let dominantRole = Self.label("dominant")
        for node in nodes {
            guard case .section(_, let children) = node else { continue }
            for child in children {
                if case .layers(let layers) = child {
                    return layers.first { $0.role == dominantRole }
                }
            }
        }
        return nil
    }

    /// 内容是否「像 JSON」:剥围栏 + 去首尾空白后以 `{` 或 `[` 开头。
    ///
    /// 阅读页散文退回前的最后防线(2026-10-01):parse 失败但内容呈 JSON 形态
    /// (如截断的半截 JSON)→ 调用方应显示显式「内容异常」态,而不是把 JSON
    /// 原文当散文排版(JSON 裸奔)。散文内容(老缓存 / LLM 散文输出)不受影响,
    /// 照常退回散文。
    static func looksLikeJSON(_ text: String) -> Bool {
        let stripped = OrderedJSONParser.stripCodeFences(text)
            .trimmingCharacters(in: .whitespacesAndNewlines)
        return stripped.hasPrefix("{") || stripped.hasPrefix("[")
    }

    // MARK: - 规范化

    // MARK: M0 特化组装(2026-10-12 S4-A,用户拍板方案 A)
    //
    // 通用键值行渲染把 M0 的 8 个小标签(主导/次要/潜伏/起点/终点/流向/
    // 驱动/损耗)排成表单样(plan E1);v7 起 dominant/secondary/latent 值
    // 已是带权重依据的完整长句,逐行 caption 更显割裂。特化:
    // - 三层与循环字段 → 段首行内标签连排(.inlineLabel)
    // - from/to 两行 → 一行小字(.loopFromTo)
    // - 四组 evidence → 章末「据」折叠区默认收起(.evidenceFold)
    // 组装用固定阅读序(不按 JSON 书写序):主线 → 核心循环 → 结构类型 →
    // 能力来源 → 运转概括 → 据。
    //
    // 2026-10-13 review 修复:特化原先只认固定几个键,模型多给的键 / 非对象
    // 形态的已知键(如 structure_type 退化为字符串)被静默丢弃——页面无
    // 显示也无日志。现改为:未成功消费的键一律走通用节点渲染(内容不丢),
    // 并把键路径记日志(schema 漂移信号不吞)。
    private static func m0Nodes(from pairs: [(String, JSONValue)]) -> [ChapterNode]? {
        func inline(
            _ key: String, _ obj: [(String, JSONValue)], consumed: inout Set<String>
        ) -> ChapterNode? {
            guard let s = m0String(obj, key) else { return nil }
            consumed.insert(key)
            return .inlineLabel(label: label(key), text: s)
        }

        guard let mainAxis = m0Object(pairs, "main_axis"),
              let coreLoop = m0Object(pairs, "core_loop") else { return nil }

        // v9 白话结论层(plan docs/命书M0白话结论层-plan.md S3):
        // main_axis.headline 存在 → 三层组装(结论/展开/据);v7/v8 老缓存
        // 无此键,照旧走下方组装,渲染逐字节不变(单测双向锁定)。
        if m0String(mainAxis, "headline") != nil {
            return m0V9Nodes(
                pairs: pairs, mainAxis: mainAxis, coreLoop: coreLoop)
        }

        var notes: [ChapterNote] = []
        var extras: [String] = []

        // 主线:三层行内标签段
        var mainConsumed: Set<String> = []
        var mainChildren: [ChapterNode] = [
            inline("dominant", mainAxis, consumed: &mainConsumed),
            inline("secondary", mainAxis, consumed: &mainConsumed),
            inline("latent", mainAxis, consumed: &mainConsumed),
        ].compactMap { $0 }
        // evidence 收集与 core_loop 同款无条件:退化输入(三层全非 string)
        // 下不静默丢 main_axis.evidence(与 core_loop 一致,见下)
        if let ev = m0String(mainAxis, "evidence") {
            mainConsumed.insert("evidence")
            notes.append(ChapterNote(label: label("main_axis"), text: ev))
        }
        mainChildren += leftoverNodes(
            from: mainAxis, skipping: mainConsumed,
            path: "main_axis", extras: &extras)

        // 核心循环:起止一行小字 + 流向/驱动/损耗行内标签段
        var loopConsumed: Set<String> = []
        var loopChildren: [ChapterNode] = []
        if let from = m0String(coreLoop, "from"), let to = m0String(coreLoop, "to") {
            loopConsumed.formUnion(["from", "to"])
            loopChildren.append(.loopFromTo(from: from, to: to))
        }
        loopChildren += [
            inline("flow", coreLoop, consumed: &loopConsumed),
            inline("driver", coreLoop, consumed: &loopConsumed),
            inline("leak", coreLoop, consumed: &loopConsumed),
        ].compactMap { $0 }
        if let ev = m0String(coreLoop, "evidence") {
            loopConsumed.insert("evidence")
            notes.append(ChapterNote(label: label("core_loop"), text: ev))
        }
        loopChildren += leftoverNodes(
            from: coreLoop, skipping: loopConsumed,
            path: "core_loop", extras: &extras)

        // 结构类型:名称行内标签 + 一句话作引言段
        var typeChildren: [ChapterNode] = []
        if let structureType = m0Object(pairs, "structure_type") {
            var typeConsumed: Set<String> = []
            var typeNodes: [ChapterNode?] = [
                inline("name", structureType, consumed: &typeConsumed),
            ]
            if let line = m0String(structureType, "one_line") {
                typeConsumed.insert("one_line")
                typeNodes.append(.lead(line))
            }
            typeChildren = typeNodes.compactMap { $0 } + leftoverNodes(
                from: structureType, skipping: typeConsumed,
                path: "structure_type", extras: &extras)
        }

        // 能力来源:text 作引言段(既有 2026-10-11 口径),据收拢
        var capabilityChildren: [ChapterNode] = []
        if let capability = m0Object(pairs, "capability_source") {
            var capConsumed: Set<String> = []
            if let text = m0String(capability, "text") {
                capConsumed.insert("text")
                capabilityChildren.append(.lead(text))
            }
            if let ev = m0String(capability, "evidence") {
                capConsumed.insert("evidence")
                notes.append(ChapterNote(label: label("capability_source"), text: ev))
            }
            capabilityChildren += leftoverNodes(
                from: capability, skipping: capConsumed,
                path: "capability_source", extras: &extras)
        }

        // 顶层:已知键按「成功消费」计;未消费(含非约定形态,如退化为
        // 字符串的 structure_type / 非字符串的 structure_fingerprint)
        // 走通用节点,不静默丢
        var topConsumed: Set<String> = ["main_axis", "core_loop"]
        if m0Object(pairs, "structure_type") != nil { topConsumed.insert("structure_type") }
        if m0Object(pairs, "capability_source") != nil { topConsumed.insert("capability_source") }
        var fingerprintLead: ChapterNode?
        if let fingerprint = m0String(pairs, "structure_fingerprint") {
            topConsumed.insert("structure_fingerprint")
            fingerprintLead = .lead(fingerprint)
        }
        let topExtras = leftoverNodes(
            from: pairs, skipping: topConsumed, path: "m0", extras: &extras)

        var nodes: [ChapterNode] = []
        if !mainChildren.isEmpty {
            nodes.append(.section(sectionTitle("main_axis"), mainChildren))
        }
        if !loopChildren.isEmpty {
            nodes.append(.section(sectionTitle("core_loop"), loopChildren))
        }
        if !typeChildren.isEmpty {
            nodes.append(.section(sectionTitle("structure_type"), typeChildren))
        }
        if !capabilityChildren.isEmpty {
            nodes.append(.section(sectionTitle("capability_source"), capabilityChildren))
        }
        nodes += topExtras
        if let fingerprintLead {
            nodes.append(fingerprintLead)
        }
        if !notes.isEmpty {
            nodes.append(.evidenceFold(notes))
        }
        if !extras.isEmpty {
            // OSLog 插值约束:privacy 参数须在单一字面量内,不可拼接
            AppLogger.app.info(
                "m0 chapter rendered \(extras.count) non-contract field(s) via generic nodes: \(extras.joined(separator: ","), privacy: .public)")
        }
        return nodes.isEmpty ? nil : nodes
    }

    // MARK: M0 v9 白话结论层组装(2026-10-14,plan S3)
    //
    // v9 起每题固定三层:白话结论(headline)/展开(散文 .lead)/据(章末折叠)。
    // 阅读序固定:主线(headline→body)→ 核心循环(headline→flow→leak,两段
    // 散文不带「流向/损耗」小标签)→ 结构类型(name 作结论无「名称 ·」标签
    // →one_line)→ 能力来源(headline→text)→ 章末「据」折叠(主线分层一行
    // →循环起止一行→驱动→各节 evidence)。
    // - dominant/secondary/latent 只写十神名 → 据 fold 首行「主导 X · 次要
    //   Y · 潜伏 Z」(标签复用现有 dot-key)
    // - D6:v9 不展示 structure_fingerprint(仍然产出,下游链式照常继承;
    //   键按已消费计,防经通用节点回流)
    // - v7 组装的兜底口径照搬:未消费键走通用节点 + extras 日志(不静默丢)
    /// M1 专属装配(2026-11-07,贰章命名层拍板):天赋/训练/防御三组条目卡与
    /// 唯一杠杆收进问句门头。此前 M1 走通用路径,数组直接成 .items 裸卡堆,
    /// 三分类只能靠字段形状猜(当时的标签:回血/训练来源/实际代价),labels 里四词无门可
    /// 上(S4 R12 三层引导句也因此从未命中过)。与 m0Nodes 同款纪律:四键
    /// 各自条件成节,未消费键走 leftoverNodes 不静默丢;四键一个节都不成 →
    /// 返回 nil 落回通用渲染(老缓存/违约形态)。
    private static func m1Nodes(from pairs: [(String, JSONValue)]) -> [ChapterNode]? {
        var extras: [String] = []
        var consumed: Set<String> = []
        var nodes: [ChapterNode] = []

        // 三分类:数组整体(对象条目卡/字符串条目列)入节;空数组算消费过
        // (空态不是错,不该再进 leftover 渲染一遍键名)。对象形态(违约)留给
        // leftover 走通用渲染——node() 对对象已自产同款问句门头,在此再包
        // 一层会双重门头,且通用路径计入 extras 日志(m0 同款纪律)。
        for key in ["innate", "trained", "defensive"] {
            guard let (_, value) = pairs.first(where: { $0.0 == key }) else { continue }
            if case .object = value { continue }
            if let child = node(key: key, value: value) {
                nodes.append(.section(sectionTitle(key), [m1Node(child, section: key)]))
                consumed.insert(key)
            } else if case .array = value {
                consumed.insert(key)
            }
        }

        // 唯一杠杆:一句话答案,配问句门头单独成节;非字符串形态留给 leftover
        if let (_, value) = pairs.first(where: { $0.0 == "one_leverage" }),
           case .string(let s) = value, !s.isEmpty {
            nodes.append(.section(sectionTitle("one_leverage"), [.lead(s)]))
            consumed.insert("one_leverage")
        }

        guard !nodes.isEmpty else { return nil }
        nodes += leftoverNodes(from: pairs, skipping: consumed, path: "m1", extras: &extras)
        if !extras.isEmpty {
            // OSLog 插值约束:privacy 参数须在单一字面量内,不可拼接
            AppLogger.app.info(
                "m1 chapter rendered \(extras.count) non-contract field(s) via generic nodes: \(extras.joined(separator: ","), privacy: .public)")
        }
        return nodes
    }

    /// M1 条目卡去表单味(2026-12-25,用户看对比图拍板):
    /// - behavior 就是这条能力的正文,「平时的样子」标签每条重复一遍 → 去标签,
    ///   直接写在条目题下
    /// - innate 的 energy 契约里恒为 gain,节下引导句已经说过「反而回血」→ 不再
    ///   每条重复;出现别的值(违约)是新信息,照常显示
    private static func m1Node(_ node: ChapterNode, section: String) -> ChapterNode {
        guard case .items(let items) = node else { return node }
        let gain = scalarText(key: "energy", value: .string("gain"))
        return .items(items.map { item in
            ChapterItem(
                title: item.title,
                prose: item.fields.filter { $0.key == "behavior" }.map(\.value),
                fields: item.fields.filter { field in
                    if field.key == "behavior" { return false }
                    return !(section == "innate" && field.key == "energy" && field.value == gain)
                },
                bullets: item.bullets)
        })
    }

    /// 问句门头数组装配(M2-M6 共用;2026-11-10 叁章拍板引入,2026-11-12
    /// 肆章复用并自 m2Nodes 改名,2026-11-19 伍章并入):对象节走通用构造器
    /// 已自动获得问句门头;字符串/
    /// 对象数组在通用路径渲染成裸 .bullets/.items 无门(M1 同款病)——本装配按
    /// 顶层 pairs 原序把「问题表内的数组」包进问句门头,其余键透传 node()。
    /// 一个问题数组都没有(非本章形态)→ 返回 nil 落回通用渲染。
    private static func questionArrayNodes(from pairs: [(String, JSONValue)]) -> [ChapterNode]? {
        var wrappedAny = false
        let nodes = pairs.compactMap { (key, value) -> ChapterNode? in
            if case .array = value, sectionQuestions[key] != nil,
               let child = node(key: key, value: value) {
                wrappedAny = true
                return .section(sectionTitle(key), [child])
            }
            return node(key: key, value: value)
        }
        return wrappedAny ? nodes : nil
    }

    /// M7 专属装配(2026-11-24 捌章拍板,docs/命书捌章标题推敲.md):行动第一,
    /// 两问结构。①true_leverage 对象节问句门,use_cases 条目卡并入其 children
    /// 尾部(门头被毙但内容不丢:杠杆的答案在前、实战场景随后);②next_90_days
    /// 对象节问句门;③falsification_signals **显式消费不渲染**——用户拍板
    /// 「这章节就不应该要」,这是记录在案的产品决策,不走 leftover 兜底(那是
    /// 防静默丢的通用纪律;backend 仍生成,真停产在 D 攒批)。双核心键全缺
    /// (非 M7 形态)→ 返 nil 落回通用渲染(退化输入不适用产品决策,照旧全量)。
    private static func m7Nodes(from pairs: [(String, JSONValue)]) -> [ChapterNode]? {
        var consumed: Set<String> = []
        var nodes: [ChapterNode] = []

        if let (_, leverageValue) = pairs.first(where: { $0.0 == "true_leverage" }),
           let leverageSection = node(key: "true_leverage", value: leverageValue),
           case .section(let title, var children) = leverageSection {
            consumed.insert("true_leverage")
            if let (_, casesValue) = pairs.first(where: { $0.0 == "use_cases" }) {
                consumed.insert("use_cases")
                if let casesNode = node(key: "use_cases", value: casesValue) {
                    children.append(casesNode)
                }
            }
            nodes.append(.section(title, children))
        }

        if let (_, daysValue) = pairs.first(where: { $0.0 == "next_90_days" }),
           let daysSection = node(key: "next_90_days", value: daysValue) {
            consumed.insert("next_90_days")
            nodes.append(daysSection)
        }

        // 推翻信号:显式消费,不渲染(拍板见函数头注释)
        if pairs.contains(where: { $0.0 == "falsification_signals" }) {
            consumed.insert("falsification_signals")
        }

        guard !nodes.isEmpty else { return nil }
        var extras: [String] = []
        nodes += leftoverNodes(from: pairs, skipping: consumed, path: "m7", extras: &extras)
        if !extras.isEmpty {
            // OSLog 插值约束:privacy 参数须在单一字面量内,不可拼接
            AppLogger.app.info(
                "m7 chapter rendered \(extras.count) non-contract field(s) via generic nodes: \(extras.joined(separator: ","), privacy: .public)")
        }
        return nodes
    }

    private static func m0V9Nodes(
        pairs: [(String, JSONValue)],
        mainAxis: [(String, JSONValue)],
        coreLoop: [(String, JSONValue)]
    ) -> [ChapterNode]? {
        var extras: [String] = []
        var evidenceNotes: [ChapterNote] = []

        // 主线:结论 + 展开;分层行进据 fold 首位
        var mainConsumed: Set<String> = []
        var mainChildren: [ChapterNode] = []
        var layerLine: ChapterNote?
        if let h = m0String(mainAxis, "headline") {
            // 有 headline 键就走 v9 的判定不在这里(见 m0Nodes);键在但内容空白 →
            // 只消费不生成节点(内容空白,没有可渲染的东西),见 headlineNode
            mainConsumed.insert("headline")
            if let node = headlineNode(h, path: "main_axis") { mainChildren.append(node) }
        }
        // 分层(2026-11-28 排版改版):全部识别为十神名 → 结论句之下的
        // 分层表(.layers),据 fold 不再重复;任一层不是纯十神名
        // (老缓存长句 / 违约形态)→ 照旧拼成据 fold 首行,内容不丢。
        var layerParts: [String] = []
        var parsedLayers: [ChapterLayer] = []
        var allLayersParsed = true
        for key in ["dominant", "secondary", "latent"] {
            if let s = m0String(mainAxis, key) {
                mainConsumed.insert(key)
                layerParts.append("\(label(key)) \(s)")
                if let layer = parseLayer(role: label(key), raw: s) {
                    parsedLayers.append(layer)
                } else {
                    allLayersParsed = false
                }
            }
        }
        if allLayersParsed, !parsedLayers.isEmpty {
            mainChildren.append(.layers(parsedLayers))
        } else if !layerParts.isEmpty {
            layerLine = ChapterNote(
                label: label("main_axis"),
                text: layerParts.joined(separator: " · "))
        }
        if let body = m0String(mainAxis, "body") {
            mainConsumed.insert("body")
            mainChildren.append(.lead(body))
        }
        if let ev = m0String(mainAxis, "evidence") {
            mainConsumed.insert("evidence")
            evidenceNotes.append(ChapterNote(label: label("main_axis"), text: ev))
        }
        mainChildren += leftoverNodes(
            from: mainAxis, skipping: mainConsumed,
            path: "main_axis", extras: &extras)

        // 核心循环:结论 + flow/leak 两段散文;起止/驱动进据 fold
        var loopConsumed: Set<String> = []
        var loopChildren: [ChapterNode] = []
        var loopLine: ChapterNote?
        var driverNote: ChapterNote?
        if let h = m0String(coreLoop, "headline") {
            loopConsumed.insert("headline")
            if let node = headlineNode(h, path: "core_loop") { loopChildren.append(node) }
        }
        for key in ["flow", "leak"] {
            if let s = m0String(coreLoop, key) {
                loopConsumed.insert(key)
                loopChildren.append(.lead(s))
            }
        }
        if let from = m0String(coreLoop, "from"), let to = m0String(coreLoop, "to") {
            loopConsumed.formUnion(["from", "to"])
            loopLine = ChapterNote(
                label: label("core_loop"),
                text: "\(label("from")) \(from)　\(label("to")) \(to)")
        }
        if let driver = m0String(coreLoop, "driver") {
            loopConsumed.insert("driver")
            driverNote = ChapterNote(label: label("driver"), text: driver)
        }
        if let ev = m0String(coreLoop, "evidence") {
            loopConsumed.insert("evidence")
            evidenceNotes.append(ChapterNote(label: label("core_loop"), text: ev))
        }
        loopChildren += leftoverNodes(
            from: coreLoop, skipping: loopConsumed,
            path: "core_loop", extras: &extras)

        // 结构类型:name 作结论(无「名称 ·」标签)→ one_line 展开
        var typeChildren: [ChapterNode] = []
        if let structureType = m0Object(pairs, "structure_type") {
            var typeConsumed: Set<String> = []
            if let name = m0String(structureType, "name") {
                typeConsumed.insert("name")
                if let node = headlineNode(name, path: "structure_type.name") {
                    typeChildren.append(node)
                }
            }
            if let line = m0String(structureType, "one_line") {
                typeConsumed.insert("one_line")
                typeChildren.append(.lead(line))
            }
            typeChildren += leftoverNodes(
                from: structureType, skipping: typeConsumed,
                path: "structure_type", extras: &extras)
        }

        // 能力来源:结论 + text 展开;evidence 进据 fold
        var capabilityChildren: [ChapterNode] = []
        if let capability = m0Object(pairs, "capability_source") {
            var capConsumed: Set<String> = []
            if let h = m0String(capability, "headline") {
                capConsumed.insert("headline")
                if let node = headlineNode(h, path: "capability_source") {
                    capabilityChildren.append(node)
                }
            }
            if let text = m0String(capability, "text") {
                capConsumed.insert("text")
                capabilityChildren.append(.lead(text))
            }
            if let ev = m0String(capability, "evidence") {
                capConsumed.insert("evidence")
                evidenceNotes.append(ChapterNote(label: label("capability_source"), text: ev))
            }
            capabilityChildren += leftoverNodes(
                from: capability, skipping: capConsumed,
                path: "capability_source", extras: &extras)
        }

        // 顶层:structure_fingerprint 按 D6 一律消费不展示(含非字符串形态,
        // 防 null/违约形态经通用节点回流或计入 extras);其余未消费键通用渲染
        var topConsumed: Set<String> = [
            "main_axis", "core_loop", "structure_fingerprint",
        ]
        if m0Object(pairs, "structure_type") != nil { topConsumed.insert("structure_type") }
        if m0Object(pairs, "capability_source") != nil { topConsumed.insert("capability_source") }
        let topExtras = leftoverNodes(
            from: pairs, skipping: topConsumed, path: "m0", extras: &extras)

        // 节名用短名词(2026-12-25):v9 每节已有白话结论句当标题,结论句上方只放
        // 一个短标签;整句问句留给没有结论句的章(sectionTitle)
        var nodes: [ChapterNode] = []
        if !mainChildren.isEmpty {
            nodes.append(.section(label("main_axis"), mainChildren))
        }
        if !loopChildren.isEmpty {
            nodes.append(.section(label("core_loop"), loopChildren))
        }
        if !typeChildren.isEmpty {
            nodes.append(.section(label("structure_type"), typeChildren))
        }
        if !capabilityChildren.isEmpty {
            nodes.append(.section(label("capability_source"), capabilityChildren))
        }
        nodes += topExtras
        // 据 fold 固定序:分层 → 起止 → 驱动 → 各节 evidence(plan S3-3)
        let notes = [layerLine, loopLine, driverNote].compactMap { $0 } + evidenceNotes
        if !notes.isEmpty {
            nodes.append(.evidenceFold(notes))
        }
        if !extras.isEmpty {
            // OSLog 插值约束:privacy 参数须在单一字面量内,不可拼接
            AppLogger.app.info(
                "m0 v9 chapter rendered \(extras.count) non-contract field(s) via generic nodes: \(extras.joined(separator: ","), privacy: .public)")
        }
        return nodes.isEmpty ? nil : nodes
    }

    /// 分层值解析:「七杀」/「七杀、劫财（并列最重）」/「Seven Killings, Rob
    /// Wealth (jointly heaviest)」→ ChapterLayer。去掉末尾括注(含「并列 /
    /// 並列 / jointly」即记为并列),按「、 , ，」切分,每个名字必须是
    /// BaziTerms 十神表里任一语言的写法;任一不识别 → nil(调用方回落据 fold)。
    static func parseLayer(role: String, raw: String) -> ChapterLayer? {
        var text = raw.trimmingCharacters(in: .whitespacesAndNewlines)
        var tied = false
        for (open, close) in [("（", "）"), ("(", ")")] where text.hasSuffix(close) {
            guard let openRange = text.range(of: open, options: .backwards) else { continue }
            let note = String(text[openRange.upperBound..<text.index(before: text.endIndex)])
            if note.contains("并列") || note.contains("並列")
                || note.lowercased().contains("jointly") || note.lowercased().contains("tied") {
                tied = true
            }
            text = String(text[..<openRange.lowerBound])
                .trimmingCharacters(in: .whitespacesAndNewlines)
            break
        }
        let names = text
            .components(separatedBy: CharacterSet(charactersIn: "、,，"))
            .map { $0.trimmingCharacters(in: .whitespacesAndNewlines) }
            .filter { !$0.isEmpty }
        guard !names.isEmpty else { return nil }
        var keys: [String] = []
        for name in names {
            guard let term = BaziTerms.tenGods.first(where: {
                $0.zh == name || $0.zhHant == name
                    || $0.en.caseInsensitiveCompare(name) == .orderedSame
            }) else { return nil }
            keys.append(term.zh)
        }
        return ChapterLayer(role: role, names: names, termKeys: keys, tied: tied)
    }

    /// m0 特化键取值:顶层对象(非对象形态返回 nil,交由通用渲染不丢内容)。
    private static func m0Object(
        _ pairs: [(String, JSONValue)], _ key: String
    ) -> [(String, JSONValue)]? {
        for (k, v) in pairs where k == key {
            if case .object(let inner) = v { return inner }
            return nil
        }
        return nil
    }

    // MARK: - 付费墙「据」行的取数(TASK-35;与渲染共用同一套解析,不另写 JSON 解析)

    /// M0 核心循环的起止(`core_loop.from` / `core_loop.to`,两个十神名,阅读页
    /// 「核心循环」那行小字的同一来源)。任一缺失 → nil(调用方不显示「据」行)。
    /// v9 起起止收进据 fold,不再单独成 `.loopFromTo` 节点,所以从原始对象取。
    static func coreLoopEnds(ofM0 text: String) -> (from: String, to: String)? {
        guard let root = OrderedJSONParser.parse(OrderedJSONParser.stripCodeFences(text)),
              case .object(let pairs) = root,
              let loop = m0Object(pairs, "core_loop"),
              let from = m0String(loop, "from"),
              let to = m0String(loop, "to") else { return nil }
        return (from, to)
    }

    /// M1 天赋与防御各自第一项的名字(`innate[0].name` / `defensive[0].name`,
    /// 两个列表的调用处由此知道「据」行写谁)。某一项取不到 → 该项为 nil。
    static func m1FirstNames(of text: String) -> (innate: String?, defensive: String?) {
        guard let root = OrderedJSONParser.parse(OrderedJSONParser.stripCodeFences(text)),
              case .object(let pairs) = root else { return (nil, nil) }
        func first(_ key: String) -> String? {
            for (k, v) in pairs where k == key {
                guard case .array(let items) = v, case .object(let fields)? = items.first,
                      let name = m0String(fields, "name") else { return nil }
                return name
            }
            return nil
        }
        return (first("innate"), first("defensive"))
    }

    /// m0 特化键取值:对象内字符串(非字符串形态返回 nil,交由通用渲染)。
    private static func m0String(
        _ obj: [(String, JSONValue)], _ key: String
    ) -> String? {
        for (k, v) in obj where k == key {
            if case .string(let s) = v { return s }
            return nil
        }
        return nil
    }

    /// 特化组装未消费的键 → 通用节点(内容不丢),键路径记入 extras 供日志。
    private static func leftoverNodes(
        from pairs: [(String, JSONValue)],
        skipping consumed: Set<String>,
        path: String,
        extras: inout [String]
    ) -> [ChapterNode] {
        pairs.compactMap { key, value in
            guard !consumed.contains(key) else { return nil }
            if case .null = value { return nil }
            // node() 对无内容值(全 null 数组)返回 nil:不计入 extras
            // (日志只记真正渲染了的键,防计数失真)
            guard let rendered = node(key: key, value: value) else { return nil }
            extras.append("\(path).\(key)")
            return rendered
        }
    }

    private static func node(key: String, value: JSONValue) -> ChapterNode? {
        switch value {
        case .string(let s):
            if Self.noteKeys.contains(key) {
                return .note(label: Self.label(key), text: s)
            }
            return .lead(s)
        case .number, .bool:
            // 顶层裸标量(理论上 schema 不出):按引言排版
            return .lead(Self.scalarText(key: key, value: value))
        case .null:
            return nil
        case .array(let values):
            return arrayNode(key: key, values: values)
        case .object(let pairs):
            // 对象一律成节(小节题是语义信息:主线/核心循环/电池类型…);
            // 值全标量 → 子节点为键值组(proseKeys 除外);混结构值 → 子节点递归。
            let children: [ChapterNode]
            if pairs.allSatisfy({ $0.1.isScalar }) {
                // proseKeys 是节的主散文体(text 先例,如 capability_source.text
                // 不打「正文/Body」字段标签——2026-10-11 EN 外评 "Body" 数据腔
                // 标签;2026-11-18 伍章扩入 charge_pattern/drain_pattern):按
                // 引言段落排版;其余标量键照旧键值行。非 string 的 prose 键
                // (违约输出 number/null)不转 lead 也不丢,回落键值行
                // (label 未登记 → 裸 key 透出,不静默丢内容)。
                // 谓词只写这一处(单趟分流):lead 组与其余组的边界不可能漂移。
                var proseNodes: [ChapterNode] = []
                var rest: [(String, JSONValue)] = []
                for (k, v) in pairs {
                    if Self.proseKeys.contains(k), case .string(let s) = v {
                        proseNodes.append(.lead(s))
                    } else {
                        rest.append((k, v))
                    }
                }
                children = proseNodes
                    + (rest.isEmpty ? [] : [.fields(rest.map { field(key: $0.0, value: $0.1, parent: key) })])
            } else {
                children = pairs.compactMap { node(key: $0.0, value: $0.1) }
            }
            // 门头统一走 sectionTitle:M0 四键回落路径(退化/nil module 走到
            // 此通用构造器)与专属路径同款问句门头;其余章 key 无问句,回落
            // label 短名词,行为不变。
            return .section(sectionTitle(key), children)
        }
    }

    private static func arrayNode(key: String, values: [JSONValue]) -> ChapterNode? {
        let nonNull = values.filter { if case .null = $0 { return false } else { return true } }
        guard !nonNull.isEmpty else { return nil }
        // 全字符串 → 条目列
        if case .string = nonNull[0], nonNull.allSatisfy({ if case .string = $0 { return true } else { return false } }) {
            return .bullets(nonNull.map { Self.scalarText(key: key, value: $0) })
        }
        // 对象数组 → 条目卡
        let items = nonNull.compactMap { value -> ChapterItem? in
            guard case .object(let pairs) = value else { return nil }
            return item(from: pairs, parent: key)
        }
        if items.count == nonNull.count {
            return .items(items)
        }
        // 混合数组(schema 外):退化为字符串条目列
        return .bullets(nonNull.map { Self.inlineText($0) })
    }

    /// `parent` = 数组的键(energy_path / failure_environments …),供字段标签父子消歧。
    private static func item(from pairs: [(String, JSONValue)], parent: String) -> ChapterItem {
        var title: String?
        var fields: [ChapterField] = []
        var bullets: [String] = []
        for (key, value) in pairs {
            if case .array(let arr) = value {
                let strings = arr.compactMap { v -> String? in
                    if case .string(let s) = v { return s } else { return nil }
                }
                if strings.count == arr.count, !arr.isEmpty {
                    bullets.append(contentsOf: strings)
                    continue
                }
            }
            if title == nil, Self.titleKeys.contains(key), value.isScalar {
                title = titleText(key: key, value: value)
                continue
            }
            fields.append(field(key: key, value: value, parent: parent))
        }
        return ChapterItem(title: title, fields: fields, bullets: bullets)
    }

    private static func field(key: String, value: JSONValue, parent: String? = nil) -> ChapterField {
        ChapterField(
            key: key,
            label: fieldLabel(parent: parent, key: key),
            value: Self.scalarText(key: key, value: value),
            isNote: noteKeys.contains(key)
        )
    }

    /// 字段标签的父子消歧(labels 按裸 key 全局映射,一词两义时无法区分;
    /// 2026-11-23 柒章门头测试暴露:vulnerability.point 渲染成杠杆的「支点」)。
    /// 覆盖表按「父键.字段键」查,en/zh-Hant 走同款 dot-key 本地化。
    static let fieldLabelOverrides: [String: String] = [
        "vulnerability.point": "卡在哪",
        "vulnerability.mechanism": "怎么卡住的",
        "energy_path.mechanism": "为什么",
        "leverage.input": "你要花的",
        "leverage.output": "能换来的",
        "true_leverage.name": "这样本事",
        "next_90_days.action": "做这件事",
    ]

    private static func fieldLabel(parent: String?, key: String) -> String {
        if let parent, let override = fieldLabelOverrides["\(parent).\(key)"] {
            return NSLocalizedString(
                "deepanalysis.chapter.\(parent).\(key)", value: override,
                comment: "字段标签父子消歧")
        }
        return label(key)
    }

    // MARK: - 标量文案化

    private static func scalarText(key: String, value: JSONValue) -> String {
        switch value {
        case .string(let s):
            // 枚举值中文化后经本地化表取显示语(zh 原词为 defaultValue,行为不变)
            if let zh = Self.valueMap[key]?[s] {
                return Self.localizedWord(zh)
            }
            return s
        case .number(let n):
            if key == "day" { return String(format: String(localized: "第 %lld 天"), Int(n)) }
            if key == "rank" { return String(format: String(localized: "第 %lld 顺位"), Int(n)) }
            if n.rounded() == n { return String(Int(n)) }
            return String(n)
        case .bool(let b):
            return b ? String(localized: "是") : String(localized: "否")
        case .null:
            return "—"
        case .array, .object:
            // 键值组内不应出现(分组逻辑已拦截);防御性内联,不静默丢内容
            return inlineText(value)
        }
    }

    /// 条目题文案(day → 第 N 天;其余走 valueMap)。
    private static func titleText(key: String, value: JSONValue) -> String {
        if key == "day", case .number(let n) = value { return String(format: String(localized: "第 %lld 天"), Int(n)) }
        return scalarText(key: key, value: value)
    }

    /// 结构值压成内联文本(混合数组防御路径;只降可读性不丢内容)。
    private static func inlineText(_ value: JSONValue) -> String {
        switch value {
        case .string(let s):
            return s
        case .number, .bool:
            return scalarText(key: "", value: value)
        case .null:
            return "—"
        case .array(let values):
            return values.map(inlineText).joined(separator: ";")
        case .object(let pairs):
            return pairs.map { "\(label($0.0)):\(inlineText($0.1))" }.joined(separator: ";")
        }
    }

    /// 节题本地化(snake_case key → 显示语)。展示层反查用(如
    /// ChapterContentView 的 M1 引导句按节题匹配)——公开此单一实现,
    /// 避免展示层复制 `deepanalysis.chapter.<key>` 查询格式后两侧漂移。
    static func localizedLabel(_ key: String) -> String {
        label(key)
    }

    // MARK: - 标签表(snake_case → 中文;M0-M7 全量 schema key,2026-09-02 对齐 prompts.py)

    // 2026-12-24 去 AI 味:正文旁的小标签改成平常话(原「输入 / 加工 / 失效机制 / 协作密度」
    // 这类分析报告用词退役);同一字段名在不同小节意思不同的,走下方 fieldLabelOverrides。

    static let labels: [String: String] = [
        // 公共
        "evidence": "据",
        "name": "名称",
        // "text" 不登记:全标量对象内按引言段落排版,不打「正文/Body」标签
        // (2026-10-11 EN 外评);顶层/混结构路径本就无标签。
        "one_line": "一句话",
        "type": "类型",
        // M0 人生主线
        "main_axis": "主线",
        "dominant": "主导",
        "secondary": "次要",
        "latent": "潜伏",
        "core_loop": "反复走的圈",
        "from": "起点",
        "to": "终点",
        "flow": "流向",
        "driver": "驱动",
        "leak": "损耗",
        "structure_type": "结构类型",
        "capability_source": "能力来源",
        "structure_fingerprint": "运转概括",
        // M1 天赋本事(2026-11-07 章名改字;labels 值维持短名词,门头走问句)
        "innate": "天赋能力",
        "trained": "训练能力",
        "defensive": "防御性能力",
        "behavior": "平时的样子",
        "energy": "做起来",
        "trained_by": "怎么练出来的",
        "looks_like": "别人眼里的你",
        "actual_cost": "你付出的",
        "one_leverage": "只留一样",
        // M2 高配 vs 低配
        "high_config": "高配版",
        "low_config": "低配版",
        "portrait": "画像",
        "observable_signals": "可观察信号",
        "threshold": "分界点",
        "environment": "环境",
        "enables": "放得开的环境",
        "suppresses": "压住你的环境",
        "belief": "想法",
        "limiting_belief": "拖住你的想法",
        "origin": "怎么来的",
        "ceiling_effect": "信了它会怎样",
        "awareness": "留意自己",
        "key_moment": "什么时候",
        "what_to_notice": "留意什么",
        "early_warnings": "低配早期信号",
        "switch_actions": "切回高配的动作",
        // M3 使用说明
        "operating_mode": "运转方式",
        "input": "什么让你来劲",
        "processing": "接手以后",
        "output": "做成什么样",
        "recovery": "累了怎么缓",
        "failure_environments": "失效环境",
        "env": "环境",
        "mechanism": "会怎么变差",
        "ideal_life_structure": "理想生活结构",
        "time": "时间安排",
        "collaboration": "跟人合作",
        "feedback_cycle": "多久看到结果",
        "income_rhythm": "钱怎么进来",
        "stability_vs_volatility": "稳定与高变量",
        "verdict": "结论",
        "reason": "为什么",
        "precondition": "先要有什么",
        "environment_checklist": "环境筛选清单",
        // M4 精力曲线(2026-11-18 伍章:电池比喻全摘——battery_type 门头换问句、
        // charge/drain 两键改无标签 prose,三枚标签随之退役勿回加;reset_7day
        // 门头换问句后「七天复位」标签同成死键,一并清除勿回加。
        // battery_type 2026-11-20 回加:标签另有反馈 chip 消费者
        // (ChapterFeedbackControl),chip 专用短词「高分低谷」,不再作门头)
        "battery_type": "高分低谷",
        "imbalance_risks": "失衡风险",
        "system": "身体系统",
        "trigger": "什么时候容易出现",
        "early_sign": "最早的感觉",
        "recovery_levers": "缓过来的办法",
        "action": "怎么做",
        "why_it_works_for_you": "为什么对你管用",
        "cost": "费不费力",
        "day": "天",
        "focus": "重点",
        "weekly_maintenance": "每周维护",
        "medical_note": "医嘱",
        // M5 生财之道
        "income_forms": "收入形态",
        "form": "形态",
        "rank": "顺位",
        "fit": "合你的地方",
        "friction": "不合你的地方",
        "leaks": "漏财点",
        "how_it_shows": "怎么漏的",
        "rule": "定个规矩",
        "strategies": "增长策略",
        "conservative": "保守",
        "balanced": "平衡",
        "aggressive": "进攻",
        "asset_ideas": "资产化点子",
        "idea": "点子",
        "uses_talent": "用到的天赋",
        "fits_life_structure": "合不合你的生活",
        "startup_cost": "开头要投入什么",
        "likely_blocker": "容易卡在哪",
        "disclaimer": "免责",
        // M6 升级路线
        "energy_path": "能量怎么转",
        "stage": "阶段",
        "gain_or_loss": "这一步",
        "leverage": "最值得的地方",
        "point": "哪件事",
        "why": "为什么",
        "vulnerability": "易损点",
        "condition": "什么情况下",
        "self_check": "问问自己",
        "upgrade_path": "升级路线",
        "phase": "阶段",
        "entry_condition": "什么时候开始",
        "work": "做什么",
        "done_signal": "做到什么算完成",
        // M7 落地手册
        "true_leverage": "真正的本事",
        "use_cases": "使用场景",
        "next_90_days": "未来九十天",
        "falsification_signals": "推翻信号",
    ]

    /// 小节门头问句(M0 2026-11-07 拍板,docs/命书壹章标题推敲.md;M1 同日
    /// 贰章拍板并入;M2 2026-11-10 叁章拍板并入):已拍板各章(壹-伍)小节
    /// 名改用素材问句原样——读者带着问题进章,
    /// 每节首行结论句作答。**只喂 .section 门头**;据注/行内标签仍是 `labels`
    /// 的短名词(「据 · 主线」不能变问句)。M0 四问 2026-12-25 起只在没有结论句的
    /// 老缓存 / 回落路径出现,v9+ 改用短名词(见 m0V9Nodes)。en/zh-Hant 走 xcstrings dot-key
    /// `deepanalysis.chapter.q.<key>`,zh 缺省回落本表值(同 label() 范式)。
    /// 其余章 key 不在本表 → 回落 labels。
    static let sectionQuestions: [String: String] = [
        "main_axis": "我的十神主线是什么?",
        "core_loop": "哪两个十神形成核心循环结构?",
        "structure_type": "这个结构在命理中属于什么类型?",
        "capability_source": "这类结构的人，核心能力通常来自哪里?",
        // M1(2026-11-07 贰章拍板,docs/命书贰章标题推敲.md):素材问1/问4
        // 原句 + 模板原句(defensive 转问句、one_leverage 原样不带「为什么」)。
        "innate": "我最自然、不费力的能力是什么?",
        "trained": "哪种能力是后天环境训练出来的?",
        "defensive": "哪些能力外人看着像优点，其实在消耗你?",
        "one_leverage": "如果只能保留一项能力，是哪一项?",
        // M2(2026-11-10 叁章拍板,docs/命书叁章标题推敲.md):素材问1-3 原句
        // + 模板问4/5 转问句(剪「3 个」——门头焊死数字,模型条目数一漂移就撒谎)。
        "high_config": "我的命局走高配版会表现成什么样?",
        "low_config": "走低配版会变成什么?",
        "threshold": "两者的分界点在哪里?",
        "early_warnings": "低配化的早期信号是什么?",
        "switch_actions": "怎么从低配切回高配?",
        // M3(2026-11-12 肆章拍板,docs/命书肆章标题推敲.md):素材第四阶段问
        // 1-4 原句 + 模板问5 转问句(剪「5 个判断题」防数字漂移)。「它」=
        // 你这台机器,由章名「使用说明」的设备比喻接住。
        "operating_mode": "它最自然的运转方式是什么?",
        "failure_environments": "它最怕什么环境?",
        "ideal_life_structure": "它最适合什么类型的生活结构?",
        "stability_vs_volatility": "它更适合稳定型人生，还是高变量人生?",
        "environment_checklist": "换环境前，先问自己什么?",
        // M4(2026-11-18 伍章拍板,docs/命书伍章标题推敲.md):用户原句×2
        // (高分低谷/累了怎么缓)+ 新造只用用户的词;「七天」剪掉随用户口风。
        "battery_type": "什么时候状态最好，什么时候最差?",
        "imbalance_risks": "怎么会从高分掉下来?",
        "recovery_levers": "累了怎么缓过来?",
        "reset_7day": "掉进低谷，怎么爬出来?",
        "weekly_maintenance": "怎么少掉进低谷?",
        // M5(2026-11-22 陆章拍板,docs/命书陆章标题推敲.md):外部 AI 骨架+
        // 用户三处改词(伤了我/止损/让它替我挣钱);①双问=排序节 fit+friction。
        "income_forms": "我最该靠哪种钱吃饭?哪种钱挣了反倒伤了我?",
        "leaks": "钱最容易从哪儿漏?漏了怎么止损?",
        "strategies": "我该求稳，还是能搏一把?",
        "asset_ideas": "我能攒下什么家底，让它替我挣钱?",
        // M6(2026-11-23 柒章拍板,docs/命书柒章标题推敲.md):素材高阶原句×3+
        // 融合句(「往上走」错开短处话题);「折→卡」随副题口径。
        "energy_path": "我的能量是怎么转的?",
        "leverage": "我的能量用在哪里最值得?",
        "vulnerability": "往上走的时候，最容易卡在哪?",
        "upgrade_path": "我的升级路线是什么?",
        // M7(2026-11-24 捌章拍板,docs/命书捌章标题推敲.md):行动第一两问结构;
        // use_cases/falsification_signals 不进门头表(场景并入①、推翻信号隐藏)。
        "true_leverage": "拿哪一样本事去行动?",
        "next_90_days": "接下来的 90 天，只做哪一件事?",
    ]

    /// 小节门头取题:有问句用问句,无问句回落短名词标签(其余章维持名词门头)。
    private static func sectionTitle(_ key: String) -> String {
        guard let question = sectionQuestions[key] else { return label(key) }
        return NSLocalizedString(
            "deepanalysis.chapter.q.\(key)", value: question,
            comment: "小节问句门头")
    }

    /// 视图层引导句匹配用(`ChapterContentView.sectionGuides`):与 .section
    /// 门头**同一取题实现**——两侧同源,改译文/换门头不会漂移(2026-11-07
    /// 起门头为问句,引导句挂在问句下)。
    static func localizedSectionTitle(_ key: String) -> String {
        sectionTitle(key)
    }

    /// 条目卡取题优先级(对象数组首字段作题)。
    static let titleKeys: [String] = [
        "name", "idea", "form", "system", "env", "stage", "phase",
        // scene 先于 action(M7 使用场景卡:何时作题、做什么作内容,2026-11-24)
        "day", "type", "point", "scene", "action", "focus",
    ]

    /// 小字注键(「据 · 」/「注 · 」排版)。
    static let noteKeys: [String] = ["evidence", "medical_note", "disclaimer"]

    /// 节内「直接说」的无标签字段(text 先例 2026-10-11;2026-11-18 伍章拍板
    /// 扩入 charge_pattern/drain_pattern——小节内容直接说,报幕的标签下场)。
    static let proseKeys: Set<String> = ["text", "charge_pattern", "drain_pattern"]

    /// 枚举值中文化(schema 约定的英文枚举;未知值原样透出)。
    static let valueMap: [String: [String: String]] = [
        "energy": ["gain": "越做越有劲", "drain": "越做越累"],
        "gain_or_loss": ["gain": "越做越有劲", "loss": "越做越累"],
        "cost": ["low": "不费力", "mid": "费点力", "high": "费力"],
    ]

    private static func label(_ key: String) -> String {
        // 展示层语言 U2:标签表是 snake_case → zh 映射,显示语走
        // deepanalysis.chapter.<key> dot-key(zh 缺省回落 defaultValue = zh 原词,
        // zh 行为逐字不变;en 在 xcstrings 登记)。未知 schema key 原样透出。
        guard let zh = labels[key] else { return key }
        return NSLocalizedString("deepanalysis.chapter.\(key)", value: zh, comment: "M0-M7 schema key 标签")
    }

    /// 运行时词面本地化(枚举值译文等闭集小词):zh 回落原词,en 查 xcstrings。
    private static func localizedWord(_ zh: String) -> String {
        NSLocalizedString(zh, value: zh, comment: "枚举值闭集小词")
    }
}

// MARK: - 保序 JSON 解析器
//
// JSONSerialization/JSONDecoder 落到 NSDictionary/Dictionary 会丢 key 书写顺序,
// 而 dominant→secondary→latent 的顺序本身是语义(主线三层)。自写最小保序解析器,
// 只覆盖 JSON 规范子集(对象/数组/字符串含 \u 转义/数字/字面量),非法输入整体 nil。

enum JSONValue {
    case string(String)
    case number(Double)
    case bool(Bool)
    case null
    case array([JSONValue])
    case object([(String, JSONValue)])

    var isScalar: Bool {
        switch self {
        case .array, .object: return false
        case .string, .number, .bool, .null: return true
        }
    }
}

enum OrderedJSONParser {
    static func parse(_ text: String) -> JSONValue? {
        var scanner = Scanner(text: text)
        scanner.skipWhitespace()
        guard let value = scanner.parseValue() else { return nil }
        scanner.skipWhitespace()
        return scanner.isAtEnd ? value : nil
    }

    /// 剥 ```json 围栏(prompt 已禁止围栏,LLM 违约时防御;只剥首尾整行围栏)。
    static func stripCodeFences(_ text: String) -> String {
        var t = text.trimmingCharacters(in: .whitespacesAndNewlines)
        if t.hasPrefix("```") {
            t = t
                .dropFirst(3)
                .drop { $0.isLetter } // ```json 的语言标记
                .drop { $0.isWhitespace || $0.isNewline }
                .description
            if let fenceEnd = t.range(of: "```", options: .backwards) {
                t = String(t[t.startIndex..<fenceEnd.lowerBound])
            }
        }
        return t
    }

    private struct Scanner {
        let text: [Character]
        var pos = 0

        init(text: String) { self.text = Array(text) }

        var isAtEnd: Bool { pos >= text.count }
        var current: Character? { pos < text.count ? text[pos] : nil }

        mutating func skipWhitespace() {
            while let c = current, c.isWhitespace { pos += 1 }
        }

        func expect(_ c: Character) -> Bool { current == c }

        mutating func consume(_ c: Character) -> Bool {
            if expect(c) { pos += 1; return true }
            return false
        }

        mutating func parseValue() -> JSONValue? {
            skipWhitespace()
            guard let c = current else { return nil }
            switch c {
            case "{": return parseObject()
            case "[": return parseArray()
            case "\"": return parseString().map { .string($0) }
            case "t": return parseLiteral("true").map { _ in .bool(true) }
            case "f": return parseLiteral("false").map { _ in .bool(false) }
            case "n": return parseLiteral("null").map { _ in .null }
            default: return parseNumber()
            }
        }

        private mutating func parseLiteral(_ literal: String) -> Bool? {
            let chars = Array(literal)
            guard pos + chars.count <= text.count else { return nil }
            for (offset, lc) in chars.enumerated() where text[pos + offset] != lc { return nil }
            pos += chars.count
            return true
        }

        private mutating func parseObject() -> JSONValue? {
            pos += 1 // {
            var pairs: [(String, JSONValue)] = []
            skipWhitespace()
            if consume("}") { return .object(pairs) }
            while true {
                skipWhitespace()
                guard let key = parseString() else { return nil }
                skipWhitespace()
                guard consume(":"), let value = parseValue() else { return nil }
                pairs.append((key, value))
                skipWhitespace()
                if consume(",") { continue }
                if consume("}") { return .object(pairs) }
                return nil
            }
        }

        private mutating func parseArray() -> JSONValue? {
            pos += 1 // [
            var values: [JSONValue] = []
            skipWhitespace()
            if consume("]") { return .array(values) }
            while true {
                guard let value = parseValue() else { return nil }
                values.append(value)
                skipWhitespace()
                if consume(",") { continue }
                if consume("]") { return .array(values) }
                return nil
            }
        }

        private mutating func parseString() -> String? {
            guard consume("\"") else { return nil }
            var out = ""
            while let c = current {
                pos += 1
                switch c {
                case "\"":
                    return out
                case "\\":
                    guard let esc = current else { return nil }
                    pos += 1
                    switch esc {
                    case "\"": out.append("\"")
                    case "\\": out.append("\\")
                    case "/": out.append("/")
                    case "b": out.append("\u{08}")
                    case "f": out.append("\u{0C}")
                    case "n": out.append("\n")
                    case "r": out.append("\r")
                    case "t": out.append("\t")
                    case "u":
                        guard let scalar = parseUnicodeEscape() else { return nil }
                        out.append(scalar)
                    default:
                        return nil
                    }
                default:
                    out.append(c)
                }
            }
            return nil // 未闭合
        }

        private mutating func parseUnicodeEscape() -> Character? {
            func hex4() -> Int? {
                guard pos + 4 <= text.count else { return nil }
                var value = 0
                for i in 0..<4 {
                    guard let d = text[pos + i].hexDigitValue else { return nil }
                    value = value * 16 + d
                }
                pos += 4
                return value
            }
            guard let first = hex4() else { return nil }
            // 代理对(BMP 外字符,如生僻字)
            if first >= 0xD800, first <= 0xDBFF, pos + 6 <= text.count,
               text[pos] == "\\", text[pos + 1] == "u",
               let low = hex4Tail(), low >= 0xDC00, low <= 0xDFFF {
                let combined = 0x10000 + ((first - 0xD800) << 10) + (low - 0xDC00)
                return Unicode.Scalar(combined).map { Character($0) }
            }
            return Unicode.Scalar(first).map { Character($0) }
        }

        /// parseUnicodeEscape 内部:吃掉 "\u" 再读 4 位 hex(代理对低位)。
        private mutating func hex4Tail() -> Int? {
            pos += 2 // \u
            var value = 0
            for i in 0..<4 {
                guard pos + i < text.count, let d = text[pos + i].hexDigitValue else { return nil }
                value = value * 16 + d
            }
            pos += 4
            return value
        }

        private mutating func parseNumber() -> JSONValue? {
            let start = pos
            if expect("-") { pos += 1 }
            while let c = current, c.isNumber || c == "." || c == "e" || c == "E" || c == "+" || c == "-" {
                pos += 1
            }
            guard pos > start, let n = Double(String(text[start..<pos])) else {
                pos = start
                return nil
            }
            return .number(n)
        }
    }
}
