import SwiftUI

/// 日期弹层里的「实时读数」:表盘滚到哪一天,就读出那天的年 / 月 / 日三柱与生肖
/// (2026-12-28,学 Lapse / corner「滚轮上方实时出结果」)。
///
/// **只是预览,不是排盘**:全局约束「所有排盘走后端 lunar_python,客户端不做历法计算」——
/// 数据来自 `SolarTermTable`(tools/export_ios_solar_terms.py 用后端同款 lunar_python 生成,
/// `tools/check.py` 的 ios-solar-terms 项守着不漂移),这里只做公历日数差与查表;
/// 真正的四柱仍以后端响应为准。
///
/// 与后端口径(`bazi_engine.calculate` 第 2 步 + `core/term_clock.py`,2026-12-29):节气是全球
/// 同一瞬间,年 / 月柱按「真太阳时放到北京标准钟面」判(后端把真太阳时修正后的钟面换到北京标准
/// 时区再喂 lunar_python,夏令时只扣一次;本查表不做真太阳时修正,直接把当地钟面换算成北京钟面)。
/// 差别只在真太阳时修正量,所以交节时刻 ±`boundaryMinutes` 内、或时辰未知的交节日,年 / 月柱按
/// 「交界」显示(立春日两侧候选都给;其余交节日取交节后的月柱并标「节气日」),不替后端下结论——
/// 与 S08 立春降级态同一纪律。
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

        /// 定值时的六十甲子序号;交界 → nil。
        var fixedIndex: Int? {
            if case .fixed(let index, _) = self { return index }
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

    /// 按出生地钟面查表(与后端 `core/term_clock.py` 同口径)。
    ///
    /// 节气是全球同一瞬间,表里的交节时刻是北京时间:先把当地钟面换算成绝对时刻、再换成北京钟面去比
    /// (2026-12-29 起;此前直接拿当地钟面比,海外出生在交节日附近会读错年 / 月柱)。日柱仍按当地
    /// 日期(23 点后进次日,setSect(1))。真太阳时修正客户端不算——交节时刻前后 `boundaryMinutes`
    /// 内按交界处理,排盘后才知道。
    /// - Parameters:
    ///   - time: 已知时刻(出生地钟面时分);时辰未知传 nil——当地这一整天两端各查一次,两端不一致
    ///     (= 这一天里发生了交节)就按交界 / 节气日处理。
    ///   - place: 出生地日历(`DeepAnalysisViewModel.placeCalendar`,只借它的时区)。
    /// - Returns: 公历年超出 `SolarTermTable` 范围(1900 年立春前 / 2100 年后)、出生地时区造不出
    ///   时刻、日柱查不了 → nil,界面不显示预览,不拿默认值冒充(禁止用默认值掩盖失败)。
    static func resolve(year: Int, month: Int, day: Int, time: (hour: Int, minute: Int)?,
                        in place: Calendar) -> BirthPillarPreview? {
        guard (1...12).contains(month), day >= 1, SolarTermTable.yearRows != nil else { return nil }
        guard let dayPillar = dayPillar(year: year, month: month, day: day, time: time) else { return nil }
        guard let beijing = Self.beijingCalendar else { return nil }

        func beijingMinute(_ localComponents: DateComponents) -> (year: Int, month: Int, day: Int, minute: Int)? {
            guard let instant = place.date(from: localComponents) else {
                AppLogger.app.error("op=birthPillarPreview.localInstant failed tz=\(place.timeZone.identifier, privacy: .public)")
                return nil
            }
            let parts = beijing.dateComponents([.year, .month, .day, .hour, .minute], from: instant)
            guard let y = parts.year, let m = parts.month, let d = parts.day, let h = parts.hour, let mi = parts.minute else {
                AppLogger.app.error("op=birthPillarPreview.beijingParts failed tz=\(place.timeZone.identifier, privacy: .public)")
                return nil
            }
            return (y, m, d, h * 60 + mi)
        }

        if let time {
            var components = DateComponents(year: year, month: month, day: day)
            components.hour = time.hour
            components.minute = time.minute
            guard let instant = beijingMinute(components), let lookup = lookupBeijing(instant, windowMinutes: boundaryMinutes) else {
                return nil
            }
            return BirthPillarPreview(year: lookup.year, month: lookup.month, day: dayPillar)
        }

        // 时辰未知:当地 00:00 与 23:59 两端的北京钟面各查一次(不带交界窗——用户可能的出生时刻
        // 铺满全天,两端各落在交节前后才叫「这一天里交了节」);两端不一致 = 这一天里发生了交节
        guard let start = beijingMinute(DateComponents(year: year, month: month, day: day, hour: 0, minute: 0)),
              let end = beijingMinute(DateComponents(year: year, month: month, day: day, hour: 23, minute: 59)),
              let first = lookupBeijing(start, windowMinutes: 0),
              let last = lookupBeijing(end, windowMinutes: 0)
        else { return nil }

        let yearPillar: Pillar
        if let a = first.year.fixedIndex, let b = last.year.fixedIndex, a == b {
            yearPillar = .fixed(index: a)
        } else {
            // 这一天里过了立春:两侧候选都给,不猜(前 = 当天开始时的年柱,后 = 当天结束时的)
            guard let before = first.year.fixedIndex, let after = last.year.fixedIndex else { return nil }
            yearPillar = .boundary(before: before, after: after)
        }
        let monthPillar: Pillar
        if let a = first.month.fixedIndex, let b = last.month.fixedIndex, a == b {
            monthPillar = .fixed(index: a)
        } else {
            // 立春日年、月同时换 → 两侧候选;其余交节日取交节后的,标节气日
            guard let before = first.month.fixedIndex, let after = last.month.fixedIndex else { return nil }
            if case .boundary = yearPillar {
                monthPillar = .boundary(before: before, after: after)
            } else {
                monthPillar = .fixed(index: after, termDay: true)
            }
        }
        return BirthPillarPreview(year: yearPillar, month: monthPillar, day: dayPillar)
    }

    /// 北京钟面(固定 UTC+8,与节气表同时区;不用 Asia/Shanghai——它含 1986–1991 夏令时)。
    private static let beijingCalendar: Calendar? = {
        guard let zone = TimeZone(secondsFromGMT: 8 * 3600) else {
            AppLogger.app.error("op=birthPillarPreview.beijingZone 固定 UTC+8 时区构造失败(理论不可达)")
            return nil
        }
        var calendar = Calendar(identifier: .gregorian)
        calendar.timeZone = zone
        return calendar
    }()

    /// 北京钟面上的年 / 月柱(按交节时刻);`minute` 为当天第几分钟。
    /// `windowMinutes` > 0 时离交节不足这个半宽按交界(已知时刻用;未知时刻两端探测用 0)。
    /// 公历年出表(1900 年立春前 / 2100 年后)→ nil。
    private typealias BeijingInstant = (year: Int, month: Int, day: Int, minute: Int)

    private static func lookupBeijing(_ instant: BeijingInstant, windowMinutes: Int) -> (year: Pillar, month: Pillar)? {
        guard let rows = SolarTermTable.yearRows,
              (SolarTermTable.firstYear...SolarTermTable.lastYear).contains(instant.year)
        else { return nil }
        let thisYear = rows[instant.year - SolarTermTable.firstYear]
        let previousYear = instant.year - 1 >= SolarTermTable.firstYear ? rows[instant.year - 1 - SolarTermTable.firstYear] : nil
        let dateKey = (instant.month, instant.day)

        /// 与某一节的相对位置:−1 节前 / +1 节后 / 0 交界(离交节不足半宽)。
        func side(of jie: SolarTermTable.Jie) -> Int {
            if dateKey < (jie.month, jie.day) { return -1 }
            if dateKey > (jie.month, jie.day) { return 1 }
            let diff = instant.minute - (jie.hour * 60 + jie.minute)
            return abs(diff) < windowMinutes ? 0 : (diff > 0 ? 1 : -1)
        }
        /// 最后一个不晚于此刻的节(年初小寒前用上一年大雪;1900 年年初上一年不在表里 → nil)
        func currentMonth() -> (jie: SolarTermTable.Jie, side: Int)? {
            if let jie = thisYear.jie.reversed().first(where: { side(of: $0) >= 0 }) {
                return (jie, side(of: jie))
            }
            guard let previousYear else { return nil }
            return (previousYear.jie[11], 1)
        }

        let lichun = thisYear.jie[1]
        switch side(of: lichun) {
        case 0:
            // 立春交界:年、月同时换,两侧候选都给(立春前的月 = 当年小寒起的丑月)
            guard let previousYear else { return nil }
            return (.boundary(before: previousYear.yearIndex, after: thisYear.yearIndex),
                    .boundary(before: thisYear.jie[0].monthIndex, after: lichun.monthIndex))
        case -1:
            guard let previousYear, let current = currentMonth() else { return nil }
            return (.fixed(index: previousYear.yearIndex),
                    current.side == 0 ? .fixed(index: current.jie.monthIndex, termDay: true) : .fixed(index: current.jie.monthIndex))
        default:
            guard let current = currentMonth() else { return nil }
            return (.fixed(index: thisYear.yearIndex),
                    current.side == 0 ? .fixed(index: current.jie.monthIndex, termDay: true) : .fixed(index: current.jie.monthIndex))
        }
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
