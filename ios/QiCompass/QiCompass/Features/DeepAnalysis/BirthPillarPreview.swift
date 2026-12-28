import SwiftUI

/// 日期弹层里的「实时读数」:表盘滚到哪一天,就读出那天的年 / 月 / 日三柱与生肖
/// (2026-12-28,学 Lapse / corner「滚轮上方实时出结果」)。
///
/// **只是预览,不是排盘**:全局约束「所有排盘走后端 lunar_python,客户端不做历法计算」——
/// 数据来自 `SolarTermTable`(tools/export_ios_solar_terms.py 用后端同款 lunar_python 生成,
/// `tools/check.py` 的 ios-solar-terms 项守着不漂移),这里只做公历日数差与查表;
/// 真正的四柱仍以后端响应为准。
///
/// 与后端口径的边界(`bazi_engine.calculate` 第 2 步):后端把出生地钟面(经真太阳时修正)
/// 直接喂给 lunar_python,lunar_python 拿它和**北京时间**的节气时刻比较。本查表照同一口径
/// 比较钟面与节气表;差别只在真太阳时修正量客户端不算,所以交节时刻 ±`boundaryMinutes`
/// 内、或时辰未知的交节日,年 / 月柱按「交界」显示(立春日两侧候选都给;其余交节日取
/// 交节后的月柱并标「节气日」),不替后端下结论——与 S08 立春降级态同一纪律。
struct BirthPillarPreview: Equatable {
    /// 某一柱的查表结果。
    enum Pillar: Equatable {
        /// 定值;`termDay` = 落在交节日(月柱取交节后的那个,界面标「节气日」)。
        case fixed(index: Int, termDay: Bool = false)
        /// 立春交界:前后两个候选的六十甲子序号。
        case boundary(before: Int, after: Int)

        /// 定值时的干支(如「乙亥」);交界 → nil。
        var ganzhi: String? {
            if case .fixed(let index, _) = self { return SolarTermTable.ganzhi60[index] }
            return nil
        }
    }

    let year: Pillar
    let month: Pillar
    let day: Pillar

    /// 生肖英文名(对齐 `Zodiac_*.imageset` / `ZodiacHelper`);年柱交界 → nil(不猜)。
    var zodiac: String? {
        guard let ganzhi = year.ganzhi else { return nil }
        return ZodiacHelper.zodiacName(forZhi: String(ganzhi.dropFirst()))
    }

    /// 年柱天干的五行(标题「属猪 / Wood Pig」用,与反馈屏 `revealTitle` 同一口径);交界 → nil。
    var yearGanElement: String? {
        year.ganzhi.flatMap { ElementColors.ofGan(String($0.prefix(1))) }
    }

    // MARK: - 查表

    /// 离交节时刻不足这个半宽(分钟)就按交界处理:盖住中国境内真太阳时修正量
    /// (经度差 ±20 分钟 + 均时差 ±16 分钟);西域 / 海外更宽,排盘后才知道。
    static let boundaryMinutes = 180

    /// 按出生地钟面查表。
    /// - Parameters:
    ///   - time: 已知时刻(出生地钟面时分);时辰未知传 nil——交节日整日按交界处理。
    ///     23 点后日柱进次日(setSect(1),与后端同规则;22–23 点真太阳时翻日的边角不在这里猜)。
    /// - Returns: 公历年超出 `SolarTermTable` 范围(1900 年立春前 / 2100 年后)→ nil,界面不显示预览;
    ///   日柱查不了(公历组件造不出日期,理论不可达——输入来自系统日期表盘)→ 记 error 后同样 nil,
    ///   不拿 0 位甲子冒充(禁止用默认值掩盖失败)。
    static func resolve(year: Int, month: Int, day: Int, time: (hour: Int, minute: Int)?) -> BirthPillarPreview? {
        guard (1...12).contains(month), day >= 1, let rows = SolarTermTable.yearRows else { return nil }
        guard (SolarTermTable.firstYear...SolarTermTable.lastYear).contains(year) else { return nil }
        let thisYear = rows[year - SolarTermTable.firstYear]
        let previousYear = year - 1 >= SolarTermTable.firstYear ? rows[year - 1 - SolarTermTable.firstYear] : nil
        let dateKey = (month, day)
        let minutes = time.map { $0.hour * 60 + $0.minute }
        guard let dayPillar = Self.dayPillar(year: year, month: month, day: day, time: time) else { return nil }

        /// 与某一节的相对位置:−1 节前 / +1 节后 / 0 交界(同一天且时辰未知或离交节不足半宽)。
        func side(of jie: SolarTermTable.Jie) -> Int {
            if dateKey < (jie.month, jie.day) { return -1 }
            if dateKey > (jie.month, jie.day) { return 1 }
            guard let minutes else { return 0 }
            let diff = minutes - (jie.hour * 60 + jie.minute)
            return abs(diff) < Self.boundaryMinutes ? 0 : (diff > 0 ? 1 : -1)
        }

        // 年柱:以立春(下标 1)分年
        let lichun = thisYear.jie[1]
        let yearPillar: Pillar
        switch side(of: lichun) {
        case 0:
            // 立春交界日:年、月同时换,两侧候选都给。1900 年立春日前一年不在表里 → 查不了
            guard let previousYear else { return nil }
            yearPillar = .boundary(before: previousYear.yearIndex, after: thisYear.yearIndex)
            // 立春前的月 = 当年小寒起的那个月(丑月),不是上一年的大雪(子月)
            return BirthPillarPreview(
                year: yearPillar,
                month: .boundary(before: thisYear.jie[0].monthIndex, after: lichun.monthIndex),
                day: dayPillar)
        case -1:
            guard let previousYear else { return nil }
            yearPillar = .fixed(index: previousYear.yearIndex)
        default:
            yearPillar = .fixed(index: thisYear.yearIndex)
        }

        // 月柱:最后一个不晚于当天的节;年初小寒前用上一年大雪
        let monthPillar: Pillar
        if let jie = thisYear.jie.reversed().first(where: { side(of: $0) >= 0 }) {
            monthPillar = side(of: jie) == 0
                ? .fixed(index: jie.monthIndex, termDay: true)   // 非立春的交节日:取交节后的,标节气日
                : .fixed(index: jie.monthIndex)
        } else {
            guard let previousYear else { return nil }
            monthPillar = .fixed(index: previousYear.jie[11].monthIndex)
        }

        return BirthPillarPreview(year: yearPillar, month: monthPillar, day: dayPillar)
    }

    /// 日柱;公历组件造不出日期(`Calendar.date(from:)` 返回 nil,理论不可达)→ 记 error 后 nil,
    /// 调用方不显示预览——不拿 0 位甲子冒充。出生日期属个人信息,日志按 private 插值。
    private static func dayPillar(year: Int, month: Int, day: Int, time: (hour: Int, minute: Int)?) -> Pillar? {
        let lateNight = time.map { $0.hour >= 23 } ?? false
        guard let index = SolarTermTable.dayIndex(year: year, month: month, day: day, lateNight: lateNight) else {
            AppLogger.app.error("op=birthPillarPreview.dayIndex failed y=\(year, privacy: .private) m=\(month, privacy: .private) d=\(day, privacy: .private)")
            return nil
        }
        return .fixed(index: index)
    }

    /// 人格文案的前半句(人格句以「;」/「. 」分成两半,这里只取第一半给预览行收尾;没有分隔符就整句)。
    static func personalityLead(forZodiac zodiac: String) -> String {
        let text = ZodiacHelper.personalityText(forZodiac: zodiac)
        let cuts = ["；", "; ", ". "].compactMap { text.range(of: $0)?.lowerBound }
        guard let cut = cuts.min() else { return text }
        return String(text[..<cut]).trimmingCharacters(in: .whitespaces)
    }
}

// MARK: - 生成表的解读(SolarTermTable.swift 是生成物,解读它的手写代码放这里)

extension SolarTermTable {
    struct Jie: Equatable {
        /// 交节时刻(北京时间)
        let month: Int, day: Int, hour: Int, minute: Int
        /// 交节后的月柱在 `ganzhi60` 的序号
        let monthIndex: Int
    }

    struct YearRow: Equatable {
        /// 立春后的年柱序号
        let yearIndex: Int
        /// 12 节(小寒 … 大雪),公历年内的先后
        let jie: [Jie]
    }

    /// 逐年数据(按 firstYear 起排);表格式坏了(生成器自检该拦)→ nil + 一条 error 日志,预览不显示。
    static let yearRows: [YearRow]? = {
        var parsed: [YearRow] = []
        for (offset, row) in years.enumerated() {
            let digits = Array(row.utf8)
            func int(_ from: Int, _ length: Int) -> Int? {
                guard digits.count == 122, from + length <= digits.count else { return nil }
                var value = 0
                for b in digits[from..<(from + length)] {
                    guard (48...57).contains(b) else { return nil }
                    value = value * 10 + Int(b - 48)
                }
                return value
            }
            guard let yearIndex = int(0, 2) else {
                AppLogger.app.error("op=solarTermTable.parse bad row offset=\(offset) len=\(digits.count)")
                return nil
            }
            var jie: [Jie] = []
            for k in 0..<12 {
                let base = 2 + k * 10
                guard let m = int(base, 2), let d = int(base + 2, 2), let h = int(base + 4, 2),
                      let mi = int(base + 6, 2), let mi2 = int(base + 8, 2) else {
                    AppLogger.app.error("op=solarTermTable.parse bad cell offset=\(offset) k=\(k)")
                    return nil
                }
                jie.append(Jie(month: m, day: d, hour: h, minute: mi, monthIndex: mi2))
            }
            parsed.append(YearRow(yearIndex: yearIndex, jie: jie))
        }
        return parsed
    }()

    /// 某天的日柱序号 = (dayAnchor + 与 1900-01-01 的公历日数差 [+ 23 点后 1]) mod 60。
    /// 只做日数差(UTC 正午,避开夏令时),不是历法计算。
    static func dayIndex(year: Int, month: Int, day: Int, lateNight: Bool) -> Int? {
        var calendar = Calendar(identifier: .gregorian)
        calendar.timeZone = TimeZone(identifier: "UTC") ?? .current
        guard let anchor = calendar.date(from: DateComponents(year: firstYear, month: 1, day: 1, hour: 12)),
              let date = calendar.date(from: DateComponents(year: year, month: month, day: day, hour: 12)),
              let offset = calendar.dateComponents([.day], from: anchor, to: date).day
        else { return nil }
        return (dayAnchor + offset + (lateNight ? 1 : 0)) % 60
    }
}

// MARK: - 读数视图(日期弹层,替代原副题「日期决定年柱、月柱、日柱和生肖。」)

/// 三行:大字日期 → 三柱(交界给两侧候选,交节日标「节气日」)→ 生肖小图 + 属相 + 人格前半句。
struct BirthPillarLiveView: View {
    let preview: BirthPillarPreview
    let year: Int
    let month: Int
    let day: Int

    private var language: AppLanguage { AppLanguage.current }
    private var isChinese: Bool { language.isChinese }

    var body: some View {
        VStack(alignment: .leading, spacing: 0) {
            Text(Self.dateLine(year: year, month: month, day: day, language: language))
                .font(BaziFont.body(size: 17))
                .foregroundStyle(BaziTheme.ink)
                .contentTransition(.opacity)
            // 流式排:中文一行放得下;英文标签长(Year Pillar + 拼音)时自动折行,不挤出去
            FlowLayout(spacing: 14) {
                pillar(BaziTerms.display("年柱", language: language), preview.year)
                pillar(BaziTerms.display("月柱", language: language), preview.month)
                pillar(BaziTerms.display("日柱", language: language), preview.day)
            }
            .padding(.top, 4)
            switch preview.year {
            case .fixed:
                if let zodiac = preview.zodiac {
                    HStack(spacing: 8) {
                        // 专用小图,template 随 ink token(与反馈屏 zodiacRow 同一染法,暗色自动反转)
                        Image("ZodiacChip_\(zodiac)")
                            .renderingMode(.template)
                            .resizable()
                            .scaledToFit()
                            .frame(width: 20, height: 20)
                            .foregroundStyle(BaziTheme.ink)
                        (Text(zodiacTitle(zodiac))
                            .font(BaziFont.body(size: 14)).foregroundStyle(BaziTheme.ink)
                         + Text(BirthPillarPreview.personalityLead(forZodiac: zodiac))
                            .font(BaziFont.body(size: 13)).foregroundStyle(BaziTheme.inkMuted))
                    }
                    .padding(.top, 6)
                    .contentTransition(.opacity)
                }
            case .boundary:
                Text(L10n.Onboarding.birthPreviewLichunBoundary)
                    .font(BaziFont.body(size: 13))
                    .foregroundStyle(BaziTheme.inkMutedSecondary)
                    .fixedSize(horizontal: false, vertical: true)
                    .padding(.top, 6)
            }
        }
        .animation(.easeOut(duration: 0.22), value: preview)
        .accessibilityElement(children: .ignore)
        .accessibilityLabel(accessibilityLabel)
    }

    private func zodiacTitle(_ zodiac: String) -> String {
        ZodiacHelper.revealTitle(zodiac: zodiac, yearGanElement: preview.yearGanElement, language: language) ?? zodiac
    }

    /// 一柱要显示的字。
    private static func displayText(_ pillar: BirthPillarPreview.Pillar) -> (value: String, termDay: Bool) {
        switch pillar {
        case .fixed(let index, let termDay):
            return (SolarTermTable.ganzhi60[index], termDay)
        case .boundary(let before, let after):
            return ("\(SolarTermTable.ganzhi60[before]) / \(SolarTermTable.ganzhi60[after])", false)
        }
    }

    /// 一柱:小注标签 + 干支(交界 = 「前 / 后」)+ 英文注音 + 节气日标。
    @ViewBuilder
    private func pillar(_ label: String, _ pillar: BirthPillarPreview.Pillar) -> some View {
        let text = Self.displayText(pillar)
        HStack(alignment: .firstTextBaseline, spacing: 5) {
            Text(label).font(BaziFont.body(size: 12)).foregroundStyle(BaziTheme.inkMuted)
            Text(text.value).font(BaziFont.body(size: 15)).foregroundStyle(BaziTheme.ink)
            if !isChinese, let ganzhi = pillar.ganzhi, let pinyin = BaziTerms.romanized(ganzhi) {
                Text(pinyin).font(BaziFont.display(size: 12, weight: .regular).italic())
                    .foregroundStyle(BaziTheme.inkMuted)
            }
            if text.termDay {
                Text(L10n.Onboarding.birthPreviewTermDay)
                    .font(BaziFont.body(size: 11))
                    .foregroundStyle(BaziTheme.cinnabar)
            }
        }
    }

    private var accessibilityLabel: String {
        var parts = [Self.dateLine(year: year, month: month, day: day, language: language)]
        for (label, pillar) in [(BaziTerms.display("年柱", language: language), preview.year),
                                (BaziTerms.display("月柱", language: language), preview.month),
                                (BaziTerms.display("日柱", language: language), preview.day)] {
            switch pillar {
            case .fixed(let index, _): parts.append("\(label) \(SolarTermTable.ganzhi60[index])")
            case .boundary(let before, let after):
                parts.append("\(label) \(SolarTermTable.ganzhi60[before]) / \(SolarTermTable.ganzhi60[after])")
            }
        }
        if let zodiac = preview.zodiac { parts.append(zodiacTitle(zodiac)) }
        return parts.joined(separator: ", ")
    }

    /// 英文日期行的 formatter(只认公历年月日,UTC 正午避开夏令时)。缓存:本视图随表盘每格
    /// 滚动重算,DateFormatter 构造贵,不每次 body 新建;公历日也从它的 calendar 造,时区只写一处。
    private static let enDateFormatter: DateFormatter = {
        var calendar = Calendar(identifier: .gregorian)
        calendar.timeZone = TimeZone(identifier: "UTC") ?? .current
        let formatter = DateFormatter()
        formatter.calendar = calendar
        formatter.locale = Locale(identifier: "en_US_POSIX")
        formatter.timeZone = calendar.timeZone
        formatter.dateFormat = "MMM d, yyyy"
        return formatter
    }()

    /// 大字日期:中文「1995 年 2 月 18 日」(字间留白,读起来像一句),英文 "Feb 18, 1995"。
    static func dateLine(year: Int, month: Int, day: Int, language: AppLanguage) -> String {
        switch language {
        case .zh, .zhHant:
            return String(format: L10n.Onboarding.birthPreviewDateFormat, year, month, day)
        case .en:
            guard let date = Self.enDateFormatter.calendar.date(
                from: DateComponents(year: year, month: month, day: day, hour: 12)) else {
                AppLogger.app.error("op=birthPillarPreview.dateLine failed y=\(year, privacy: .private) m=\(month, privacy: .private) d=\(day, privacy: .private)")
                return "\(year)-\(month)-\(day)"
            }
            return Self.enDateFormatter.string(from: date)
        }
    }
}
