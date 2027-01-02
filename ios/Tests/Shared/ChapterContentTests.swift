import XCTest
@testable import QiCompass

/// 章节正文结构化解析测试(2026-09-02 JSON 渲染层):
/// 保序/标签表/条目卡取题/枚举值中文化/围栏容错/散文降级。
final class ChapterContentTests: XCTestCase {

    // MARK: - M0 人生主线(对象全标量 → 键值组,顺序保持)

    func test_m0_fieldsOrderPreserved() {
        let json = """
        {
          "main_axis": {
            "dominant": "正财",
            "secondary": "比肩",
            "latent": "劫财",
            "evidence": "ten_god_weights 中正财=14 最高"
          },
          "core_loop": {
            "from": "正财",
            "to": "比肩",
            "flow": "正财 → 比肩 → 正财",
            "driver": "务实目标",
            "leak": "过度求稳",
            "evidence": "月柱比肩"
          },
          "structure_type": { "name": "财比结构", "one_line": "以稳生财，以财带人" },
          "structure_fingerprint": "务实积累型:先立住成果，再放大协作"
        }
        """
        guard let content = ChapterContent.parse(json) else {
            return XCTFail("M0 样例应解析成功")
        }
        XCTAssertEqual(content.nodes.count, 4)

        // 主线:键值组,顺序 = JSON 书写顺序(主导 → 次要 → 潜伏 → 据)
        guard case .section(let title, let children) = content.nodes[0],
              case .fields(let fields)? = children.first else {
            return XCTFail("main_axis 应为含键值组的小节，实际:\(content.nodes[0])")
        }
        XCTAssertEqual(title, "我的十神主线是什么?")
        XCTAssertEqual(fields.map(\.label), ["主导", "次要", "潜伏", "据"])
        XCTAssertEqual(fields[0].value, "正财")
        XCTAssertTrue(fields[3].isNote)

        // structure_fingerprint:顶层标量 → 引言
        guard case .lead(let lead) = content.nodes[3] else {
            return XCTFail("structure_fingerprint 应为引言，实际:\(content.nodes[3])")
        }
        XCTAssertEqual(lead, "务实积累型:先立住成果，再放大协作")
    }

    // MARK: - M0 特化组装(2026-10-12 S4-A:行内标签段落化 + 章末据折叠)

    func test_m0_moduleAssemblesInlineLabels() {
        let json = """
        {
          "main_axis": {
            "dominant": "七杀与劫财(并列最重)",
            "secondary": "正印与偏印",
            "latent": "伤官与财星藏而不透",
            "evidence": "七杀 6=劫财 6 并列最高"
          },
          "core_loop": {
            "from": "七杀",
            "to": "正印",
            "flow": "压力被吸收为方法",
            "driver": "年干丙火七杀透出",
            "leak": "输出通道窄，水运打开",
            "evidence": "水透出计数为 0"
          },
          "structure_type": { "name": "硬扛聚能型", "one_line": "压力进来，能量聚在事里" },
          "capability_source": { "text": "你最强的时刻，是硬需求递到手上的时候。", "evidence": "七杀重(6)。" },
          "structure_fingerprint": "吸收压力转为系统，输出等水木运"
        }
        """
        guard let content = ChapterContent.parse(json, for: .m0) else {
            return XCTFail("M0 模块应特化解析成功")
        }
        // 固定阅读序:四问句门头(主线/核心循环/结构类型/能力来源)/ 概括 / 据折叠
        XCTAssertEqual(content.nodes.count, 6)

        guard case .section("我的十神主线是什么?", let mainChildren) = content.nodes[0] else {
            return XCTFail("首节点应为「我的十神主线是什么?」小节，实际:\(content.nodes[0])")
        }
        XCTAssertEqual(mainChildren.compactMap { node -> String? in
            if case .inlineLabel(let label, _) = node { return label }
            return nil
        }, ["主导", "次要", "潜伏"], "三层应为行内标签段")
        guard case .inlineLabel(_, let dominantText)? = mainChildren.first else {
            return XCTFail("dominant 应为 inlineLabel，实际:\(mainChildren)")
        }
        XCTAssertTrue(dominantText.contains("并列最重"))

        guard case .section("哪两个十神形成核心循环结构?", let loopChildren) = content.nodes[1] else {
            return XCTFail("次节点应为「哪两个十神形成核心循环结构?」小节")
        }
        guard case .loopFromTo(let from, let to)? = loopChildren.first else {
            return XCTFail("core_loop 首子节点应为 loopFromTo，实际:\(loopChildren)")
        }
        XCTAssertEqual(from, "七杀")
        XCTAssertEqual(to, "正印")
        let loopLabels = loopChildren.dropFirst().compactMap { node -> String? in
            if case .inlineLabel(let label, _) = node { return label }
            return nil
        }
        XCTAssertEqual(loopLabels, ["流向", "驱动", "损耗"])

        guard case .section("这个结构在命理中属于什么类型?", let typeChildren) = content.nodes[2] else {
            return XCTFail("第三节点应为「这个结构在命理中属于什么类型?」小节")
        }
        XCTAssertTrue(typeChildren.contains {
            if case .inlineLabel("名称", _) = $0 { return true }
            return false
        }, "名称应为行内标签段")
        XCTAssertTrue(typeChildren.contains {
            if case .lead(let prose) = $0 { return prose.contains("压力进来") }
            return false
        }, "one_line 应作引言段")

        guard case .section("这类结构的人，核心能力通常来自哪里?", let capChildren) = content.nodes[3],
              case .lead(let capText)? = capChildren.first else {
            return XCTFail("能力来源 text 应作引言段")
        }
        XCTAssertTrue(capText.contains("硬需求"))

        guard case .lead(let fingerprint) = content.nodes[4] else {
            return XCTFail("structure_fingerprint 应为引言")
        }
        XCTAssertTrue(fingerprint.contains("吸收压力"))

        guard case .evidenceFold(let notes) = content.nodes[5] else {
            return XCTFail("末节点应为据折叠区，实际:\(content.nodes[5])")
        }
        XCTAssertEqual(notes.map(\.label), ["主线", "反复走的圈", "能力来源"])
        XCTAssertTrue(notes[1].text.contains("透出计数"))
    }

    func test_m0_specializationFallsBackOnMissingCoreLoop() {
        // 老缓存/违约:缺 core_loop → 回落通用渲染,不静默丢内容
        let json = """
        { "main_axis": { "dominant": "七杀", "secondary": "正印", "latent": "伤官" } }
        """
        guard let content = ChapterContent.parse(json, for: .m0) else {
            return XCTFail("缺 core_loop 仍应通用解析成功")
        }
        guard case .section("我的十神主线是什么?", let children) = content.nodes[0],
              case .fields(let fields)? = children.first else {
            return XCTFail("回落路径应为通用键值组，实际:\(content.nodes)")
        }
        XCTAssertEqual(fields.map(\.label), ["主导", "次要", "潜伏"])
    }

    func test_m0_degenerateMainAxisKeepsEvidenceNote() {
        // 退化输入:main_axis 对象在但三层全非 string(无主线节),其
        // evidence 不得静默丢——与 core_loop 同款无条件收进「据」折叠
        let json = """
        {
          "main_axis": { "evidence": "七杀 6=劫财 6 并列最高" },
          "core_loop": { "from": "七杀", "to": "正印", "flow": "压力被吸收为方法" }
        }
        """
        guard let content = ChapterContent.parse(json, for: .m0) else {
            return XCTFail("退化 main_axis 仍应特化解析成功")
        }
        XCTAssertFalse(content.nodes.contains {
            if case .section("我的十神主线是什么?", _) = $0 { return true }
            return false
        }, "三层全缺不应有空主线节")
        guard case .evidenceFold(let notes)? = content.nodes.last else {
            return XCTFail("末节点应为据折叠区，实际:\(content.nodes)")
        }
        XCTAssertEqual(notes.map(\.label), ["主线"])
        XCTAssertEqual(notes.first?.text, "七杀 6=劫财 6 并列最高")
    }

    func test_m0_jsonWithNilModuleStaysGeneric() {
        // module = nil(中毒判读等):行为与既有通用路径逐字一致
        let json = "{ \"main_axis\": { \"dominant\": \"正财\" } }"
        guard case .section("我的十神主线是什么?", let children)? = ChapterContent.parse(json)?.nodes.first,
              case .fields(let fields)? = children.first else {
            return XCTFail("nil module 应走通用渲染")
        }
        XCTAssertEqual(fields.first?.label, "主导")
        XCTAssertFalse(fields.first?.isNote ?? true)
    }

    func test_m0_extraFieldsNotSilentlyDropped() {
        // 2026-10-13 review 修复:schema 外字段与非对象形态的已知键不得
        // 静默丢弃(原先页面无显示也无日志)——未消费键走通用节点渲染
        let json = """
        {
          "main_axis": {
            "dominant": "七杀与劫财(并列最重)",
            "secondary": "正印",
            "latent": "伤官",
            "evidence": "七杀 6=劫财 6 并列最高",
            "note": "权重口径见据"
          },
          "core_loop": {
            "from": "七杀",
            "to": "正印",
            "flow": "压力被吸收为方法",
            "driver": "年干丙火七杀透出",
            "leak": "输出通道窄，水运打开"
          },
          "structure_type": "硬扛聚能型",
          "summary": "整体:吸入强输出弱",
          "structure_fingerprint": "吸收压力转为系统，输出等水木运"
        }
        """
        guard let content = ChapterContent.parse(json, for: .m0) else {
            return XCTFail("含 schema 外字段的 M0 应特化解析成功")
        }
        // main_axis 内多余键:主线节内走通用节点渲染(string → .lead 引言段,
        // node() 不打裸键标签),不丢
        guard case .section("我的十神主线是什么?", let mainChildren)? = content.nodes.first else {
            return XCTFail("首节点应为「我的十神主线是什么?」小节，实际:\(content.nodes)")
        }
        XCTAssertTrue(mainChildren.contains {
            if case .lead("权重口径见据") = $0 { return true }
            return false
        }, "main_axis.note 应走通用节点渲染(lead)，不得静默丢弃")

        // structure_type 退化为字符串:顶层通用节点(引言),不丢
        XCTAssertTrue(content.nodes.contains {
            if case .lead("硬扛聚能型") = $0 { return true }
            return false
        }, "非对象 structure_type 应作顶层引言渲染")

        // schema 外顶层键:通用节点,不丢
        XCTAssertTrue(content.nodes.contains {
            if case .lead("整体:吸入强输出弱") = $0 { return true }
            return false
        }, "schema 外顶层键应走通用渲染")

        // 阅读序不受影响:据折叠仍收尾,fingerprint 仍为引言
        guard case .evidenceFold(let notes)? = content.nodes.last else {
            return XCTFail("末节点应为据折叠区，实际:\(content.nodes)")
        }
        XCTAssertEqual(notes.map(\.label), ["主线"])
        XCTAssertTrue(content.nodes.contains {
            if case .lead(let t) = $0 { return t.contains("吸收压力") }
            return false
        }, "structure_fingerprint 应作引言渲染")
    }

    func test_m0_nonStringLayerNotSilentlyDropped() {
        // 违约形态:dominant 非字符串(数字)——特化 inline 拿不到,原值
        // 走通用节点(裸标量作引言),不静默丢
        let json = """
        {
          "main_axis": { "dominant": 6, "secondary": "正印", "latent": "伤官" },
          "core_loop": { "from": "七杀", "to": "正印", "flow": "压力被吸收为方法" }
        }
        """
        guard let content = ChapterContent.parse(json, for: .m0) else {
            return XCTFail("非 string 层的 M0 应特化解析成功")
        }
        guard case .section("我的十神主线是什么?", let children)? = content.nodes.first else {
            return XCTFail("首节点应为「我的十神主线是什么?」小节，实际:\(content.nodes)")
        }
        XCTAssertTrue(children.contains {
            if case .lead("6") = $0 { return true }
            return false
        }, "非 string 的 dominant 应回落通用渲染，不得静默丢弃")
        XCTAssertTrue(children.contains {
            if case .inlineLabel("次要", _) = $0 { return true }
            return false
        }, "正常层不受影响")
    }

    // MARK: - 嵌套小节(M2 threshold:对象里混结构值 → 递归小节)

    func test_m2_nestedSection() {
        let json = """
        {
          "threshold": {
            "environment": { "enables": "资源充足的环境", "suppresses": "人情捆绑的环境" },
            "belief": { "limiting_belief": "我不配", "origin": "早年", "ceiling_effect": "不敢要" },
            "awareness": { "key_moment": "被压价时", "what_to_notice": "身体反应" }
          }
        }
        """
        guard let content = ChapterContent.parse(json) else {
            return XCTFail("M2 样例应解析成功")
        }
        guard case .section("两者的分界点在哪里?", let children) = content.nodes[0] else {
            return XCTFail("threshold 应为问句门头，实际:\(content.nodes[0])")
        }
        XCTAssertEqual(children.count, 3)
        guard case .section("环境", let envChildren) = children[0],
              case .fields(let envFields)? = envChildren.first else {
            return XCTFail("environment 应为「环境」嵌套小节")
        }
        XCTAssertEqual(envFields.map(\.label), ["放得开的环境", "压住你的环境"])
    }

    // MARK: - M2 高配 vs 低配(2026-11-10 叁章问句门头装配)
    func test_m2_specializationWrapsFiveQuestionDoors() {
        let json = """
        {
          "high_config": { "portrait": "状态好时主动开新局", "observable_signals": ["主动约人", "作息稳"] },
          "low_config": { "portrait": "状态差时缩着应付", "observable_signals": ["拖延回消息"] },
          "threshold": {
            "environment": { "enables": "资源充足的环境", "suppresses": "人情捆绑的环境" },
            "belief": { "limiting_belief": "我不配", "origin": "早年", "ceiling_effect": "不敢要" },
            "awareness": { "key_moment": "被压价时", "what_to_notice": "身体反应" }
          },
          "early_warnings": ["连续三天刷到半夜", "开始回避同事"],
          "switch_actions": ["把大事拆小", "约一个能说话的人"]
        }
        """
        guard let content = ChapterContent.parse(json, for: .m2) else {
            return XCTFail("M2 应特化解析")
        }
        let titles = content.nodes.compactMap { node -> String? in
            guard case .section(let title, _) = node else { return nil }
            return title
        }
        XCTAssertEqual(titles, [
            "我的命局走高配版会表现成什么样?",
            "走低配版会变成什么?",
            "两者的分界点在哪里?",
            "低配化的早期信号是什么?",
            "怎么从低配切回高配?",
        ])
        // 对象节走通用构造器门头(节内形态不变);数组节是「问句门头 + 条目列」
        guard case .section(_, let earlyChildren)? = content.nodes.dropFirst(3).first,
              case .bullets(let warnings)? = earlyChildren.first else {
            return XCTFail("early_warnings 节内应为条目列")
        }
        XCTAssertEqual(warnings.count, 2)
    }

    func test_m2_specializationFallsBackWithoutQuestionArrays() {
        // 无问题表内数组 → questionArrayNodes 返 nil 落回通用;threshold 对象在通用路径
        // 照样获得问句门头(壹章批把通用构造器接入了 sectionTitle)
        let json = """
        { "threshold": { "environment": { "enables": "a", "suppresses": "b" } } }
        """
        guard let content = ChapterContent.parse(json, for: .m2) else {
            return XCTFail("应解析成功")
        }
        guard case .section("两者的分界点在哪里?", let children)? = content.nodes.first,
              case .section("环境", _)? = children.first else {
            return XCTFail("通用回落应为问句门头+名词嵌套，实际:\(content.nodes)")
        }
    }

    // MARK: - M3 使用说明(2026-11-12 肆章问句门头,m2Nodes 改名共用)
    func test_m3_specializationWrapsFiveQuestionDoors() {
        let json = """
        {
          "operating_mode": { "input": "完整信息", "processing": "独立吃透", "output": "成型的方案", "recovery": "独处" },
          "failure_environments": [
            { "env": "层级多的大组织", "mechanism": "每层都在稀释你的判断" }
          ],
          "ideal_life_structure": { "time": "整块时间", "collaboration": "低密度", "feedback_cycle": "长周期", "income_rhythm": "项目制" },
          "stability_vs_volatility": { "verdict": "高变量", "reason": "结构靠变化回血", "precondition": "底仓稳定" },
          "environment_checklist": ["新环境里，我的判断能直达终点吗?", "失败一次，代价是出局还是学习?"]
        }
        """
        guard let content = ChapterContent.parse(json, for: .m3) else {
            return XCTFail("M3 应特化解析")
        }
        let titles = content.nodes.compactMap { node -> String? in
            guard case .section(let title, _) = node else { return nil }
            return title
        }
        XCTAssertEqual(titles, [
            "它最自然的运转方式是什么?",
            "它最怕什么环境?",
            "它最适合什么类型的生活结构?",
            "它更适合稳定型人生，还是高变量人生?",
            "换环境前，先问自己什么?",
        ])
        // 对象数组节 = 问句门头 + 条目卡;字符串数组节 = 问句门头 + 条目列
        guard case .section(_, let failureChildren)? = content.nodes.dropFirst(1).first,
              case .items(let failures)? = failureChildren.first else {
            return XCTFail("failure_environments 节内应为条目卡")
        }
        XCTAssertEqual(failures.count, 1)
        XCTAssertEqual(failures[0].fields.map(\.label), ["会怎么变差"])
        guard case .section(_, let checklistChildren)? = content.nodes.last,
              case .bullets(let checks)? = checklistChildren.first else {
            return XCTFail("environment_checklist 节内应为条目列")
        }
        XCTAssertEqual(checks.count, 2)
    }

    func test_m3_specializationFallsBackWithoutQuestionArrays() {
        // 无问题表内数组 → 装配返 nil 落回通用;对象节照样获得问句门头
        let json = """
        { "operating_mode": { "input": "a", "processing": "b", "output": "c", "recovery": "d" } }
        """
        guard let content = ChapterContent.parse(json, for: .m3) else {
            return XCTFail("应解析成功")
        }
        guard case .section("它最自然的运转方式是什么?", let children)? = content.nodes.first,
              case .fields(let fields)? = children.first else {
            return XCTFail("通用回落应为问句门头+键值组，实际:\(content.nodes)")
        }
        XCTAssertEqual(fields.map(\.label), ["什么让你来劲", "接手以后", "做成什么样", "累了怎么缓"])
    }

    // MARK: - M5 生财之道(2026-11-22 陆章问句门头)
    func test_m5_specializationWrapsFourQuestionDoors() {
        let json = """
        {
          "income_forms": [
            { "form": "项目", "rank": 1, "fit": "整块交付配你的节奏", "friction": "", "evidence": "食伤生财" },
            { "form": "工资", "rank": 2, "fit": "", "friction": "层级稀释判断", "evidence": "官杀轻" }
          ],
          "leaks": [
            { "type": "人情", "how_it_shows": "朋友开口就接", "rule": "如果三天内答,就先睡一晚再回" }
          ],
          "strategies": {
            "conservative": { "label": "稳着走", "detail": "保住现金流" },
            "balanced": { "label": "两头配", "detail": "七三开" },
            "aggressive": { "label": "押上行", "detail": "上限筹码" }
          },
          "asset_ideas": [
            { "idea": "把交付过的方案做成模板库", "uses_talent": "食伤", "fits_life_structure": "项目制", "startup_cost": "低", "likely_blocker": "懒得整理" }
          ]
        }
        """
        guard let content = ChapterContent.parse(json, for: .m5) else {
            return XCTFail("M5 应特化解析")
        }
        let titles = content.nodes.compactMap { node -> String? in
            guard case .section(let title, _) = node else { return nil }
            return title
        }
        XCTAssertEqual(titles, [
            "我最该靠哪种钱吃饭?哪种钱挣了反倒伤了我?",
            "钱最容易从哪儿漏?漏了怎么止损?",
            "我该求稳，还是能搏一把?",
            "我能攒下什么家底，让它替我挣钱?",
        ])
        guard case .section(_, let incomeChildren)? = content.nodes.first,
              case .items(let forms)? = incomeChildren.first else {
            return XCTFail("income_forms 节内应为条目卡")
        }
        XCTAssertEqual(forms.count, 2)
        // strategies 对象节走通用构造器:门头为问句,嵌套三档为名词
        guard case .section(_, let stratChildren)? = content.nodes.dropFirst(2).first else {
            return XCTFail("strategies 应为节")
        }
        let nested = stratChildren.compactMap { node -> String? in
            guard case .section(let t, _) = node else { return nil }
            return t
        }
        XCTAssertEqual(nested, ["保守", "平衡", "进攻"])
    }

    func test_m5_specializationFallsBackWithoutQuestionArrays() {
        // 无问题表内数组 → 装配返 nil 落回通用;strategies 对象照样获问句门头
        let json = """
        { "strategies": { "conservative": { "label": "a", "detail": "b" } } }
        """
        guard let content = ChapterContent.parse(json, for: .m5) else {
            return XCTFail("应解析成功")
        }
        guard case .section("我该求稳，还是能搏一把?", _)? = content.nodes.first else {
            return XCTFail("通用回落应为问句门头,实际:\(content.nodes)")
        }
    }

    // MARK: - M6 升级路线(2026-11-23 柒章问句门头)
    func test_m6_specializationWrapsFourQuestionDoors() {
        let json = """
        {
          "energy_path": [
            { "stage": "输入", "gain_or_loss": "gain", "mechanism": "印星滋养" },
            { "stage": "输出", "gain_or_loss": "loss", "mechanism": "食伤外泄" }
          ],
          "leverage": { "point": "深度理解", "input": "整块时间", "output": "成型的方案", "why": "印食相生" },
          "vulnerability": { "point": "连续对外", "condition": "三天以上高强度沟通", "mechanism": "气散不收", "self_check": "早上醒来看手机" },
          "upgrade_path": [
            { "phase": "第一阶", "entry_condition": "稳定交付三单", "work": "固化流程", "done_signal": "不靠猛冲也能交付" }
          ]
        }
        """
        guard let content = ChapterContent.parse(json, for: .m6) else {
            return XCTFail("M6 应特化解析")
        }
        let titles = content.nodes.compactMap { node -> String? in
            guard case .section(let title, _) = node else { return nil }
            return title
        }
        XCTAssertEqual(titles, [
            "我的能量是怎么转的?",
            "我的能量用在哪里最值得?",
            "往上走的时候，最容易卡在哪?",
            "我的升级路线是什么?",
        ])
        // 数组节=问句门头+条目卡;对象节走通用构造器
        guard case .section(_, let energyChildren)? = content.nodes.first,
              case .items(let stages)? = energyChildren.first else {
            return XCTFail("energy_path 节内应为条目卡")
        }
        XCTAssertEqual(stages.count, 2)
        // 条目卡里的字段同样按父键消歧:mechanism 在升级路线里是「为什么」,
        // 在失效环境里才是「会怎么变差」
        XCTAssertEqual(stages[0].fields.map(\.label), ["这一步", "为什么"])
        XCTAssertEqual(stages[0].fields.first?.value, "越做越有劲")
        // 消歧边界:同名字段在杠杆与易卡处各有各的标签
        guard case .section(_, let levChildren)? = content.nodes.dropFirst().first,
              case .fields(let levFields)? = levChildren.first else {
            return XCTFail("leverage 节内应为键值组")
        }
        XCTAssertEqual(levFields.map(\.label), ["哪件事", "你要花的", "能换来的", "为什么"])
        guard case .section(_, let vulnChildren)? = content.nodes.dropFirst(2).first,
              case .fields(let vulnFields)? = vulnChildren.first else {
            return XCTFail("vulnerability 节内应为键值组")
        }
        XCTAssertEqual(vulnFields.map(\.label), ["卡在哪", "什么情况下", "怎么卡住的", "问问自己"])
    }

    func test_m6_specializationFallsBackWithoutQuestionArrays() {
        // 无问题表内数组 → 装配返 nil 落回通用;leverage 对象照样获问句门头
        let json = """
        { "leverage": { "point": "a", "input": "b", "output": "c", "why": "d" } }
        """
        guard let content = ChapterContent.parse(json, for: .m6) else {
            return XCTFail("应解析成功")
        }
        guard case .section("我的能量用在哪里最值得?", _)? = content.nodes.first else {
            return XCTFail("通用回落应为问句门头,实际:\(content.nodes)")
        }
    }

    // MARK: - M7 落地手册(2026-11-24 捌章两问门头+推翻信号隐藏)
    func test_m7_twoActionDoorsWithCasesFoldedAndSignalsHidden() {
        let json = """
        {
          "true_leverage": { "name": "深度理解与转述", "why": "它是其他能力的放大器" },
          "use_cases": [
            { "scene": "接新需求时", "action": "先复述一遍再动手" },
            { "scene": "带新人时", "action": "让他讲给你听" }
          ],
          "next_90_days": { "thing": "把复述习惯固化", "done_signal": "连续三周不用提醒" },
          "falsification_signals": ["照做三月越来越糟", "完成标志达成但状态更差"]
        }
        """
        guard let content = ChapterContent.parse(json, for: .m7) else {
            return XCTFail("M7 应特化解析")
        }
        let titles = content.nodes.compactMap { node -> String? in
            guard case .section(let title, _) = node else { return nil }
            return title
        }
        XCTAssertEqual(titles, ["拿哪一样本事去行动?", "接下来的 90 天" + "，" + "只做哪一件事?"])
        // ①节:杠杆内容 + 场景卡并入(场景在尾部)
        guard case .section(_, let firstChildren)? = content.nodes.first else {
            return XCTFail("true_leverage 应为节")
        }
        guard case .items(let cases)? = firstChildren.last,
              cases.count == 2 else {
            return XCTFail("use_cases 应并入①节尾部为条目卡,实际:\(firstChildren)")
        }
        XCTAssertEqual(cases.first?.title, "接新需求时")
        // 推翻信号:负向断言——任何节点里不得出现
        let allText = content.nodes.description
        XCTAssertFalse(allText.contains("照做三月"), "推翻信号不应被渲染,实际:\(allText)")
    }

    func test_m7_fallsBackWithoutCoreKeys() {
        // 双核心键全缺 → m7Nodes 返 nil 落回通用(退化输入不适用产品决策,照旧全量)
        let json = """
        { "falsification_signals": ["仅此一节"] }
        """
        guard let content = ChapterContent.parse(json, for: .m7) else {
            return XCTFail("应解析成功")
        }
        guard case .bullets(let signals)? = content.nodes.first else {
            return XCTFail("通用回落应渲染裸列表,实际:\(content.nodes)")
        }
        XCTAssertEqual(signals, ["仅此一节"])
    }

    // MARK: - 对象数组 → 条目卡(M1 天赋 / M4 七天复位)

    func test_m1_itemsWithTitleFromName() {
        let json = """
        {
          "innate": [
            { "name": "深度理解与转述", "behavior": "把复杂的东西吃透再讲明白", "evidence": "印星旺", "energy": "gain" },
            { "name": "落地执行", "behavior": "先做出能跑的版本", "evidence": "财星制印", "energy": "gain" }
          ]
        }
        """
        guard let content = ChapterContent.parse(json) else {
            return XCTFail("M1 样例应解析成功")
        }
        guard case .items(let items) = content.nodes[0] else {
            return XCTFail("innate 应为条目卡，实际:\(content.nodes[0])")
        }
        XCTAssertEqual(items.count, 2)
        XCTAssertEqual(items[0].title, "深度理解与转述")
        // name 已被取作题,不再进字段
        XCTAssertEqual(items[0].fields.map(\.label), ["平时的样子", "据", "做起来"])
        // energy 枚举中文化:gain → 越做越有劲
        XCTAssertEqual(items[0].fields.last?.value, "越做越有劲")
    }

    // MARK: - M1 天赋本事(2026-11-07 贰章问句门头装配)
    func test_m1_specializationWrapsFourQuestionDoors() {
        let json = """
        {
          "innate": [
            { "name": "深度理解与转述", "behavior": "把复杂的东西吃透再讲明白", "evidence": "印星旺", "energy": "gain" }
          ],
          "trained": [
            { "name": "快速执行", "behavior": "先做出能跑的版本", "trained_by": "创业期环境", "evidence": "财星" }
          ],
          "defensive": [
            { "name": "凡事亲力亲为", "looks_like": "靠谱", "actual_cost": "耗尽自己", "evidence": "比劫" }
          ],
          "one_leverage": "深度理解与转述——它是其他能力的放大器。"
        }
        """
        guard let content = ChapterContent.parse(json, for: .m1) else {
            return XCTFail("M1 应特化解析")
        }
        let titles = content.nodes.compactMap { node -> String? in
            guard case .section(let title, _) = node else { return nil }
            return title
        }
        XCTAssertEqual(content.nodes.count, 5, "四节 + 章末据折叠，实际:\(content.nodes)")
        XCTAssertEqual(titles, [
            "我最自然、不费力的能力是什么?",
            "哪种能力是后天环境训练出来的?",
            "哪些能力外人看着像优点，其实在消耗你?",
            "如果只能保留一项能力，是哪一项?",
        ])
        guard case .section(_, let innateChildren)? = content.nodes.first,
              case .items(let items)? = innateChildren.first else {
            return XCTFail("innate 节内应为条目卡")
        }
        XCTAssertEqual(items.first?.title, "深度理解与转述")
        guard case .section(_, let leverChildren)? = content.nodes.dropLast().last,
              case .lead(let lever)? = leverChildren.first else {
            return XCTFail("one_leverage 节内应为引言段")
        }
        XCTAssertTrue(lever.hasPrefix("深度理解"))
    }

    func test_m1_itemsReadAsProseNotAsForm() {
        // 2026-12-25:behavior 去「平时的样子」标签、直接作正文;innate 的
        // energy=gain 不再逐条重复;据收进章末。有信息量的标签照旧保留
        let json = """
        {
          "innate": [
            { "name": "看得早", "behavior": "先看出口子", "evidence": "偏财重", "energy": "gain" },
            { "name": "敢开口", "behavior": "不对就说", "evidence": "伤官透", "energy": "drain" }
          ],
          "trained": [
            { "name": "快速执行", "behavior": "先做出能跑的版本", "trained_by": "创业期环境", "evidence": "财星" }
          ],
          "defensive": [
            { "name": "亲力亲为", "looks_like": "靠谱", "actual_cost": "耗尽自己", "evidence": "比劫" }
          ]
        }
        """
        guard let content = ChapterContent.parse(json, for: .m1) else {
            return XCTFail("M1 应特化解析")
        }
        let cards = content.nodes.compactMap { node -> [ChapterItem]? in
            guard case .section(_, let children) = node, case .items(let items)? = children.first else {
                return nil
            }
            return items
        }
        guard cards.count == 3, cards[0].count == 2 else {
            return XCTFail("应有三节条目卡，实际:\(content.nodes)")
        }
        XCTAssertEqual(cards[0][0].prose, ["先看出口子"])
        XCTAssertTrue(cards[0][0].fields.isEmpty, "gain 不重复，实际:\(cards[0][0].fields)")
        XCTAssertEqual(cards[0][1].fields.map(\.label), ["做起来"], "违约的 drain 是新信息，照常显示")
        XCTAssertEqual(cards[1][0].prose, ["先做出能跑的版本"])
        XCTAssertEqual(cards[1][0].fields.map(\.label), ["怎么练出来的"])
        XCTAssertEqual(cards[2][0].fields.map(\.label), ["别人眼里的你", "你付出的"])

        guard case .evidenceFold(let notes)? = content.nodes.last else {
            return XCTFail("据应收进章末折叠，实际:\(content.nodes)")
        }
        XCTAssertEqual(notes.map(\.label), ["看得早", "敢开口", "快速执行", "亲力亲为"], "每条据标出处")
        XCTAssertEqual(notes.map(\.text), ["偏财重", "伤官透", "财星", "比劫"])
    }

    func test_m1_blankEvidenceMakesNoFold() {
        let json = """
        { "innate": [ { "name": "看得早", "behavior": "b", "evidence": " ", "energy": "gain" } ] }
        """
        guard let content = ChapterContent.parse(json, for: .m1) else {
            return XCTFail("M1 应特化解析")
        }
        XCTAssertEqual(content.nodes.count, 1, "空白的据不出折叠，实际:\(content.nodes)")
    }

    func test_m1_specializationFallsBackWithoutM1Keys() {
        // 无 M1 四键 → 特化返 nil 落回通用;M0 形态的 JSON 在通用路径照常
        // 出节(m0 键在通用路径也走问句门头,与壹章同款)
        let json = """
        { "main_axis": { "headline": "h", "body": "b", "dominant": "比肩", "secondary": "劫财", "latent": "食神", "evidence": "e" } }
        """
        guard let content = ChapterContent.parse(json, for: .m1) else {
            return XCTFail("应解析成功")
        }
        guard case .section("我的十神主线是什么?", _)? = content.nodes.first else {
            return XCTFail("通用回落应为问句门头，实际:\(content.nodes)")
        }
    }

    func test_m1_emptyArraysCountAsConsumedNotLeftover() {
        // 拍板纪律(2026-11-07):空数组算「消费过」不进 leftover——空态不是
        // 错,不该再走通用节点把键名渲染一遍
        let json = """
        {
          "innate": [ { "name": "深度理解与转述", "behavior": "b", "energy": "gain" } ],
          "trained": [],
          "defensive": []
        }
        """
        guard let content = ChapterContent.parse(json, for: .m1) else {
            return XCTFail("M1 应特化解析")
        }
        // 只有 innate 成节;trained/defensive 空数组被吞(不渲染键名也不算错)
        XCTAssertEqual(content.nodes.count, 1, "空数组不应产生节点，实际:\(content.nodes)")
        guard case .section("我最自然、不费力的能力是什么?", _)? = content.nodes.first else {
            return XCTFail("唯一节点应为 innate 问句门头，实际:\(content.nodes)")
        }
    }

    func test_m1_degenerateObjectKeyFallsToLeftoverSingleDoor() {
        // 违约形态(2026-11-07):三分类键呈对象 → 特化循环跳过、走 leftover
        // 通用渲染——单层问句门头,不得再包一层同题门头(双重门头回归锁)
        let json = """
        {
          "innate": { "name": "深度理解与转述", "behavior": "b" },
          "trained": [ { "name": "快速执行", "behavior": "b", "trained_by": "e", "evidence": "e" } ]
        }
        """
        guard let content = ChapterContent.parse(json, for: .m1) else {
            return XCTFail("trained 成节，应特化解析成功")
        }
        XCTAssertEqual(content.nodes.count, 3, "两节 + 章末据折叠，实际:\(content.nodes)")
        guard case .section("哪种能力是后天环境训练出来的?", _)? = content.nodes.first else {
            return XCTFail("trained 数组应走特化门头，实际:\(content.nodes)")
        }
        guard case .section("我最自然、不费力的能力是什么?", let children)? = content.nodes.dropLast().last else {
            return XCTFail("innate 对象应走 leftover 单层问句门头，实际:\(content.nodes)")
        }
        XCTAssertFalse(children.contains { node in
            if case .section = node { return true }
            return false
        }, "对象形态子层不得再嵌同题 section(双重门头)，实际:\(children)")
    }

    // MARK: - M4 精力曲线(2026-11-19 伍章问句门头+无标签 prose)
    func test_m4_specializationWrapsFiveQuestionDoors() {
        let json = """
        {
          "battery_type": { "type": "爬坡", "evidence": "印星通关", "charge_pattern": "独处半天、睡饱，劲就回来", "drain_pattern": "连续三天高强度对外，必掉" },
          "imbalance_risks": [
            { "system": "睡眠", "trigger": "连续三天以上高强度对外沟通", "early_sign": "早上醒来看手机" }
          ],
          "recovery_levers": [
            { "action": "中午独处半小时", "why_it_works_for_you": "印星回血", "cost": "low" }
          ],
          "reset_7day": [
            { "day": 1, "focus": "睡眠时点", "action": "23 点前躺下" }
          ],
          "weekly_maintenance": ["每周留一个无安排的半天"]
        }
        """
        guard let content = ChapterContent.parse(json, for: .m4) else {
            return XCTFail("M4 应特化解析")
        }
        let titles = content.nodes.compactMap { node -> String? in
            guard case .section(let title, _) = node else { return nil }
            return title
        }
        XCTAssertEqual(titles, [
            "什么时候状态最好，什么时候最差?",
            "怎么会从高分掉下来?",
            "累了怎么缓过来?",
            "掉进低谷，怎么爬出来?",
            "怎么少掉进低谷?",
        ])
        // battery_type 节:charge/drain 走无标签 prose(text 同款机制),
        // 类型留键值行、据进章末折叠——「小节内容直接说」拍板的排版锁定
        guard case .section(_, let batteryChildren)? = content.nodes.first else {
            return XCTFail("battery_type 应为问句门头")
        }
        XCTAssertEqual(batteryChildren.count, 3)
        guard case .lead(let charge)? = batteryChildren.first else {
            return XCTFail("charge_pattern 应为无标签引言段")
        }
        XCTAssertTrue(charge.hasPrefix("独处半天"))
        guard case .fields(let batteryFields)? = batteryChildren.last else {
            return XCTFail("类型应留键值行")
        }
        XCTAssertEqual(batteryFields.map(\.label), ["类型"])
        // 其余四节均为「问句门头 + 条目卡/条目列」
        guard case .evidenceFold(let notes)? = content.nodes.last else {
            return XCTFail("据应收进章末折叠，实际:\(content.nodes)")
        }
        // 键值组的据没有条目题可用,出处写该节短名词,不写整句问句
        XCTAssertEqual(notes, [ChapterNote(label: "高分低谷", text: "印星通关")])
        guard case .section(_, let weeklyChildren)? = content.nodes.dropLast().last,
              case .bullets(let weekly)? = weeklyChildren.first else {
            return XCTFail("weekly_maintenance 节内应为条目列")
        }
        XCTAssertEqual(weekly, ["每周留一个无安排的半天"])
    }

    func test_m4_specializationFallsBackWithoutQuestionArrays() {
        // 无问题表内数组 → 装配返 nil 落回通用;battery_type 对象在通用路径
        // 照样获得问句门头,charge/drain 同样走无标签 prose
        let json = """
        { "battery_type": { "type": "波动", "evidence": "水火交战", "charge_pattern": "换环境当天", "drain_pattern": "无事可做超过两天" } }
        """
        guard let content = ChapterContent.parse(json, for: .m4) else {
            return XCTFail("应解析成功")
        }
        guard case .section("什么时候状态最好，什么时候最差?", let children)? = content.nodes.first,
              case .lead(let charge)? = children.first else {
            return XCTFail("通用回落应为问句门头+无标签 prose，实际:\(content.nodes)")
        }
        XCTAssertEqual(charge, "换环境当天")
    }

    func test_m4_dayNumberBecomesTitle() {
        let json = """
        {
          "reset_7day": [
            { "day": 1, "focus": "睡眠时点", "action": "23 点前躺下" },
            { "day": 2, "focus": "信息节食", "action": "上午不刷热点" }
          ]
        }
        """
        guard let content = ChapterContent.parse(json) else {
            return XCTFail("M4 样例应解析成功")
        }
        guard case .items(let items) = content.nodes[0] else {
            return XCTFail("reset_7day 应为条目卡，实际:\(content.nodes[0])")
        }
        XCTAssertEqual(items[0].title, "第 1 天")
        XCTAssertEqual(items[0].fields.map(\.label), ["重点", "怎么做"])
    }

    // MARK: - 字符串数组 → 条目列;顶层注 → 小字注

    func test_stringArrayBecomesBullets() {
        let json = """
        { "early_warnings": ["开始讨好难缠的人", "作息漂移", "只做熟悉的杂活"],
          "medical_note": "若症状持续加重，请就医" }
        """
        guard let content = ChapterContent.parse(json) else {
            return XCTFail("M2/M4 混合样例应解析成功")
        }
        guard case .bullets(let bullets) = content.nodes[0] else {
            return XCTFail("early_warnings 应为条目列，实际:\(content.nodes[0])")
        }
        XCTAssertEqual(bullets.count, 3)
        guard case .note(let label, let text) = content.nodes[1] else {
            return XCTFail("medical_note 应为小字注，实际:\(content.nodes[1])")
        }
        XCTAssertEqual(label, "提醒")
        XCTAssertTrue(text.contains("就医"))
    }

    // MARK: - 容错

    func test_proseTextReturnsNil() {
        let prose = "你的天赋能力在深度理解与转述——印星旺的人擅长把复杂的东西吃透再讲明白。"
        XCTAssertNil(ChapterContent.parse(prose))
    }

    func test_codeFenceWrappedJsonParses() {
        let fenced = """
        ```json
        { "one_leverage": "把理解力产品化" }
        ```
        """
        guard case .lead("把理解力产品化")? = ChapterContent.parse(fenced)?.nodes.first else {
            return XCTFail("围栏包裹的 JSON 应剥围栏后解析")
        }
    }

    func test_trailingGarbageReturnsNil() {
        XCTAssertNil(ChapterContent.parse("{ \"a\": 1 } 以上就是分析。"))
    }

    func test_unicodeAndEscapeSequences() {
        let json = "{ \"text\": \"引号\\\"换行\\n\\u4e2d\\u6587\" }"
        guard case .lead(let s)? = ChapterContent.parse(json)?.nodes.first else {
            return XCTFail("转义样例应解析成功")
        }
        XCTAssertEqual(s, "引号\"换行\n中文")
    }

    // MARK: - 标签兜底

    func test_unknownKeyFallsBackToRawKey() {
        // 未登记 key:小节题/字段标签原样透出(schema 外防御,不静默丢字段)
        let json = "{ \"group\": { \"surprise_key\": \"值\" } }"
        guard case .section(let title, let children)? = ChapterContent.parse(json)?.nodes.first,
              case .fields(let fields)? = children.first else {
            return XCTFail("未知 key 对象仍应解析为小节+键值组")
        }
        XCTAssertEqual(title, "group")
        XCTAssertEqual(fields.first?.label, "surprise_key")
        XCTAssertNil(ChapterContent.labels["surprise_key"])
    }

    // MARK: - looksLikeJSON(2026-10-01 阅读页最后防线:parse 失败 + JSON 形态 → 异常态)

    func test_looksLikeJSON_trueForJSONForms() {
        XCTAssertTrue(ChapterContent.looksLikeJSON("{ \"structure_fingerprint\": \"x\" }"))
        // 09-27 事故形态:max_tokens 截断的半截 JSON
        XCTAssertTrue(ChapterContent.looksLikeJSON("{\n  \"looks_like\": \"To outsiders"))
        XCTAssertTrue(ChapterContent.looksLikeJSON("[{\"day\": 1}]"))
        XCTAssertTrue(ChapterContent.looksLikeJSON("```json\n{ \"a\": \"b\" }\n```"), "围栏形态应剥围栏后判定")
        XCTAssertTrue(ChapterContent.looksLikeJSON("  \n{ \"a\": 1 }"), "前导空白不影响判定")
    }

    func test_looksLikeJSON_falseForProseAndEmpty() {
        XCTAssertFalse(ChapterContent.looksLikeJSON("这是一段散文解读。"))
        XCTAssertFalse(ChapterContent.looksLikeJSON("2026 年运势:先立住成果，再放大协作。"))
        XCTAssertFalse(ChapterContent.looksLikeJSON(""))
        XCTAssertFalse(ChapterContent.looksLikeJSON("   "))
    }

    // MARK: - text 主散文体无标签(2026-10-11 EN 外评)

    func test_scalarObjectTextKeyRendersAsLeadNotLabeledField() {
        // "Body/正文" 数据腔标签修复:全标量对象里的 text 按引言段落排版,
        // 不打字段标签;其余标量键照旧键值行(混结构路径本就 .lead)。
        let json = """
        { "capability_source": { "text": "你最强的时刻，是硬需求递到手上的时候。", "evidence": "七杀重(6)——月支酉金当令。" } }
        """
        guard case .section(_, let children)? = ChapterContent.parse(json)?.nodes.first,
              case .lead(let prose)? = children.first,
              case .fields(let fields)? = children.last else {
            return XCTFail("text 应为引言段 + 其余键值组，实际: \(String(describing: ChapterContent.parse(json)?.nodes))")
        }
        XCTAssertTrue(prose.contains("硬需求"), "text 值按引言段落全文呈现")
        XCTAssertEqual(fields.map(\.label), ["据"], "text 不再占用字段标签位")
    }

    func test_nonStringTextKeyFallsBackToFieldNotDropped() {
        // 违约输出防御:text 值为 number/null 时不转引言段,但也不静默丢弃
        // ——回落键值行(label 未登记 → 裸 key 透出,对齐未知 key 约定)。
        let json = """
        { "capability_source": { "text": 5, "evidence": "七杀重。" } }
        """
        guard case .section(_, let children)? = ChapterContent.parse(json)?.nodes.first,
              case .fields(let fields)? = children.first else {
            return XCTFail("非 string text 应回落键值组，实际: \(String(describing: ChapterContent.parse(json)?.nodes))")
        }
        XCTAssertEqual(fields.count, 2, "number text 不消失")
        XCTAssertTrue(fields.contains { $0.label == "text" && $0.value == "5" }, "裸 key + 原值透出")
    }

    // MARK: - M0 v9 白话结论层(2026-10-14,plan docs/命书M0白话结论层-plan.md S3)

    private static let m0V9JSON = """
    {
      "main_axis": {
        "headline": "压力推着你走，你靠「学规矩、攒资历」接住它。",
        "body": "主导是七杀，也就是外部压力和硬要求;其次是正印，也就是体系、资质和靠山。",
        "dominant": "七杀、劫财(并列最重)",
        "secondary": "正印",
        "latent": "伤官、偏财",
        "evidence": "七杀与劫财并列最重(各 6)。"
      },
      "core_loop": {
        "headline": "扛压 → 沉淀 → 扛更大的压。",
        "from": "七杀",
        "to": "正印",
        "flow": "每次被逼着解决难题，你都会把它变成一套方法或一份资历。",
        "driver": "日主庚金偏旺，官杀旺而有印星化之。",
        "leak": "不爱表现。约 32 岁起的那十年，表达会变得容易。",
        "evidence": "月柱辛丑，日支午藏丁火正官。"
      },
      "structure_type": { "name": "被逼出来的专业型", "one_line": "分量靠一件件扛下来的事攒出来。" },
      "capability_source": {
        "headline": "最强在「给你一个难题，并让你自己搭体系」的时候;最弱在要你公开展示、自己推销自己的时候。",
        "text": "比如接手一个没人碰过的烂摊子，你会先把它拆成一块块可管的小事。",
        "evidence": "七杀权重 6，与劫财并列最重。"
      },
      "structure_fingerprint": "杀劫并列，以规矩和资历承压"
    }
    """

    func test_m0_v9AssemblesThreeLayers() {
        guard let content = ChapterContent.parse(Self.m0V9JSON, for: .m0) else {
            return XCTFail("v9 形态应特化解析成功")
        }
        // 阅读序:四节短名(主线/核心循环/结构类型/能力来源)/ 据(D6:无运转概括)。
        // 2026-12-25:v9 节名从整句问句改短名词——每节已有白话结论句当标题
        XCTAssertEqual(content.nodes.count, 5)

        guard case .section("主线", let mainChildren) = content.nodes[0] else {
            return XCTFail("首节点应为「主线」，实际:\(content.nodes[0])")
        }
        // 2026-11-28 排版改版:结论句 → 十神分层表 → 展开(分层不再进据 fold)
        guard mainChildren.count == 3,
              case .headline(let mainHeadline) = mainChildren[0],
              case .layers(let layers) = mainChildren[1],
              case .lead(let mainBody) = mainChildren[2] else {
            return XCTFail("主线应为 结论句→分层表→展开 三层，实际:\(mainChildren)")
        }
        XCTAssertTrue(mainHeadline.contains("压力推着你走"))
        XCTAssertTrue(mainBody.contains("七杀"))
        XCTAssertEqual(layers, [
            ChapterLayer(role: "主导", names: ["七杀", "劫财"], termKeys: ["七杀", "劫财"], tied: true),
            ChapterLayer(role: "次要", names: ["正印"], termKeys: ["正印"], tied: false),
            ChapterLayer(role: "潜伏", names: ["伤官", "偏财"], termKeys: ["伤官", "偏财"], tied: false),
        ])

        guard case .section("反复走的圈", let loopChildren) = content.nodes[1] else {
            return XCTFail("次节点应为「反复走的圈」")
        }
        guard case .headline(let loopHeadline)? = loopChildren.first else {
            return XCTFail("循环首子节点应为结论句，实际:\(loopChildren)")
        }
        XCTAssertTrue(loopHeadline.contains("扛压"))
        let loopProse = loopChildren.dropFirst().compactMap { node -> String? in
            if case .lead(let s) = node { return s }
            return nil
        }
        XCTAssertEqual(loopProse.count, 2, "flow/leak 应为两段散文，不带「流向/损耗」小标签")
        XCTAssertTrue(loopProse[0].contains("方法"), "flow 在前")
        XCTAssertTrue(loopProse[1].contains("32 岁"), "leak 在后")
        XCTAssertFalse(loopChildren.contains {
            if case .inlineLabel = $0 { return true }
            return false
        }, "v9 循环节不得出现行内标签段")

        guard case .section("结构类型", let typeChildren) = content.nodes[2] else {
            return XCTFail("第三节点应为「结构类型」")
        }
        guard case .headline(let name)? = typeChildren.first else {
            return XCTFail("name 应作结论句(无「名称 ·」标签)，实际:\(typeChildren)")
        }
        XCTAssertEqual(name, "被逼出来的专业型")
        guard case .lead(let oneLine)? = typeChildren.dropFirst().first else {
            return XCTFail("one_line 应作展开段")
        }
        XCTAssertTrue(oneLine.contains("攒出来"))

        guard case .section("能力来源", let capChildren) = content.nodes[3] else {
            return XCTFail("第四节点应为「能力来源」")
        }
        guard case .headline(let capHeadline)? = capChildren.first,
              case .lead(let capText)? = capChildren.dropFirst().first else {
            return XCTFail("能力来源应为 结论句→展开 两层，实际:\(capChildren)")
        }
        XCTAssertTrue(capHeadline.contains("最强在"))
        XCTAssertTrue(capText.contains("烂摊子"))

        // 据 fold 固定序:起止 → 驱动 → 各节 evidence(分层已上移为分层表,
        // 据里不再重复)
        guard case .evidenceFold(let notes) = content.nodes[4] else {
            return XCTFail("末节点应为据折叠，实际:\(content.nodes[4])")
        }
        XCTAssertEqual(notes.count, 5)
        XCTAssertEqual(notes[0].label, "反复走的圈")
        XCTAssertEqual(notes[0].text, "起点 七杀　终点 正印")
        XCTAssertEqual(notes[1].label, "驱动")
        XCTAssertEqual(notes[2].label, "主线", "evidence 段开始")
        XCTAssertEqual(notes[3].label, "反复走的圈")
        XCTAssertEqual(notes[4].label, "能力来源")
    }

    func test_m0_v9FingerprintHidden() {
        // D6:v9 不展示 structure_fingerprint(仍产出,下游链式照常继承);
        // v7 的运转概括引言段由既有 test_m0_moduleAssemblesInlineLabels 锁定
        guard let content = ChapterContent.parse(Self.m0V9JSON, for: .m0) else {
            return XCTFail("v9 形态应特化解析成功")
        }
        XCTAssertFalse(content.nodes.contains { node in
            if case .lead(let s) = node { return s.contains("承压") }
            return false
        }, "v9 顶层不得出现运转概括引言段")
    }

    func test_m0_v9MissingSectionHeadlineStillRendersSection() {
        // 某节缺 headline:该节照常渲染其余字段,不丢内容(plan S3-5)
        let json = """
        {
          "main_axis": { "headline": "压力推着你走。", "body": "主导是七杀，也就是外部压力。" },
          "core_loop": { "from": "七杀", "to": "正印", "flow": "压力被吸收为方法。" },
          "capability_source": { "text": "你最强的时刻，是硬需求递到手上的时候。" }
        }
        """
        guard let content = ChapterContent.parse(json, for: .m0) else {
            return XCTFail("缺 headline 的 v9 形态(main_axis 有 headline)仍应特化")
        }
        guard content.nodes.count > 1,
              case .section("反复走的圈", let loopChildren) = content.nodes[1] else {
            return XCTFail("反复走的圈节应在，实际:\(content.nodes)")
        }
        XCTAssertTrue(loopChildren.contains {
            if case .lead(let s) = $0 { return s.contains("压力被吸收") }
            return false
        }, "flow 不得因缺 headline 丢失")
        guard content.nodes.count > 2,
              case .section("能力来源", let capChildren) = content.nodes[2] else {
            return XCTFail("能力来源节应在")
        }
        XCTAssertTrue(capChildren.contains {
            if case .lead(let s) = $0 { return s.contains("硬需求") }
            return false
        }, "text 不得因缺 headline 丢失")
        // 起止行仍进据 fold
        guard case .evidenceFold(let notes)? = content.nodes.last else {
            return XCTFail("据折叠应在")
        }
        XCTAssertTrue(notes.contains { $0.text.contains("起点 七杀") })
    }

    func test_m0_v9PartialLayersSkipMissingColumn() {
        // 分层表:缺的层跳过,不出「主导 —」空栏
        let json = """
        {
          "main_axis": { "headline": "机会推着你走。", "secondary": "食神", "latent": "比肩" },
          "core_loop": { "headline": "看见 → 做出 → 再看。" }
        }
        """
        guard let content = ChapterContent.parse(json, for: .m0),
              case .section(_, let mainChildren)? = content.nodes.first,
              case .layers(let layers)? = mainChildren.dropFirst().first else {
            return XCTFail("应解析出分层表")
        }
        XCTAssertEqual(layers.map(\.role), ["次要", "潜伏"], "缺 dominant 不占位")
        XCTAssertFalse(content.nodes.contains {
            if case .evidenceFold = $0 { return true }
            return false
        }, "分层已成格且无其他据 → 不出空据折叠")
    }

    func test_m0_v9NonNameLayersFallBackToFoldLine() {
        // 老缓存/违约:分层值是长句(非纯十神名)→ 不成格,照旧进据 fold 首行
        // fixture 须含 core_loop:m0Nodes 入口 guard 要求 main_axis 与
        // core_loop 都是对象才走特化路径(60f3a2e 写此用例时漏了,
        // 缺它整条特化路径被 guard 拒绝、走通用渲染,断言必挂)。
        // 真实契约(main_axis/core_loop 均为 REQUIRED)本就两者齐出。
        let json = """
        {
          "main_axis": {
            "headline": "压力推着你走。",
            "body": "主导是七杀。",
            "dominant": "七杀，权重最高，月干透出",
            "secondary": "正印"
          },
          "core_loop": {
            "headline": "看见 → 做出 → 再看。"
          }
        }
        """
        guard let content = ChapterContent.parse(json, for: .m0),
              case .section(_, let mainChildren)? = content.nodes.first,
              case .evidenceFold(let notes)? = content.nodes.last else {
            return XCTFail("应解析出主线节 + 据折叠")
        }
        XCTAssertFalse(mainChildren.contains {
            if case .layers = $0 { return true }
            return false
        }, "任一层不识别 → 整组不成格(不半格半句)")
        XCTAssertEqual(notes.first?.text, "主导 七杀，权重最高，月干透出 · 次要 正印")
    }

    func test_parseLayer_tieMarkersAndLanguages() {
        XCTAssertEqual(
            ChapterContent.parseLayer(role: "主导", raw: "七杀、正官（并列最重）"),
            ChapterLayer(role: "主导", names: ["七杀", "正官"], termKeys: ["七杀", "正官"], tied: true))
        XCTAssertEqual(
            ChapterContent.parseLayer(role: "主導", raw: "七殺、劫財（並列最重）"),
            ChapterLayer(role: "主導", names: ["七殺", "劫財"], termKeys: ["七杀", "劫财"], tied: true),
            "zh-hant 写法识别并映射到稳定 id")
        XCTAssertEqual(
            ChapterContent.parseLayer(role: "Dominant", raw: "Seven Killings, Rob Wealth (jointly heaviest)"),
            ChapterLayer(role: "Dominant", names: ["Seven Killings", "Rob Wealth"],
                         termKeys: ["七杀", "劫财"], tied: true),
            "en 写法识别(大小写不敏感)")
        XCTAssertEqual(
            ChapterContent.parseLayer(role: "潜伏", raw: " 正财 "),
            ChapterLayer(role: "潜伏", names: ["正财"], termKeys: ["正财"], tied: false))
        XCTAssertNil(ChapterContent.parseLayer(role: "主导", raw: "七杀为主"), "非十神名 → nil")
        XCTAssertNil(ChapterContent.parseLayer(role: "主导", raw: "（并列最重）"), "只有括注 → nil")
    }

    func test_m0_v9ExtraKeysNotSilentlyDropped() {
        // v9 兜底口径与 v7 相同:未消费键走通用节点(内容不丢)
        let json = """
        {
          "main_axis": {
            "headline": "压力推着你走。",
            "body": "主导是七杀，也就是外部压力。",
            "extra_note": "schema 外的键"
          },
          "core_loop": { "headline": "扛压 → 沉淀。" }
        }
        """
        guard let content = ChapterContent.parse(json, for: .m0),
              case .section("主线", let mainChildren)? = content.nodes.first else {
            return XCTFail("v9 应解析成功")
        }
        XCTAssertTrue(mainChildren.contains {
            if case .lead(let s) = $0 { return s == "schema 外的键" }
            return false
        }, "schema 外的键应走通用引言段渲染(v7 同款兜底)，不静默丢")
    }

    // MARK: - 段落拆分与结论句章判定(A′ 2026-10-21,plan
    // docs/命书阅读页段落排版A′-plan.md S1)

    func test_headlineDisplayText_keepsArrowWithNextWord() {
        // 折行时「→」跟着后一个词走;其余空格仍可断行
        XCTAssertEqual(
            ChapterContent.headlineDisplayText("You spot → you go"),
            "You spot →\u{00A0}you go")
        XCTAssertEqual(ChapterContent.headlineDisplayText("机会拉着你走。"), "机会拉着你走。")
    }

    func test_chapterPosition_chineseNumerals() {
        XCTAssertEqual(L10n.DeepChain.chapterPosition(2, of: 8), "第二章 · 共八章")
    }

    func test_leadParagraphs_splitsOnAllNewlineForms() {
        // \n\n / \n / 首尾空行混合:非空行各成一段,空行忽略
        XCTAssertEqual(
            ChapterContent.leadParagraphs("\n第一段。\n\n第二段:代价。\n第三段:怎么做。\n\n"),
            ["第一段。", "第二段:代价。", "第三段:怎么做。"])
        // CRLF 也按换行拆(行尾 \r 随空白裁掉)
        XCTAssertEqual(
            ChapterContent.leadParagraphs("段一\r\n\r\n段二"),
            ["段一", "段二"])
        // 单段无换行:原样一段
        XCTAssertEqual(ChapterContent.leadParagraphs("只有一段。"), ["只有一段。"])
    }

    func test_leadParagraphs_neverEmitsIndentPrefixOrEmptyGap() {
        // A′ 起正文不再有全角空格首行缩进(段与段靠间距分层);连续空行
        // 不产生额外空隙(空段全部过滤);全空白文本 → 空数组
        let paragraphs = ChapterContent.leadParagraphs("  段一  \n \n\n段二\n\t\n")
        XCTAssertEqual(paragraphs, ["段一", "段二"])
        XCTAssertFalse(paragraphs.contains { $0.hasPrefix("　　") },
                       "不得出现全角空格首行缩进前缀")
        XCTAssertEqual(ChapterContent.leadParagraphs("  \n\n \n\t"), [])
    }

    // MARK: - TASK-38.8 空白结论句

    /// 递归收集所有 `.headline` 节点的文字与所有 `.lead` 文字。
    private func headlinesAndLeads(_ nodes: [ChapterNode]) -> (headlines: [String], leads: [String]) {
        var headlines: [String] = []
        var leads: [String] = []
        func walk(_ list: [ChapterNode]) {
            for node in list {
                switch node {
                case .headline(let text): headlines.append(text)
                case .lead(let text): leads.append(text)
                case .section(_, let children): walk(children)
                default: break
                }
            }
        }
        walk(nodes)
        return (headlines, leads)
    }

    func test_m0_v9BlankMainHeadlineMakesNoHeadlineNode_openingHeadlineNil() {
        // TASK-38.8:main_axis.headline 是 "  " → 不生成 .headline 节点(否则付费墙上
        // 是「你的主线:」后面空着,阅读页渲染一个空的大字结论);有 headline 键仍走 v9
        let json = """
        {
          "main_axis": { "headline": "  ", "dominant": "七杀", "secondary": "正印",
            "latent": "伤官", "body": "展开段。" },
          "core_loop": { "headline": "扛压 → 沉淀。", "from": "七杀", "to": "正印", "flow": "流。" }
        }
        """
        guard let content = ChapterContent.parse(json, for: .m0) else {
            return XCTFail("有 headline 键的 v9 形态应特化解析成功")
        }
        XCTAssertNil(content.openingHeadline, "空白结论句 → 开篇结论句取不到")
        guard case .section(_, let mainChildren)? = content.nodes.first else {
            return XCTFail("首节应是 main_axis,实际 \(content.nodes)")
        }
        if case .headline? = mainChildren.first {
            XCTFail("空白 headline 不得生成 .headline 节点,实际 \(mainChildren)")
        }
        // 其余内容不丢:分层表与展开段照常
        XCTAssertTrue(mainChildren.contains { if case .layers = $0 { return true }; return false },
                      "分层表照常产出,实际 \(mainChildren)")
        let collected = headlinesAndLeads(content.nodes)
        XCTAssertEqual(collected.headlines, ["扛压 → 沉淀。"], "只留下有字的结论句")
        XCTAssertTrue(collected.leads.contains("展开段。"), "body 不因 headline 空白而丢失")
    }

    func test_m0_v9BlankHeadlinesEverywhereCreateNoHeadlineNode() {
        // 四处会生成结论句的键全部空白 → 章内没有 .headline(containsHeadline=false,
        // 阅读页按无结论句的老口径渲染),各节其余内容照旧
        let json = """
        {
          "main_axis": { "headline": " ", "dominant": "七杀", "body": "主线展开。" },
          "core_loop": { "headline": "\n", "from": "七杀", "to": "正印", "flow": "流。" },
          "structure_type": { "name": "\t", "one_line": "一句。" },
          "capability_source": { "headline": " \n ", "text": "能力展开。" }
        }
        """
        guard let content = ChapterContent.parse(json, for: .m0) else {
            return XCTFail("有 headline 键的 v9 形态应特化解析成功")
        }
        XCTAssertFalse(content.containsHeadline, "四处结论句都空白 → 章内无 .headline")
        XCTAssertNil(content.openingHeadline)
        let collected = headlinesAndLeads(content.nodes)
        XCTAssertTrue(collected.headlines.isEmpty, "实际 \(collected.headlines)")
        for text in ["主线展开。", "流。", "一句。", "能力展开。"] {
            XCTAssertTrue(collected.leads.contains(text), "「\(text)」不得丢失")
        }
    }

    func test_containsHeadline_falseForV7Cache_trueForV9() {
        // 「节名降为短标签、结论句当节标题」只随「章内含 .headline」启用;
        // v7/v8 老缓存(无 headline)containsHeadline=false → 问句自己就是节标题
        let v7 = """
        {
          "main_axis": { "dominant": "七杀", "secondary": "正印", "latent": "伤官",
            "evidence": "七杀 6" },
          "core_loop": { "from": "七杀", "to": "正印", "flow": "压力被吸收为方法",
            "driver": "日主庚金偏旺", "leak": "输出通道窄", "evidence": "水透出计数为 0" }
        }
        """
        guard let v7Content = ChapterContent.parse(v7, for: .m0) else {
            return XCTFail("v7 老缓存形态应解析成功")
        }
        XCTAssertFalse(v7Content.containsHeadline,
                       "v7/v8 无 headline → 小节样式与节间距照旧")

        guard let v9Content = ChapterContent.parse(Self.m0V9JSON, for: .m0) else {
            return XCTFail("v9 形态应解析成功")
        }
        XCTAssertTrue(v9Content.containsHeadline,
                      "v9+ 含结论句(headline 是小节子节点，须递归命中)")
    }

    func test_containsHeadline_trueEvenWhenSomeSectionMissesHeadline() {
        // 小标按整章判定(2026-10-21 review 修订):模型偶发漏写某节 headline
        // (v10 实测漏过 capability_source.headline)——只要章内还有任一节
        // 结论句,containsHeadline 仍为 true,本章所有小节统一小标,
        // 不得回退 20pt 大标题造成同章两种样式混排。
        let json = """
        {
          "main_axis": { "headline": "压力推着你走。", "body": "主导是七杀。" },
          "core_loop": { "headline": "扛压 → 沉淀。", "from": "七杀", "to": "正印",
            "flow": "压力被吸收为方法。", "leak": "不爱表现。\\n约 32 岁起的那十年，表达变易。\\n眼下可以多讲过程。" },
          "capability_source": { "text": "你最强的时刻，是硬需求递到手上的时候。" }
        }
        """
        guard let content = ChapterContent.parse(json, for: .m0) else {
            return XCTFail("漏写一节 headline 的 v9 形态应解析成功")
        }
        XCTAssertTrue(content.containsHeadline,
                      "任一节有结论句即整章小标(漏写节不回退大标题)")
    }
}
