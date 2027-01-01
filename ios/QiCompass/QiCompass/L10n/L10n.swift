import Foundation

/// 类型安全的本地化 key 引用(i18n 决策 6,`i18n-implementation-plan.md` § 2)。
///
/// 替代 SwiftUI 的 `Text("硬编码中文")` 反模式:
/// - 显式语义,避免 LocalizedStringKey 类型推断歧义(`Text("硬编码")` 会被当 key 还是字面量,
///   SwiftUI 行为不一致,常导致翻译不生效)
/// - 类型安全,编译期检查 key 拼写
/// - IDE 自动补全(`L10n.DailyFortune.` → 显示所有 daily fortune key)
///
/// key 命名规则(对齐 i18n 决策 5):
/// `{module}.{scope}.{name}`(点分隔,语义清晰)
///
/// Slice 1 范围:DailyFortune 模块全量 + 共享组件(CountdownResetLabel / DailyLimitReachedView)。
///
/// 使用:
/// ```swift
/// Text(L10n.DailyFortune.shortLabel)                        // 替代 Text("今日运势")
/// Text(L10n.DailyFortune.chongLabel(chong: "午", targets: []))  // 替代 Text("冲午")
/// ```
enum L10n {
    // MARK: - Onboarding(2026-08-13 三屏重构新增)

    /// Onboarding 模块。
    enum Onboarding {
        // -- Welcome 屏(O1,第 1 屏;i18n 补录 2026-08-29)--

        /// 欢迎页大标题(整页唯一的重点)。
        /// zh: "读懂你的命局";en: "See what you\nwere born with."
        static let welcomeTagline = String(localized: "onboarding.welcome.tagline")

        /// 标题下的说明:先说八字是什么、凭什么算,再说立场(T13「专业不忽悠」)。
        /// zh: "八字由你出生的日期、时辰和地点推算。\n看结构与倾向，不判吉凶。"
        /// en: "BaZi is the Chinese birth chart, drawn from the date, hour and place you were born.
        /// It shows tendencies, not good or bad luck."
        static let welcomeStance = String(localized: "onboarding.welcome.stance")

        /// 主按钮,价格前置在动作里。zh: "免费排盘";en: "Get my free chart"
        static let welcomeCTA = String(localized: "onboarding.welcome.cta")

        /// T13:免费/付费边界前置(竞品「付费墙过多」差评的预防针),按钮下小字。
        /// zh: "命盘与前两章免费\n完整命书一次买断，无订阅"
        /// en: "Your first two chapters are free.\nThe full reading is a one-time purchase, no subscription."
        static let welcomePricing = String(localized: "onboarding.welcome.pricing")

        // -- 表单页(第 2 屏)--

        /// 表单页标题。
        /// zh: "你何时、何地出生？";en: "When and where\nwere you born?"
        static let formTitle = String(localized: "onboarding.form.title")

        /// 左上返回按钮的读屏文案(界面只有箭头)。zh: "返回";en: "Back"
        static let formBack = String(localized: "onboarding.form.back")

        /// 隐私微文案(表单页底部,Q1 拆分下沉:隐私信息在用户交出生信息那一刻出现)。
        /// T11(2026-11-23)改错:排盘在后端完成、登录后有云同步,旧文案不实。
        /// zh: "不需要账号 · 不跟踪 · 不卖数据";en: "No account. No tracking. We never sell your data."
        static let formPrivacyLine = String(localized: "onboarding.form.privacyLine")

        // -- 排盘布算屏(O3,水墨孤本 InkCalculatingView)--

        /// 布算主标(中文竖排 / 英文 VText 自动横排回退)。
        /// zh: "排盘布算中";en: "Charting your destiny"
        static let calculatingTitle = String(localized: "onboarding.calculating.title")

        /// 推演条目行。
        /// zh: "四柱 · 十神 · 神煞 · 大运";en: "Pillars · Ten Gods · Omens · Luck cycles"
        static let calculatingSteps = String(localized: "onboarding.calculating.steps")

        // -- 生肖反馈屏(第 3 屏)--

        /// 好朋友区块标题(三合六合)。
        /// zh: "好朋友";en: "Natural friends"
        static let revealFriendsTitle = String(localized: "onboarding.reveal.friendsTitle")

        /// 需磨合区块标题(六冲,软化措辞,不用「不和谐/相冲」避免恐吓)。
        /// zh: "需磨合";en: "Needs patience"
        static let revealClashTitle = String(localized: "onboarding.reveal.clashTitle")

        // 立场微文案 2026-10-11 拍板删除(原 key onboarding.reveal.stanceLine):
        // 工程纪律直译("喜忌由规则判，AI 只润色")生硬且无引导作用,用户母语实测违和
        // (EN 侧 09-23 已以"读着像开发备注"修过一轮,zh 留的口子至此收掉);
        // 立场完整版三条仍在 Profile 关于页「为什么可信」(aboutStance1-3)。

        /// 过去那一年的两句文案(后端规则引擎算出的过去节点,docs/生肖屏节点句设计决策.md §5):
        /// 先一句大白话(「容易有大变动的一年」),再写约几岁和命理依据。年份另作大字,不进句子。
        /// zh-Hant 用字:沖 / 剋(对齐 10-06 衝→沖 校正)。
        /// kind 未知(未来后端新枚举 × 老客户端)→ nil,调用方 log 后不渲染(不静默吞)。
        static func revealPastYear(kind: String, age: Int) -> (lead: String, basis: String)? {
            let lead: String
            let basisFormat: String
            switch kind {
            case "chong_day_pillar":
                lead = String(localized: "onboarding.reveal.node.chongDayPillar.lead")
                basisFormat = String(localized: "onboarding.reveal.node.chongDayPillar.basis")
            case "chong_day_zhi":
                lead = String(localized: "onboarding.reveal.node.chongDayZhi.lead")
                basisFormat = String(localized: "onboarding.reveal.node.chongDayZhi.basis")
            case "chong_month_zhi":
                lead = String(localized: "onboarding.reveal.node.chongMonthZhi.lead")
                basisFormat = String(localized: "onboarding.reveal.node.chongMonthZhi.basis")
            case "luck_transition":
                lead = String(localized: "onboarding.reveal.node.luckTransition.lead")
                basisFormat = String(localized: "onboarding.reveal.node.luckTransition.basis")
            default:
                return nil
            }
            return (lead, String(format: basisFormat, age))
        }

        /// 标题下的年份行。zh: "1990 年生";en: "Your BaZi year is 1990."
        static func revealYear(_ baziYear: Int) -> String {
            String(format: String(localized: "onboarding.reveal.year"), baziYear)
        }

        /// 标题下的年份行,立春前出生(八字年 = 公历年减一)。
        /// zh: "你生在 1986 年立春（2 月 4 日前后）之前，八字按 1985 年算。"
        /// en: "Your BaZi year is 1985. It runs until Start of Spring, around February 4, 1986."
        static func revealYearBeforeLichun(baziYear: Int) -> String {
            String(format: String(localized: "onboarding.reveal.year.beforeLichun"), baziYear, baziYear + 1)
        }

        /// 反馈屏 CTA,落地命盘主页。zh: "看我的命盘";en: "Read my chart"
        static let revealCTA = String(localized: "onboarding.reveal.cta")

        // -- 立春降级态(S08,D10 年柱歧义 → 生肖屏降级,不猜)--

        /// 告知句(一句,如实;两侧候选生肖都不展示——「可能是龙可能是蛇」属猜,禁止)。
        /// zh: "你的出生日在立春交界，需要准确时辰才能确定属相"
        /// en: "Your birthday falls on the Start-of-Spring boundary — the exact hour is needed to settle your zodiac sign"
        static let revealYearAmbiguousNotice = String(localized: "onboarding.reveal.yearAmbiguous.notice")

        /// 补时辰轻提示(D7 降级态例外触点——被迫告知;一期轻提示,S10 接线到补时辰流程)。
        /// zh: "想起出生时刻，随时可以补上";en: "Remember your birth hour later? You can add it anytime"
        static let revealYearAmbiguousHint = String(localized: "onboarding.reveal.yearAmbiguous.hint")

        /// 降级态 CTA(完成 onboarding 进 App,四柱页留白表达;正常态 CTA 不变)。
        /// zh: "继续";en: "Continue"
        static let revealCTADegraded = String(localized: "onboarding.reveal.cta.degraded")

        // -- 反馈屏分三屏(2026-12-28):生肖 → 过去那一年 → 谁与你相合,按钮逐屏预告下一屏 --

        /// 第 2 屏标题。zh: "过去那一年";en: "A year of change"
        static let revealStagePastYearTitle = String(localized: "onboarding.reveal.stage.pastYear.title")

        /// 第 3 屏标题(好朋友 / 需磨合)。zh: "谁与你相合";en: "Natural friends"
        static let revealStageRelationsTitle = String(localized: "onboarding.reveal.stage.relations.title")

        /// 第 1 屏按钮(预告下一屏;箭头是文案的一部分,读屏标签取对应标题)。
        /// zh: "过去那一年 ›";en: "A year of change ›"
        static let revealStageCTAPastYear = String(localized: "onboarding.reveal.stage.cta.pastYear")

        /// 第 2 屏按钮。zh: "谁与你相合 ›";en: "Natural friends ›"
        static let revealStageCTARelations = String(localized: "onboarding.reveal.stage.cta.relations")

        // -- 日期弹层实时读数(2026-12-28,表盘上方的「年月日 · 三柱 · 生肖」)--

        /// 大字日期格式(%1$lld 年 %2$lld 月 %3$lld 日,字间留白);只有中文走这条,英文用 DateFormatter。
        /// zh / zh-Hant: "%1$lld 年 %2$lld 月 %3$lld 日"
        static let birthPreviewDateFormat = String(localized: "onboarding.birthPreview.date")

        /// 立春交界日(时辰未知 / 离交节不足 3 小时):年柱、月柱两侧候选都给,这句说明为什么。
        /// zh: "立春交界日，年柱和月柱要看时辰——排盘后确定"
        /// en: "Born on the Start-of-Spring boundary — the year and month pillars depend on the hour; we'll settle them when we chart."
        static let birthPreviewLichunBoundary = String(localized: "onboarding.birthPreview.lichunBoundary")

        /// 交节日的小标(月柱取交节后的那个,标出来提醒)。zh: "节气日";en: "Solar-term day"
        static let birthPreviewTermDay = String(localized: "onboarding.birthPreview.termDay")

        /// T6 农历新年口径生肖差异句(K4,2026-11-22 竞品差评对照;
        /// %1$@ = 农历口径生肖,%2$@ = 立春口径年柱对照,拼装见
        /// `OnboardingView.lnyMismatchText`)。
        static func lnyMismatch(_ lnyZodiac: String, yearPillar: String) -> String {
            String(format: String(localized: "zodiac.lnyMismatch"), lnyZodiac, yearPillar)
        }

        /// T17(2026-11-23):1 月 1 日到立春之间出生的生肖说明(K5;排盘口径说明页的个性化行,
        /// 拼装见 `OnboardingView.beforeLichunText`)。zh 的 %2$@ = 干支+生肖
        /// 「乙丑(牛)」;en = "Wood Ox"(yearSignLabel)。
        static func beforeLichun(_ year: Int, yearPillar: String) -> String {
            String(format: String(localized: "zodiac.beforeLichun"), year, yearPillar)
        }

        // -- 12 生肖人格文案(静态善意正面画像,Q6 锁定:1-2 句,不吹天命不写负面)--

        static let personalityRat = String(localized: "onboarding.personality.rat")
        static let personalityOx = String(localized: "onboarding.personality.ox")
        static let personalityTiger = String(localized: "onboarding.personality.tiger")
        static let personalityRabbit = String(localized: "onboarding.personality.rabbit")
        static let personalityDragon = String(localized: "onboarding.personality.dragon")
        static let personalitySnake = String(localized: "onboarding.personality.snake")
        static let personalityHorse = String(localized: "onboarding.personality.horse")
        static let personalityGoat = String(localized: "onboarding.personality.goat")
        static let personalityMonkey = String(localized: "onboarding.personality.monkey")
        static let personalityRooster = String(localized: "onboarding.personality.rooster")
        static let personalityDog = String(localized: "onboarding.personality.dog")
        static let personalityPig = String(localized: "onboarding.personality.pig")
    }

    // MARK: - 出生信息表单(BirthFormView;i18n 补录 2026-08-29)

    /// 出生信息表单(onboarding O2 / 深度解析无存档兜底两处复用)。
    /// 品牌/规则类字串不进本表:「问命」「观 / 觀」「观命」(2026-11-25 前为「玄」「玄机问道」)、干支字符
    /// (时辰名走 `ShichenDisplay`,2026-09-23 起 EN 显拼音+时段)。
    enum BirthForm {
        /// "出生日期" 字段标签(日期行 + 确认 sheet 日期行共用;S03 拆双 picker)。
        /// zh: "出生日期";en: "Birth date"
        static let birthDateLabel = String(localized: "birthform.birthDate.label")

        /// "出生时刻" 字段标签(时刻行 + 确认 sheet 时刻行共用;S03 拆双 picker)。
        /// zh: "出生时刻";en: "Birth time"
        static let birthTimeLabel = String(localized: "birthform.birthTime.label")

        /// 日期未选择占位(S03 日期必选:nil 初始态的日期行文案)。
        /// zh: "请选择日期";en: "Select a date"
        static let birthDatePlaceholder = String(localized: "birthform.birthDate.placeholder")

        /// 时刻未选择占位(2026-09-23 时刻去默认值:未碰 wheel/时辰格时的时刻行灰文案)。
        /// zh: "请选择时刻";en: "Select a time"
        static let birthTimePlaceholder = String(localized: "birthform.birthTime.placeholder")

        /// 日期必选校验错误(S03/D8 默认日期洞修复)。
        /// zh: "请选择出生日期";en: "Please select your birth date"
        static let errorDateRequired = String(localized: "birthform.error.dateRequired")

        /// 时刻必选校验错误(2026-09-23 时刻去默认值:已知路径未选时刻必须拦截,
        /// 不再静默提交锚点 14:13 假时柱)。
        /// zh: "请选择出生时刻";en: "Please select your birth time"
        static let errorTimeRequired = String(localized: "birthform.error.timeRequired")

        /// 日期+时刻合成失败防御性错误(理论不可达;错误显式传播用)。
        /// zh: "出生日期与时刻无法合成，请重新选择";en: "Couldn't combine date and time — please reselect"
        static let errorCombineFailed = String(localized: "birthform.error.combineFailed")


        /// 出生地下方的真太阳时说明:标题 + 正文(时刻与出生地两栏共用这一段)。
        /// zh: "八字按太阳算时间，不按钟表。";en: "BaZi runs on sun time, not clock time."
        static let sunTimeTitle = String(localized: "birthform.sunTime.title")

        /// zh: "按出生证明上的时间原样填写就好，夏令时和真太阳时由我们按出生地换算。"
        /// en: "Enter the time exactly as it appears on your birth certificate. We'll handle daylight
        /// saving and convert it using your birthplace."
        static let sunTimeBody = String(localized: "birthform.sunTime.body")

        // -- 时刻三模式(2026-09-23 三入口合并进时间弹层:S04 toggle + 时辰快选
        //    DisclosureGroup 退役,单一时刻行点开 sheet 内选模式)--

        /// 模式 chip「精确时间」(hourAndMinute wheel)。
        /// zh: "精确时间";en: "Exact time"
        static let timeModeExact = String(localized: "birthform.timeMode.exact")

        /// 模式 chip「只知道时辰」(12 时辰圆格,取中点小时)。
        /// zh: "只知道时辰";en: "Rough hour"
        static let timeModeShichen = String(localized: "birthform.timeMode.shichen")

        /// 模式 chip「不知道」(点选即收起 sheet 走时辰未知降级路径,半夜问在表单展开)。
        /// zh: "不知道";en: "I don't know"
        static let timeModeUnknown = String(localized: "birthform.timeMode.unknown")

        /// unknown 模式内容区提示(时辰未知态重开 sheet 时的一行说明)。
        /// zh: "已按「不知道」继续，想起时刻可随时改选";en: "Continuing without your birth hour — switch modes anytime"
        static let timeModeUnknownHint = String(localized: "birthform.timeMode.unknownHint")

        /// 时刻行未知态文案(hourKnown=false 时时刻行显示的值;全墨——是用户
        /// 的显式答案,与「未选灰占位」区分)。
        /// zh: "不知道时刻";en: "Unknown"
        static let timeRowUnknown = String(localized: "birthform.timeRow.unknown")

        /// 半夜二值问题(D3 唯一一问,用途 = 日柱歧义判断)。
        /// zh: "你是否在半夜(约 11 点之后)出生?";en: "Were you born late at night (after about 11 p.m.)?"
        static let lateNightQuestion = String(localized: "birthform.lateNight.question")

        /// 三态「是」。zh: "是";en: "Yes"
        static let lateNightYes = String(localized: "birthform.lateNight.yes")

        /// 三态「否」。zh: "否";en: "No"
        static let lateNightNo = String(localized: "birthform.lateNight.no")

        /// 三态「不确定」。zh: "不确定";en: "Not sure"
        static let lateNightUnsure = String(localized: "birthform.lateNight.unsure")

        /// 半夜问题用途微注(D3「用途对用户可见」,只讲日柱不讲玄)。
        /// zh: "半夜出生的人日柱可能落在次日;这一问只为确认日柱"
        /// en: "Born near midnight, the day pillar may fall on the next day — this only settles the day pillar"
        static let lateNightHint = String(localized: "birthform.lateNight.hint")

        /// 勾选「不知道」但三态未选的校验错误(不默认「不确定」,必须显式选)。
        /// zh: "请选择是否半夜出生";en: "Please answer the late-night question"
        static let errorLateNightRequired = String(localized: "birthform.error.lateNightRequired")

        /// 确认 sheet 无时辰时刻行(带三态答案)。
        /// zh: "未知(半夜:%@)";en: "Unknown (late night: %@)"
        static func confirmTimeUnknown(_ answer: String) -> String {
            String(format: String(localized: "birthform.confirm.timeUnknown"), answer)
        }

        /// 确认 sheet 无时辰且三态未答(诚实展示未答,提交被 formInvalid 拦)。
        /// zh: "未知(半夜:未答)";en: "Unknown (late night: unanswered)"
        static let confirmTimeUnknownNoAnswer = String(localized: "birthform.confirm.timeUnknownNoAnswer")

        /// 确认 sheet 已知路径但时刻未选(2026-09-23 时刻去默认值:诚实展示未选,
        /// 与日期「—」/半夜未答同口径,提交被 formInvalid 拦)。
        /// zh: "未选择时刻";en: "Not selected yet"
        static let confirmTimeUnpicked = String(localized: "birthform.confirm.timeUnpicked")

        /// T4(2026-11-22 竞品差评对照):确认页真太阳时预告的前半句,点名时刻与城市——用户
        /// 第一次看到排盘时间与输入不同前先铺认知(时辰未知不显示,由补时辰链路另行解释)。
        /// zh: "排盘时会把 %1$@ 换算成%2$@的真太阳时，"
        /// en: "We'll convert %1$@ to true solar time for %2$@,"
        static func confirmSolarLead(time: String, place: String) -> String {
            String(format: String(localized: "birthConfirm.solarHint.lead"), time, place)
        }

        /// 后半句,紧接 `confirmSolarLead`。zh: "所以时柱可能和钟表时间对不上。你填的时间会原样保存。"
        /// en: "so your hour pillar may not match the clock. The time you entered is saved as it is."
        static let confirmSolarRest = String(localized: "birthConfirm.solarHint.rest")

        /// T14(2026-11-23,P0):时刻弹层「填钟表时间,别自己调整」防重复校正。
        /// zh: "按出生证明上的钟表时间填写即可。夏令时和真太阳时由我们换算,请不要自己调整。"
        static let timeClockHint = String(localized: "birthform.time.clockHint")

        /// T14(P1):性别栏为什么必选(大运顺逆的引擎输入)。
        /// zh: "决定大运顺排还是逆排。";en: "Sets the direction of your luck cycles."
        static let genderHint = String(localized: "birthform.gender.hint")

        /// T14(P1):出生地为什么必填(时辰未知时显示;有时刻时由 `sunTimeTitle` 那一段承担)。
        static let placeHint = String(localized: "birthform.place.hint")

        /// T15(2026-11-23):确认页「当地时制」行标签。
        /// zh: "当地时制";en: "Time zone"
        static let tzLabel = String(localized: "birthConfirm.tz.label")

        /// T12(2026-11-23,D4=B 拍板:必勾复选框):AI 数据授权说明(复选框标签)。
        /// zh: "我同意:出生信息发送到我们的服务器排盘;生成解读时,命盘数据
        /// 会交给第三方 AI 服务处理。我们不跟踪、不卖数据。"
        /// en 用第一人称(I agree that we send **my** …),与「我同意」同一口吻。
        static let dataConsentText = String(localized: "birthConfirm.dataConsent")

        /// T12:「隐私说明」链接(打开 PrivacyInfoSheet)。
        static let privacyLink = String(localized: "birthConfirm.privacyLink")

        /// "命盘别名" 字段标签(字段 Micro 标签与 TextField 标题共用同一 key)。
        /// zh: "命盘别名";en: "Chart name"
        static let aliasLabel = String(localized: "birthform.alias.label")

        /// 别名输入占位。
        /// zh: "我自己 / 妈妈 / 男友";en: "Me / Mom / Partner"
        static let aliasPlaceholder = String(localized: "birthform.alias.placeholder")

        /// 别名默认值(2026-09-23 本地化:EN 界面不再夹「我自己」;v2 PR1 多盘命名预设)。
        /// zh: "我自己";en: "Me"
        static let aliasDefault = String(localized: "birthform.alias.default")

        /// 日期 wheel sheet 标题(亦作日期行 accessibilityLabel;S03 拆分后 date-only)。
        /// zh: "选择出生日期";en: "Birth date"
        static let datePickerTitleDate = String(localized: "birthform.datePicker.title.date")

        /// 时刻 wheel sheet 标题(亦作时刻行 accessibilityLabel;S03 拆分后 hourAndMinute)。
        /// zh: "选择出生时刻";en: "Birth time"
        static let datePickerTitleTime = String(localized: "birthform.datePicker.title.time")

        /// 日期/时刻 wheel sheet 的「确定」按钮(2026-09-07:弹窗缺显式收起入口而加;
        /// 拨动即写回的 live 绑定,下滑手势同样保留已拨动的值。2026-12-19 起生辰表单
        /// 日期 / 时刻弹层与合盘日期弹层的确定不再只是收起——确认表盘当前显示的值,
        /// 见 DeepAnalysisViewModel.confirmDateWheelSelection;其余弹层仍只收起)。
        /// zh: "确定";en: "Done"
        static let pickerConfirm = String(localized: "birthform.picker.confirm")

        /// 「未选择，拨动表盘完成选择」提示(2026-09-19 去预填感:系统 wheel 无法空白
        /// 表盘,锚点只是位置非值,拨动才算选)。现役调用点只剩 AddHourSheet(补时辰
        /// 页:无「确定」步、CTA 直接重算,须拨动或点时辰格才算选);生辰 / 合盘的
        /// 日期弹层自 2026-12-19 起点确定即确认表盘所见,与之矛盾,已删(用户拍板)。
        /// zh: "未选择，拨动表盘完成选择";en: "Not selected yet — scroll to pick"
        static let dateUnselectedHint = String(localized: "birthform.datePicker.unselectedHint")


        /// 时辰快捷选字段标签(2026-09-23 合并后仅 AddHourSheet 补时辰页使用)。
        /// zh: "时辰快捷选(可选)";en: "Quick hour pick (optional)"
        static let hourQuickPickLabel = String(localized: "birthform.hourQuickPick.label")

        /// 性别字段标签。D5(2026-11-24 拍板):算法输入是出生时的生理性别,
        /// en 标签改 "Sex at birth" 与 T14 hint 措辞一致;zh 不变。
        /// zh: "性别";en: "Sex at birth"
        static let genderLabel = String(localized: "birthform.gender.label")

        /// 性别 chip「男」显示文案(tag 值 "male" 是后端契约,不本地化)。
        /// zh: "男";en: "Male"
        static let genderMale = String(localized: "birthform.gender.male")

        /// 性别 chip「女」显示文案(tag 值 "female" 是后端契约,不本地化)。
        /// zh: "女";en: "Female"
        static let genderFemale = String(localized: "birthform.gender.female")

        /// 性别必选校验错误(2026-09-19 去默认值:gender 未选不再默认 male)。
        /// zh: "请选择性别";en: "Please select your sex at birth"
        static let errorGenderRequired = String(localized: "birthform.error.genderRequired")

        /// 出生地字段标签。
        /// zh: "出生地";en: "Birthplace"
        static let birthplaceLabel = String(localized: "birthform.birthplace.label")

        /// CTA 标题。
        /// zh: "开始排盘";en: "Make my chart"
        static let ctaStart = String(localized: "birthform.cta.start")

        /// CTA loading 文案。
        /// zh: "排盘布算中";en: "Charting…"
        static let ctaLoading = String(localized: "birthform.cta.loading")
    }

    // MARK: - 城市搜索模块(S03,全球城市选择)

    /// 城市搜索(出生地选择,sheet 交互;决策 docs/城市搜索设计决策.md Q8)。
    enum CitySearch {
        /// sheet 标题。zh: "出生城市";en: "Birth city"
        static let title = String(localized: "city.search.title")

        /// 搜索框占位。zh: "搜索出生城市";en: "Search for a city"
        static let placeholder = String(localized: "city.search.placeholder")

        /// 取消按钮。zh: "取消";en: "Cancel"
        static let cancel = String(localized: "city.search.cancel")

        /// 最近选择区标题。zh: "最近选择";en: "Recent"
        static let recents = String(localized: "city.search.recents")

        /// 热门城市区标题。zh: "热门城市";en: "Popular"
        static let hot = String(localized: "city.search.hot")

        /// 无结果文案(带查询词)。
        /// zh: "未找到「%@」，试试拼音或英文名";en: "No results for \"%@\" — try pinyin or English"
        static func noResults(_ query: String) -> String {
            String(format: String(localized: "city.search.noResults"), query)
        }

        // -- 自定义地点(S05:经度 + IANA 时区必填)--

        /// 自定义地点入口。zh: "找不到出生地?自定义地点";en: "Can't find it? Custom location"
        static let customEntry = String(localized: "city.search.custom.entry")

        /// 选中自定义地点后的显示名。zh: "自定义地点";en: "Custom location"
        static let customPlace = String(localized: "city.search.custom.place")

        /// 句子里提到自定义地点时的写法。zh: "出生地";en: "your birthplace"
        static let placeInSentence = String(localized: "city.search.custom.placeInSentence")

        /// 经度字段标题。zh: "经度(东正西负)";en: "Longitude (E+/W−)"
        static let customLongitude = String(localized: "city.search.custom.longitude")

        /// 经度输入占位。zh: "如 116.4074 或 -118.24";en: "e.g. 116.4074 or -118.24"
        static let customLongitudeHint = String(localized: "city.search.custom.longitudeHint")

        /// 经度脚注。zh: "4 位小数足够(约 10 米);出生在医院基地、船上等冷门地点时使用"
        static let customLongitudeFooter = String(localized: "city.search.custom.longitudeFooter")

        /// 时区字段标题。zh: "时区(必选)";en: "Time zone (required)"
        static let customTimezone = String(localized: "city.search.custom.timezone")

        /// 时区选择占位。zh: "选择出生地时区";en: "Choose a time zone"
        static let customTimezonePrompt = String(localized: "city.search.custom.timezonePrompt")

        /// 确认按钮。zh: "使用自定义地点";en: "Use custom location"
        static let customConfirm = String(localized: "city.search.custom.confirm")

        /// 返回搜索按钮。zh: "返回搜索";en: "Back to search"
        static let customBack = String(localized: "city.search.custom.back")

        /// 经度校验错误。zh: "经度需为 -180 到 180 之间的数字"
        static let customErrorLongitude = String(localized: "city.search.custom.errorLongitude")

        /// 时区校验错误。zh: "请选择时区"
        static let customErrorTimezone = String(localized: "city.search.custom.errorTimezone")
    }

    // MARK: - 每日运势模块

    /// 每日运势模块。
    enum DailyFortune {

        // -- Header --

        /// "农历" 前缀(用于 "农历 七月初十" 这种拼接)。
        /// zh: "农历";en: "Lunar"
        static let lunarPrefix = String(localized: "dailyfortune.header.lunarPrefix")

        /// 页首短标签(V4 三行日期区第三行的 chip)。
        /// zh: "今日运势";en: "Daily Fortune"
        static let shortLabel = String(localized: "dailyfortune.header.shortLabel")

        /// 干支后缀(L2 行「丙子日」的「日」)。
        /// zh: "日";en: " Day"
        static let dayPillarSuffix = String(localized: "dailyfortune.header.dayPillarSuffix")

        // 十神释义 VO action 名(2026-09-29 D3)已随 2026-10-01 Today 定稿退役:
        // chips 出图后十神 chip 是真实 Button(VO 默认可点),命名 action 无存在
        // 必要。Swift 侧常量删除;xcstrings 条目按约束保留(孤儿条目惰性无害)。

        /// 解读小注免责(V4 hero 文本区脚注尾部)。
        /// zh: "解读仅供参照";en: "For reference only"
        static let disclaimer = String(localized: "dailyfortune.hero.disclaimer")

        // -- S6 结构化今日洞察(2026-09-30 BP 评审;仅本会话实现 S6,S1-S5 归
        //    bug worktree 分支 claude/bp-content-impl,合并即全集) --

        /// 领域行标签:事业。zh: "事业";en: "Work"
        static let insightWork = String(localized: "dailyfortune.insight.work")

        /// 领域行标签:关系。zh: "关系";en: "Relationships"
        static let insightRelationships = String(localized: "dailyfortune.insight.relationships")

        /// 领域行标签:精力。zh: "精力";en: "Energy"
        static let insightEnergy = String(localized: "dailyfortune.insight.energy")

        /// 今日信号区标签(确定性,流日五行对喜忌的 ↑↓)。zh: "今日信号";en: "Today's signal"
        static let insightSignal = String(localized: "dailyfortune.insight.signal")

        /// 信号降级注释:时辰未知(喜忌待补)。zh: "喜忌待补时辰，暂不标方向";en: "Favorable elements pending your birth hour"
        static let insightNoteHourUnknown = String(localized: "dailyfortune.insight.noteHourUnknown")

        /// 信号降级注释:从格(喜忌留空)。zh: "特殊格局，不下结论";en: "Special pattern — no elemental call"
        static let insightNoteSpecialPattern = String(localized: "dailyfortune.insight.noteSpecialPattern")

        /// 加载态主文案(S6:整屏空白改日期先行 + 骨架)。
        /// zh: "正在读取今天与你命盘的关系…";en: "Reading today against your chart…"
        static let loadingReading = String(localized: "dailyfortune.loading.reading")

        /// v4 解析失败小注(进 accessibilityValue;原文进日志)。
        /// zh: "解读内容格式异常，已显示通用参考";en: "Reading arrived in an unexpected format — showing the general reference"
        static let insightFormatDegraded = String(localized: "解读内容格式异常，已显示通用参考")

        /// "冲" 完整格式(2026-09-24 拍板:EN 用生肖动物名替裸地支)。
        /// zh: "冲%@"(@=地支,如 "冲午");en: "Clashes with %@"(@=动物名,如 "Clashes with Goat")
        static let chongWithFormat = String(localized: "dailyfortune.header.chongWith")

        /// "冲" targets 后缀(括号内说明冲到你的哪根柱)。
        /// zh: " (%@)"(@=原始位置串,如 " (年支午)");en: " (your %@)"(@=英文柱位,如 " (your Day Pillar)")
        static let chongTargetsFormat = String(localized: "dailyfortune.header.chongTargets")

        /// 构造"冲"标签。
        ///
        /// 中文: "冲午" / "冲午 (年支午)"(targets 原样,后端中文)
        /// 英文: "Clashes with Goat" / "Clashes with Goat (your Day Pillar)"
        ///   —— 2026-09-24 拍板:裸地支「Clashes: 未」对 EN 用户不可读,换生肖
        ///   动物名(地支→动物走 ZodiacHelper 单一事实源);targets 的「年支/
        ///   月支/日支/时支」前缀译成英文柱位,告诉用户"这跟你有没有关系"。
        ///   (演进自 09-23 位置词翻译版 chongTargetEn:该版保留地支字仍不够可读)
        ///
        /// `language` 显式参数供测试断言(不依赖设备语言,09-23 假红教训),
        /// 生产调用方走默认 `.current` 零改动。
        ///
        /// - Parameters:
        ///   - chong: 冲到的地支字(如 "午"),来自 backend day_chong 字段
        ///   - targets: 被冲到的四柱位置描述列表(如 ["年支午"]),空列表则不加 targets
        ///   - language: 显式语言(默认当前)
        /// - Returns: 完整本地化字符串
        static func chongLabel(
            chong: String, targets: [String], language: AppLanguage = AppLanguage.current
        ) -> String {
            if language == .en {
                let animal: String
                if let hit = ZodiacHelper.zodiacName(forZhi: chong) {
                    animal = hit
                } else {
                    // 查表 miss 不静默:记日志 + 保底显示原字(比崩/空白诚实)
                    AppLogger.app.warning(
                        "op=chongLabel.zhiMiss zhi=\(chong, privacy: .public) -> raw"
                    )
                    animal = chong
                }
                var label = String(format: chongWithFormat, animal)
                if !targets.isEmpty {
                    label += String(format: chongTargetsFormat, Self.enPillarPositions(targets))
                }
                return label
            }
            var label = String(format: chongWithFormat, chong)
            if !targets.isEmpty {
                label += String(format: chongTargetsFormat, targets.joined(separator: "、"))
            }
            return label
        }

        /// EN 柱位描述:后端 targets 形如 "日支未"(2 字柱位 + 地支),译成
        /// "Day & Hour Pillars" 这类英文柱位串。未识别形状原样保留
        /// (防御:后端改形状时宁可露中文也不丢信息),miss 记日志。
        /// internal 供测试(DailyFortuneHeroEnTests / DailyImageHeroCopyTests)。
        static func enPillarPositions(_ targets: [String]) -> String {
            let positions = ["年支": "Year", "月支": "Month", "日支": "Day", "时支": "Hour"]
            let translated = targets.map { raw -> String in
                guard raw.count == 3 else { return raw }
                let hit = positions[String(raw.prefix(2))]
                if hit == nil {
                    AppLogger.app.warning(
                        "op=chongLabel.targetParseMiss target=\(raw, privacy: .public) -> raw"
                    )
                }
                return hit ?? raw
            }
            let joined = translated.joined(separator: " & ")
            return translated.count > 1 ? "\(joined) Pillars" : "\(joined) Pillar"
        }

        // -- Empty View --

        /// 空态标题(zh="今日流日运势", en="Today's Daily Fortune")
        static let emptyTitle = String(localized: "dailyfortune.empty.title")

        /// 空态副标题 1(zh="未找到你的命盘存档。")
        static let emptySubtitle1 = String(localized: "dailyfortune.empty.subtitle1")

        /// 空态副标题 2(zh="可在「我的」重置命盘，重新填写出生信息。")
        static let emptySubtitle2 = String(localized: "dailyfortune.empty.subtitle2")

        // -- Interpretation Section --

        /// 解读区标题 + CTA 按钮标题(zh="今日解读", en="Today's Reading")
        static let interpretTitle = String(localized: "dailyfortune.interpret.title")

        // -- 今日五行细条 + 时辰谱/明日栏(2026-12-19 改版,
        //    docs/design-ref/today-v2/today-redesign.html;2026-11-21 数字对开 /
        //    气泡场的三个 field.* 常量随 TodayDuelSection / TodayBubbleFieldSection
        //    退役移除)--

        /// 今日五行区标(zh="今日五行", en="Today's elements")
        static let barsTitle = String(localized: "dailyfortune.bars.title")

        /// 底部第三栏标题(zh="明日", en="Tomorrow")
        static let tomorrowTitle = String(localized: "dailyfortune.tomorrow.title")

        /// 缓存标识(zh="24h 内已缓存，不消耗次数")
        static let interpretCached = String(localized: "dailyfortune.interpret.cached")

        /// 重试按钮文案(zh="重试", en="Retry")。按钮 2026-10-06 拍板移除后无
        /// 调用方——常量与 xcstrings key 有意保留(先例 = shiShenNoteAction)。
        static let interpretRetry = String(localized: "dailyfortune.interpret.retry")

        /// 静默重试小注(2026-09-24 失败降级:AI 失败 → 模板文案 + 后台静默重试;
        /// 2026-09-28 S02 改口说清「上面是通用参考」,与失败终态小注同口径)。
        /// zh: "以上为今日通用参考 · AI 解读重试中";en: "General guidance above · retrying AI reading"
        static let interpretRetrying = String(localized: "dailyfortune.interpret.retrying")

        /// 失败终态小注(2026-09-28 S02):正文位是引擎确定性模板,小注如实说明
        /// 「上面是通用参考」——不再直接露 `.failed(message)` 的原始错误标题
        /// (EN「Reading failed」与正文并存像自相矛盾);原 message 进
        /// accessibilityValue + VM 日志,可见性不丢。
        /// zh: "AI 解读暂未生成 · 以上为今日通用参考";en: "AI reading unavailable · above is general guidance for today"
        static let interpretFallbackNote = String(localized: "dailyfortune.interpret.fallbackNote")

        /// CTA 说明文字(zh="点击生成今日流日解读(约 50-80 字)")
        static let interpretCTA = String(localized: "dailyfortune.interpret.cta")

        /// 加载中文字(zh="推演中…", en="Divining…")。现役唯一调用点 = 离线兜底手动 CTA
        /// 按钮(interpretationCTABlock)的 loadingTitle——该按钮 isLoading 恒 false,
        /// 实际不上屏,键仍被引用故保留;推演态改用带时长的 interpretLoadingETA(2026-12-20)。
        static let interpretLoading = String(localized: "dailyfortune.interpret.loading")

        /// 推演态文字 + 时长预期(2026-12-20,用户拍板「让用户知道大概需要多少分钟」):
        /// z.ai GLM 保留 thinking,实测 7 次 66–191s;分钟数用户拍板定稿为 3
        /// (最长 191s ≈ 3.2 分钟——合盘 / 问事是严格向上取整,这一处不是,勿自行改数)。
        /// 改数字先看最新实测。
        /// zh: "推演中 · 约需 3 分钟";en: "Divining… about 3 min"
        static let interpretLoadingETA = String(localized: "dailyfortune.interpret.loadingETA")

        // -- VM 内错误 message(2026-09-24 二段:字面量收编,zh 值与旧字面量逐字相同)--

        /// 本地缓存读取失败。zh: "读取解读缓存失败，请重试";en: "Couldn't load your cached reading — please retry"
        static let interpretCacheReadFailed = String(localized: "dailyfortune.interpret.cacheReadFailed")

        /// 离线兜底·有历史解读。zh: "已保留历史解读，联网后可确认当前 AI 来源";en: "Your last reading is kept — go online to refresh it"
        static let interpretOfflineLegacy = String(localized: "dailyfortune.interpret.offlineLegacy")

        /// chartPayload 缺失(在线路径)。zh: "命盘数据读取失败，请下拉刷新重试";en: "Couldn't read your chart — pull to refresh and retry"
        static let interpretChartReadFailed = String(localized: "dailyfortune.interpret.chartReadFailed")

        /// chartPayload 缺失(离线路径)。zh: "命盘数据读取失败，请联网后下拉刷新重试";en: "Couldn't read your chart — get back online, then pull to refresh"
        static let interpretChartReadFailedOffline = String(localized: "dailyfortune.interpret.chartReadFailedOffline")

        // -- Tomorrow Preview --

        // -- 宜/忌 标签(Huangli + YiJi 共用)--

        /// 宜(zh="宜", en="Auspicious")
        static let yiLabel = String(localized: "dailyfortune.label.yi")

        /// 忌(zh="忌", en="Inauspicious")
        static let jiLabel = String(localized: "dailyfortune.label.ji")

        // -- Main View --

        /// 离线标识(zh="离线查看(展示本地缓存，不扣次数)")
        static let mainOffline = String(localized: "dailyfortune.main.offline")

        /// S09 降级版末尾静默提示(D7 触点 2:一行文字,不是弹窗;S10 已接线可点击
        /// → 打开补时辰 sheet)。
        /// zh: "这份运势只用了你的日柱。补上时辰可以看到时辰运势与喜忌。"
        /// en: "This reading uses only your day pillar. Add your birth hour to see hourly fortune and favorable elements."
        static let degradedHint = String(localized: "dailyfortune.main.degradedHint")

        /// S10 静默态(「我确实不知道」开启)末尾行降中性:如实陈述、不引导不催促
        /// (行保留可点击——入口在,提示不在)。
        /// zh: "此运势基于你的日柱呈现。";en: "This reading is based on your day pillar."
        static let degradedHintSilent = String(localized: "dailyfortune.main.degradedHintSilent")

        // -- S4 问事窗(2026-10-25,今日问事.html;消费方 DailyAskView)--

        /// 聊天页临时会话的顶栏标题 / 问事窄条标题(AI 气泡内的署名小标 2026-12-20
        /// 退役,TASK-43)。zh: "问事";en: "Ask"
        static let askTitle = String(localized: "dailyfortune.ask.title")

        /// 问事窄条短引导格式(@=十神显示名,如 "比肩";2026-11-03 窄条化
        /// 由长引导句改短,一行放得下)。zh: "%@当值 · 有事来问";
        /// en: "%@ day · your move"
        static let askComposerLineFormat = String(localized: "dailyfortune.ask.composerLine")

        /// 开场白格式(@1=十神显示名,@2=宜词条前二,@3=忌词条前二)。
        /// zh: "这里的盘我看好了:%1$@当值，宜%2$@，忌%3$@。挑一条问，或直接说你的事。"
        static let askOpeningFormat = String(localized: "dailyfortune.ask.opening")

        /// 输入框占位(2026-12-20 TASK-43 改短:开场白已交代「挑一条问，或直接
        /// 说你的事」，占位只留一句)。zh: "说你的事";en: "Ask about your day"
        static let askInputPlaceholder = String(localized: "dailyfortune.ask.inputPlaceholder")

        /// 作答降级告知(S4c 起 ServicePendingAskAnswerer = 上下文不可组装
        /// 时的降级,离线兜底缺 chartPayload/token;原文案「服务接入中」已失真)。
        /// zh: "今天的盘面还没就绪——稍候片刻，再回来问。"
        static let askPendingReply = String(localized: "dailyfortune.ask.pendingReply")

        /// 作答失败气泡(网络/端点错误,原文进日志)。失败态消息:不进对话上文、
        /// 不落盘,作最后一条时可重试(TASK-43,2026-12-20)。
        /// zh: "这一条没能作答，稍后再试。";en: "That one couldn't be answered — try again in a moment."
        static let askReplyFailed = String(localized: "dailyfortune.ask.replyFailed")

        /// 命盘信息不完整气泡(存档快照缺出生信息;恢复路径 = 重新排盘)。
        /// zh: "命盘信息不完整——请重新排盘后再问。"
        static let askReplyBirthUnavailable = String(localized: "dailyfortune.ask.replyBirthUnavailable")

        /// 失败气泡下方的「重试」按钮(TASK-43,2026-12-20)。zh: "重试";
        /// en: "Retry"
        static let askRetry = String(localized: "dailyfortune.ask.retry")

        /// 余额签(问事窄条行内尾部 + 聊天页 header 副题;%ld = 试用+已购合计)。
        /// zh: "剩余 %ld 问";en 带复数变体(one "%ld question left" / other
        /// "%ld questions left",红队审查补——余额 1 时不再 "1 questions left")
        static let askBalanceRemainingFormat = String(localized: "dailyfortune.ask.balanceRemaining")
        static func askBalanceRemaining(_ count: Int) -> String {
            String(format: askBalanceRemainingFormat, count)
        }

        /// 次数尽卡片标题(402 / 本地 0 余额;问事框 0 次形态同文案)。
        /// zh: "问事次数已用完"
        static let askCreditsTitle = String(localized: "dailyfortune.ask.creditsTitle")

        /// 次数尽卡片说明。zh: "装机赠送的三次已用完——加购一包，接着问。"
        static let askCreditsHint = String(localized: "dailyfortune.ask.creditsHint")

        /// 加购 CTA(次数尽卡片按钮 + 问事窄条 0 次形态尾部签;价格只在购买墙显示)。
        /// zh: "+15 问，继续问事"
        static let askBuyEntryCta = String(localized: "dailyfortune.ask.buyEntryCta")

        /// 问事框整体 a11y 标签。zh: "打开问事对话";en: "Open the ask conversation"
        static let askComposerA11y = String(localized: "dailyfortune.ask.composerA11y")

        /// 聊天页关闭钮 a11y。zh: "关闭";en: "Close"
        static let askCloseA11y = String(localized: "dailyfortune.ask.closeA11y")

        /// 发送钮 a11y。zh: "发送";en: "Send"
        static let askSendA11y = String(localized: "dailyfortune.ask.sendA11y")

        /// 作答在飞输入指示 a11y(VO 用户发送后的状态反馈)。zh: "正在作答";
        /// en: "Answering"
        static let askTypingA11y = String(localized: "dailyfortune.ask.typingA11y")

        /// 作答在飞的时长预期(2026-12-20,用户拍板「让用户知道大概需要多少分钟」):
        /// 打字气泡下的小字。实测 2 次 29–36s,向上取整写 1 分钟。
        /// zh: "思考中 · 约需 1 分钟";en: "Thinking… about 1 min"
        static let askThinkingETA = String(localized: "dailyfortune.ask.thinkingETA")

        // -- S多会话抽屉(2026-11-04,今日问事-多会话.html 定稿;消费方 DailyAskView/AskConversationStore)--

        /// 抽屉标题。zh: "问事录";en: "Ask Log"
        static let askDrawerTitle = String(localized: "dailyfortune.ask.drawerTitle")

        /// 新开一问 chip(抽屉头 + 只读提示条)。zh: "+ 新开一问";
        /// en: "+ New thread"
        static let askDrawerNew = String(localized: "dailyfortune.ask.drawerNew")

        /// 抽屉「今天」分组标。zh: "今天";en: "Today"
        static let askDrawerToday = String(localized: "dailyfortune.ask.drawerToday")

        /// 抽屉「往日」分组标。zh: "往日";en: "Earlier"
        static let askDrawerPast = String(localized: "dailyfortune.ask.drawerPast")

        /// 往日行只读签。zh: "只读";en: "Read-only"
        static let askReadonlyBadge = String(localized: "dailyfortune.ask.readonlyBadge")

        /// 往日只读提示条(输入栏让位)。zh: "往日会话 · 只读——今天的盘已换,
        /// 接着问请新开一问";en: "Past day, read-only. The chart has moved on —
        /// start a new thread to keep asking"
        static let askReadonlyHint = String(localized: "dailyfortune.ask.readonlyHint")

        /// 往日只读提示条·离线陈旧页变体(页面日落后墙钟日:新开一问也不可,
        /// chip 已隐藏——文案不得再指引一个不存在的动作)。zh: "往日会话 ·
        /// 只读——今日盘面尚未获取,联网刷新后可继续问事";en: "Past day,
        /// read-only. Today's chart hasn't loaded yet — refresh online to
        /// keep asking"
        static let askReadonlyHintStale = String(localized: "dailyfortune.ask.readonlyHintStale")

        /// 抽屉脚注。zh: "会话随当天的盘走 · 隔日转只读";
        /// en: "Threads live with the day's chart, then turn read-only"
        static let askDrawerFoot = String(localized: "dailyfortune.ask.drawerFoot")

        /// 抽屉空态(尚无任何落盘会话)。zh: "首问发出后，会话在这里成线";
        /// en: "Threads land here after your first question"
        static let askDrawerEmpty = String(localized: "dailyfortune.ask.drawerEmpty")

        /// 抽屉钮 a11y。zh: "打开会话列表";en: "Open conversation list"
        static let askMenuA11y = String(localized: "dailyfortune.ask.menuA11y")

        /// 行尾时间签「昨天」。zh: "昨天";en: "Yesterday"
        static let askTimeYesterday = String(localized: "dailyfortune.ask.timeYesterday")

        /// 问事框引导句(组装见 DailyAskModel.make)。
        static func askComposerLine(relation: String) -> String {
            String(format: askComposerLineFormat, relation)
        }

        /// 开场白(组装见 DailyAskModel.make;词条与屏上宜忌双列同源)。
        static func askOpening(relation: String, yi: String, ji: String) -> String {
            String(format: askOpeningFormat, relation, yi, ji)
        }
    }

    // MARK: - 合盘模块(DualPillarsTable / SyncedFortuneTable;i18n 补录 2026-08-29)

    /// 合盘结果态(DualPillarsTable 双盘对比 + SyncedFortuneTable 流年同步)。
    /// 注:行内显示值(personA/personB/sync)来自后端中文真值,由
    /// `SyncedFortuneTable.rowText` 按语言换写,不走本表。
    enum Compatibility {
        // -- 双盘对比 --

        /// detail 态快照缺失错误态(2026-09-24 二段:字面量收编,zh 逐字同旧)。
        /// zh: "命盘数据读取失败";en: "Couldn't read your chart data"
        static let errorChartReadFailed = String(localized: "hepan.error.chartReadFailed")

        /// 区块 kicker(EN 全大写 latinCaps——大字距只留给全大写,DESIGN.md 09-28)。
        /// zh: "双盘对比";en: "TWO CHARTS, SIDE BY SIDE"
        static let dualTitle = String(localized: "hepan.dual.title")

        /// 年柱位标签(DualPillarSource.from(a:b:) 生产数据用;EN 单词短形,
        /// "Year Pillar" 在四列窄头会折行破坏对齐,2026-10-07)。
        /// zh: "年柱";en: "Year"
        static let dualYearPillar = String(localized: "hepan.dual.yearPillar")

        /// 月柱位标签(EN 短形,同年柱)。
        /// zh: "月柱";en: "Month"
        static let dualMonthPillar = String(localized: "hepan.dual.monthPillar")

        /// 日柱位标签(EN 短形,同年柱)。
        /// zh: "日柱";en: "Day"
        static let dualDayPillar = String(localized: "hepan.dual.dayPillar")

        /// 时柱位标签(EN 短形,同年柱)。
        /// zh: "时柱";en: "Hour"
        static let dualHourPillar = String(localized: "hepan.dual.hourPillar")

        // -- 日主方向中轴(S4,2026-09-29;DayMasterRelationPhrase 派生)--

        /// 中轴相生短语(生成方在前,方向客户端查表派生)。
        /// 2026-10-07 去掉「· 关系标签」后缀(对齐同气先例):方向短语已含类别,
        /// 类别词由评估卡承载,一屏不说两遍;EN 界面也不再拼进后端标签原值。
        /// %1$@%2$@ = 生成方日干+五行,%3$@%4$@ = 受生方。
        /// zh: "日主 %1$@%2$@生%3$@%4$@"
        /// en: "Day master %1$@ %2$@ generates %3$@ %4$@"
        static func dualAxisGenerate(
            _ g1: String, _ e1: String, _ g2: String, _ e2: String
        ) -> String {
            String(format: String(localized: "hepan.dual.axisGenerate"), g1, e1, g2, e2)
        }

        /// 中轴相克短语(克方在前;2026-10-07 同上去后缀)。
        /// zh: "日主 %1$@%2$@克%3$@%4$@"
        /// en: "Day master %1$@ %2$@ controls %3$@ %4$@"
        static func dualAxisOvercome(
            _ g1: String, _ e1: String, _ g2: String, _ e2: String
        ) -> String {
            String(format: String(localized: "hepan.dual.axisOvercome"), g1, e1, g2, e2)
        }

        /// 中轴同气短语(无后缀标签——与「同气」重复)。
        /// zh: "日主 %1$@%2$@ 与 %3$@%4$@ 同气"
        /// en: "Day masters %1$@ %2$@ and %3$@ %4$@ share one element"
        static func dualAxisSameQi(
            _ g1: String, _ e1: String, _ g2: String, _ e2: String
        ) -> String {
            String(format: String(localized: "hepan.dual.axisSameQi"), g1, e1, g2, e2)
        }

        // -- 流年同步 --

        /// 区块 kicker(EN 全大写 latinCaps,同 dualTitle)。
        /// zh: "流年同步 · 未来三年";en: "YEARLY SYNC · THE NEXT THREE YEARS"
        static let syncedTitle = String(localized: "hepan.synced.title")

        /// 列头「年份」。
        /// zh: "年份";en: "Year"
        static let syncedYear = String(localized: "hepan.synced.year")

        /// 列头「{名字}的流年」(2026-09-27 A/B 代号 → 名字;%@ = 对方称呼,
        /// 用于 B 列;A 列恒「你」,用下方 `syncedYourYear` 固定文案——
        /// 组合式套「你/you」会产出「你 的流年」空格伪影 /「you's year」语法错误)。
        /// 英文写 cycle:流年名移到年份下面,这一列只剩大运。
        /// zh: "%@的流年";en: "%@'s cycle"
        static func syncedPersonYear(_ name: String) -> String {
            String(format: String(localized: "hepan.synced.personYear"), name)
        }

        /// A 列(命主本人)列头固定文案(称呼恒「你/you」,无需格式化)。
        /// zh: "你的流年";en: "Your cycle"
        static let syncedYourYear = String(localized: "hepan.synced.yourYear")

        /// A 盘(命主本人)在合盘全文中的称呼(2026-09-27:用户拍板 A 恒用「你」,
        /// 而非命主 alias)。**prompt 输入语义**:此值进 v4 模板 name_a 与流年
        /// 同步表 → 渲染后 prompt_hash;en 必须小写 "you"(2026-10-07 review
        /// 修订:曾随头部 UI 改 "You" = 全量 EN 合盘 prompt_hash 变更,后端
        /// 缓存集体失效 + 用户重新扣次数)。UI 显示位用 selfDisplay。
        /// zh: "你";en: "you"
        static let selfReferenceYou = String(localized: "hepan.names.self")

        /// A 盘(命主本人)在 UI 显示位(头部人物牌 / 双盘列头 / 五行分布列头)
        /// 的称呼(2026-10-07:头部「我/Me」并入「你」,EN 取句首大写 You)。
        /// 与 selfReferenceYou 分键:显示想要大写、prompt 必须小写——共键会让
        /// 大小写调整渗进 prompt_hash(缓存全失效,见 selfReferenceYou 注释)。
        /// zh: "你";en: "You"
        static let selfDisplay = String(localized: "hepan.names.selfDisplay")

        /// 列头「同步」。
        /// zh: "同步";en: "Sync"
        static let syncedSync = String(localized: "hepan.synced.sync")

        // -- 五行分布(BP #4,2026-10-01,ElementBalanceSection)--

        /// 区块 kicker(EN 全大写 latinCaps,同 dualTitle)。
        /// zh: "五行分布 · 干支各八字";en: "ELEMENT BALANCE · EIGHT CHARACTERS EACH"
        static let balanceTitle = String(localized: "hepan.balance.title")

        /// 合盘解读推演态文字 + 时长预期(2026-12-20,用户拍板「让用户知道大概需要
        /// 多少分钟」):z.ai GLM 保留 thinking,实测 6 次 97–295s(免费 / 付费合计),
        /// 按最长值向上取整写 5 分钟。改数字先看最新实测。
        /// zh: "推演中 · 约需 5 分钟";en: "Pairing… about 5 min"
        static let interpretGenerating = String(localized: "hepan.interpret.generating")

        /// 首列表头。
        /// zh: "五行";en: "Element"
        static let balanceElement = String(localized: "hepan.balance.element")

        /// 时辰未知脚注。
        /// zh: "有一方时辰未知时，按实际字数计";en: "Counted over known characters when an hour is missing"
        static let balanceHourUnknownNote = String(localized: "hepan.balance.hourUnknownNote")
    }

    // MARK: - Profile(2026-08-13 onboarding 三屏重构:立场/隐私完整版下沉到关于页)

    /// Profile 模块。
    enum Profile {
        /// 立场标题(为什么可信)。
        /// zh: "为什么可信";en: "Why trust it"
        static let aboutStanceTitle = String(localized: "profile.about.stanceTitle")

        /// 立场 1(排盘确定性)。
        /// zh: "同一组生辰，同一张盘";en: "Same birth data, same chart"
        static let aboutStance1 = String(localized: "profile.about.stance1")

        /// 立场 2(喜忌规则引擎)。
        /// zh: "喜忌由规则判，AI 只润色";en: "Rules decide, AI polishes"
        static let aboutStance2 = String(localized: "profile.about.stance2")

        /// 立场 3(特例如实标注)。
        /// zh: "命局有特例，如实标注";en: "Edge cases are labeled honestly"
        static let aboutStance3 = String(localized: "profile.about.stance3")

        /// 隐私标题。
        /// zh: "隐私与数据";en: "Privacy & data"
        static let aboutPrivacyTitle = String(localized: "profile.about.privacyTitle")

        /// 意见反馈行(mailto 公开邮箱,自动附版本 / 系统 / 语言,不附生辰)。
        /// zh: "意见反馈";en: "Send Feedback"
        static let aboutFeedback = String(localized: "profile.about.feedback")

        /// 反馈邮件主题。
        /// zh: "观命 意见反馈";en: "KnowFate Feedback"
        static let feedbackMailSubject = String(localized: "profile.about.feedbackSubject")

        /// 无邮件账户时的提示标题。
        /// zh: "无法打开邮件";en: "Can't Open Mail"
        static let feedbackMailFailedTitle = String(localized: "profile.about.feedbackMailFailedTitle")

        /// 无邮件账户时的提示正文(%@ = 公开邮箱)。
        /// zh: "请发送邮件至 %@";en: "Please email us at %@"
        static func feedbackMailFailedBody(_ email: String) -> String {
            String(format: String(localized: "profile.about.feedbackMailFailedBody"), email)
        }

        /// 隐私 1(T11 改错:登录后命盘会同步到服务器,旧「只在你手机上」不实)。
        /// zh: "不登录也能使用全部功能；登录后，命盘会同步到我们的服务器，换手机也能恢复。"
        /// en: "Everything works without an account. If you sign in, your charts sync to our servers…"
        static let aboutPrivacy1 = String(localized: "profile.about.privacy1")

        /// 隐私 2(T11 改错:排盘在后端、解读是第三方 AI 生成且收到出生时间
        /// 与性别,旧「密钥保管在后端」只说了一半)。服务商按 D4 拍板点名
        /// (Z.ai 与 DeepSeek)——**以生产 .env 实际配置为准**,换服务商须
        /// 同步改三语值。
        /// zh: "排盘在我们的服务器完成；解读由第三方 AI 服务（Z.ai 与 DeepSeek）生成，它会收到命盘数据、出生时间和性别。"
        /// en: "Charts are calculated on our servers. Readings are written by third-party AI services (Z.ai and DeepSeek), which receive…"
        static let aboutPrivacy2 = String(localized: "profile.about.privacy2")

        /// 隐私 3(2026-12-17 改回「不跟踪」口径:TelemetryDeck 的 App ID 一直是空值、
        /// 实际不上报,网站隐私政策 v0.4 已删去匿名统计披露,关于页与之同口径;
        /// 口径与数据授权文案(确认排盘复选框 birthConfirm.dataConsent / 老用户补授权
        /// sheet dataConsent.body)末句一致(en 逐字相同)。将来填入
        /// TELEMETRYDECK_APP_ID 时须同时改回本条并加回政策的匿名统计条)。
        /// zh: "我们不跟踪你，不卖数据。"
        /// en: "We don't track you or sell your data."
        static let aboutPrivacy3 = String(localized: "profile.about.privacy3")

        /// 隐私 4(T11 新增:合盘称呼与问事原文也发给 AI——对齐 Apple 5.1.2(i)
        /// 「清楚披露发给谁」)。
        /// zh: "合盘时填写的称呼、问事时输入的问题,也会发给 AI 服务用于生成回答。"
        static let aboutPrivacy4 = String(localized: "profile.about.privacy4")

        // -- S10 补时辰常驻入口(D7:静默态下唯一保留的主动入口)--

        /// 命主卡「补充出生时刻」入口行(命盘时辰未知时显示)。
        /// zh: "补充出生时刻";en: "Add birth time"
        static let addHourEntry = String(localized: "profile.addHour.entry")

        /// 静默态开启时入口行的注(入口保留,如实标注状态)。
        /// zh: "已设为不再提醒;点击可重新打开提示"
        /// en: "Reminders are off — tap to turn them back on"
        static let addHourSilentNote = String(localized: "profile.addHour.silentNote")

        /// 「修改出生信息」入口行(TASK-32.8;有当前盘时显示)。
        /// zh: "修改出生信息";en: "Edit birth details"
        static let editBirthEntry = String(localized: "profile.editBirth.entry")

        // -- 看别人的盘(TASK-49.2)--

        /// 命主块小字:正在看别人的盘(看自己时沿用原「我的命盘 · 命主」)。
        /// zh: "正在看 · 他人的命盘";en: "Viewing · someone else's chart"
        static let identityOther = String(localized: "profile.identity.other")

        /// 「修改出生信息」入口行:正在看别人的盘(%@ = 称呼)。
        /// zh: "修改%@的出生信息";en: "Edit %@'s birth details"
        static func editBirthEntryOther(_ alias: String) -> String {
            String(format: String(localized: "profile.editBirth.entryOther"), alias)
        }

        /// 入口行右侧小字(「修改出生信息」行;「看别人的盘」行的小字另有一键)。
        /// zh: "填错了，更正";en: "Fix a mistake"
        static let editBirthHint = String(localized: "profile.editBirth.hint")

        /// 「看别人的盘」入口行(有自己的盘时显示;TASK-49.3)。
        /// zh: "看别人的盘";en: "View someone else's chart"
        static let viewOtherEntry = String(localized: "profile.viewOther.entry")

        /// 同一行,正在看别人时的标题。
        /// zh: "再换一个人看";en: "View another person's chart"
        static let viewOtherAgain = String(localized: "profile.viewOther.again")

        /// 入口行右侧小字。zh: "命书留在你这里";en: "Your reading stays with you"
        static let viewOtherHint = String(localized: "profile.viewOther.hint")

        // -- 已购归属行(TASK-49.5)--

        /// zh: "属于：我自己的命盘";en: "For: my own chart"
        static let purchaseOwnerOwn = String(localized: "profile.purchase.owner.own")

        /// zh: "属于：%@的命盘";en: "For: %@'s chart"
        static func purchaseOwnerOther(_ alias: String) -> String {
            String(format: String(localized: "profile.purchase.owner.other"), alias)
        }

        /// zh: "属于：%@ 出生的命盘";en: "For: chart born %@"
        static func purchaseOwnerBirthDate(_ date: String) -> String {
            String(format: String(localized: "profile.purchase.owner.birthDate"), date)
        }

        /// zh: "不在这台手机上：重新填一次出生信息就能看"
        static let purchaseOwnerMissing = String(localized: "profile.purchase.owner.missing")

        // -- 重置命盘确认弹窗(D2,2026-11-06 从裸中文迁入)--

        /// 重置确认弹窗标题。
        /// zh: "确定要清空所有命盘和解读记录吗?";en: "Erase every chart and reading?"
        static let resetConfirmTitle = String(localized: "profile.reset.confirmTitle")

        /// 重置确认弹窗长文案(域定义收口 2026-10-17:不可恢复警告 + 清空范围
        /// + 登录/语言/购买不受影响 + 同生辰重排恢复已购)。
        /// zh: "此操作不可恢复。所有命盘、合盘记录(含名单)与解读缓存都会被清空;登录状态、语言设置、购买记录不受影响——同一生辰重新排盘后，已购内容自动恢复。"
        /// en: "This cannot be undone. All charts, compatibility records (including the saved list), and cached interpretations will be cleared. Your sign-in, language settings, and purchases are unaffected — after re-charting the same birth data, purchased content unlocks automatically."
        static let resetConfirmMessage = String(localized: "profile.reset.confirmMessage")

        /// 重置确认弹窗destructive按钮(en 沿用既有字面键译文 "Reset now")。
        /// zh: "确定重置";en: "Reset now"
        static let resetConfirmAction = String(localized: "profile.reset.confirmAction")

        /// 重置失败弹窗标题(D2 同族补收:确认弹窗迁 L10n 时失败弹窗
        /// 标题漏迁,en/zh-hant 直出中文)。
        /// zh: "重置失败";en: "Reset failed"
        static let resetFailedTitle = String(localized: "profile.reset.failedTitle")
    }

    // MARK: - M4 健康输入两问(ChapterReadingInputForm 消费;i18n 补录 2026-08-29)

    /// M4 精力曲线「生成前两问」(阅读页页内表单;2026-11-08 目录批章名更新,原健康续航)。
    /// `required` / `cta.*` 与 M5 财富两问共用引用(key 不重复建)。
    /// 选项 value(睡眠/疲劳/体重/情绪/其他)是提交 payload,不本地化,不进本表。
    enum HealthForm {
        /// 表单下的说明。zh: "提交后本章按你的情况生成 · 信息仅用于本命主的健康章，不进入其它章节"
        /// en: "This chapter is written around your answers. They're used here only, not in any other chapter."
        static let note = String(localized: "healthform.note")

        /// 章头 kicker。
        /// zh: "第 伍 章 · 生成前两问";en: "Chapter V · Two questions first"
        static let kicker = String(localized: "healthform.kicker")

        /// 章题。
        /// zh: "精力曲线 · 因你而异";en: "Energy curve · shaped by you"
        static let title = String(localized: "healthform.title")

        /// 副题(章题之下)。
        /// zh: "这一章结合你的年龄与近况推演，答案只影响本章内容。仅供参考，不替代医生。"
        /// en: "This chapter draws on your age and current state. Your answers shape this chapter only. For reference — not medical advice."
        static let subtitle = String(localized: "healthform.subtitle")

        /// Q1 问题名。
        /// zh: "你的年龄";en: "Your age"
        static let ageQuestion = String(localized: "healthform.age.question")

        /// 「必答」朱红小字(M4/M5 共用)。
        /// zh: "必答";en: "Required"
        static let required = String(localized: "healthform.required")

        /// 年龄减小按钮 accessibilityLabel。
        /// zh: "减小年龄";en: "Decrease age"
        static let ageDecrease = String(localized: "healthform.age.decrease")

        /// 年龄增大按钮 accessibilityLabel。
        /// zh: "增大年龄";en: "Increase age"
        static let ageIncrease = String(localized: "healthform.age.increase")

        /// stepper 年龄值(zh "30 岁" / en "30 yrs")。
        static func ageValue(_ age: Int) -> String {
            String(format: String(localized: "healthform.age.value"), age)
        }

        /// Q2 问题名。
        /// zh: "近来的身体状况";en: "How you've been feeling"
        static let concernQuestion = String(localized: "healthform.concern.question")

        /// chip「睡眠」短标。zh: "睡眠";en: "Sleep"
        static let concernSleep = String(localized: "healthform.concern.sleep")

        /// chip「疲劳」短标。zh: "疲劳";en: "Fatigue"
        static let concernFatigue = String(localized: "healthform.concern.fatigue")

        /// chip「体重」短标。zh: "体重";en: "Weight"
        static let concernWeight = String(localized: "healthform.concern.weight")

        /// chip「情绪」短标。zh: "情绪";en: "Mood"
        static let concernMood = String(localized: "healthform.concern.mood")

        /// chip「其他」短标。zh: "其他";en: "Other"
        static let concernOther = String(localized: "healthform.concern.other")

        /// 「睡眠」选中 detail 注。
        /// zh: "入睡难 / 醒得早 / 不解乏";en: "Hard to fall asleep / waking early / unrefreshed"
        static let concernSleepDetail = String(localized: "healthform.concern.sleep.detail")

        /// 「疲劳」选中 detail 注。
        /// zh: "工作日长期精力不济";en: "Running on empty on workdays"
        static let concernFatigueDetail = String(localized: "healthform.concern.fatigue.detail")

        /// 「体重」选中 detail 注。
        /// zh: "代谢 / 食欲 / 体型";en: "Metabolism / appetite / body shape"
        static let concernWeightDetail = String(localized: "healthform.concern.weight.detail")

        /// 「情绪」选中 detail 注。
        /// zh: "焦虑 / 低落 / 易怒";en: "Anxiety / low mood / irritability"
        static let concernMoodDetail = String(localized: "healthform.concern.mood.detail")

        /// 「其他」选中 detail 注。
        /// zh: "暂无法填细节，仅告知大类";en: "No details for now — just the category"
        static let concernOtherDetail = String(localized: "healthform.concern.other.detail")

        /// 提交 CTA 标题(M4/M5 共用)。
        /// zh: "生成本章";en: "Generate this chapter"
        static let ctaGenerate = String(localized: "healthform.cta.generate")

        /// 提交 CTA loading(M4/M5 共用)。
        /// zh: "生成中…";en: "Divining…"
        static let ctaLoading = String(localized: "healthform.cta.loading")

        /// CTA 之下「稍后」Micro 注(M4/M5 共用)。
        /// zh: "稍后在章节内补答也可";en: "You can also answer later in the chapter"
        static let ctaLater = String(localized: "healthform.cta.later")
    }

    // MARK: - M5 财富输入表单(WealthInputForm;i18n 补录 2026-08-29)

    /// M5 生财之道「生成前两问」输入 sheet(2026-11-08 目录批章名更新,原财富结构)。
    /// 章头「取消」走 `L10n.Common.cancel`,「必答」/「生成本章」等走 `L10n.HealthForm`(共用)。
    /// preference value(保守/平衡/进攻)是提交 payload,不本地化,不进本表。
    enum WealthForm {
        /// 表单下的说明。zh: "提交后本章按你的情况生成 · 信息仅用于本命主的财富章，不进入其它章节"
        /// en: "This chapter is written around your answers. They're used here only, not in any other chapter."
        static let note = String(localized: "wealthform.note")

        /// 章头 kicker。
        /// zh: "第 陆 章 · 生成前两问";en: "Chapter VI · Two questions first"
        static let kicker = String(localized: "wealthform.kicker")

        /// 章题。
        /// zh: "生财之道 · 因你而异";en: "How you earn · shaped by you"
        static let title = String(localized: "wealthform.title")

        /// 副题(章题之下)。
        /// zh: "这一章结合你的资产概况与风险偏好推演，答案只影响本章内容。自我认知参考，不构成投资建议。"
        /// en: "This chapter draws on your assets and risk appetite. Your answers shape this chapter only. Self-knowledge only — not investment advice."
        static let subtitle = String(localized: "wealthform.subtitle")

        /// Q1 问题名(问题标签与 TextField 标题共用同一 key)。
        /// zh: "资产 / 收入概况";en: "Assets & income snapshot"
        static let assetsQuestion = String(localized: "wealthform.assets.question")

        /// Q1 输入占位。
        /// zh: "如:中等收入，有积蓄，无房产";en: "e.g. median income, some savings, no property"
        static let assetsPlaceholder = String(localized: "wealthform.assets.placeholder")

        /// Q1 脚注(计数器左侧)。
        /// zh: "可粗略，不需精确数字";en: "Rough is fine — no exact numbers"
        static let assetsHint = String(localized: "wealthform.assets.hint")

        /// Q2 问题名。
        /// zh: "风险偏好";en: "Risk appetite"
        static let riskQuestion = String(localized: "wealthform.risk.question")

        /// chip「保守」短标。zh: "保守";en: "Conservative"
        static let riskConservative = String(localized: "wealthform.risk.conservative")

        /// chip「平衡」短标。zh: "平衡";en: "Balanced"
        static let riskBalanced = String(localized: "wealthform.risk.balanced")

        /// chip「进攻」短标。zh: "进攻";en: "Aggressive"
        static let riskAggressive = String(localized: "wealthform.risk.aggressive")

        /// 「保守」选中 hint 注。
        /// zh: "保本为先，不愿承担亏损";en: "Capital first — no losses please"
        static let riskConservativeHint = String(localized: "wealthform.risk.conservative.hint")

        /// 「平衡」选中 hint 注。
        /// zh: "中等风险，稳健增长";en: "Moderate risk, steady growth"
        static let riskBalancedHint = String(localized: "wealthform.risk.balanced.hint")

        /// 「进攻」选中 hint 注。
        /// zh: "高波动换高回报可能";en: "High volatility for a shot at high returns"
        static let riskAggressiveHint = String(localized: "wealthform.risk.aggressive.hint")
    }

    // MARK: - 问事次数包购买墙(S4c C3)

    /// 问事次数包购买墙文案(消费方 AskPaywallView)。
    enum AskPaywall {
        /// zh: "问事次数包";en: "Ask Credit Pack"
        static let title = String(localized: "paywall.askpack.title")

        /// zh: "拾伍问 · 用完为止 · 不过期"
        static let subtitle = String(localized: "paywall.askpack.subtitle")

        /// CTA 格式(%@ = StoreKit displayPrice / 兜底价)。
        /// zh: "+15 问(%@)"
        static let ctaFormat = String(localized: "paywall.askpack.ctaFormat")
        static func cta(price: String) -> String {
            String(format: ctaFormat, price)
        }

        // 「消耗型 · 用完为止」价格行尾注随价格块退役(2026-12-14 付费墙改版 D2),
        // 消耗型语义由副题「用完为止」与下面的说明行承载。

        /// 说明行(按钮下小字):消耗型 + 退款扣回口径(与后端 webhook 行为一致的诚实告知)。
        /// zh: "次数包为消耗型项目，用完为止;退款按 Apple 政策处理，未用次数将被扣回。"
        static let note = String(localized: "paywall.askpack.note")
    }

    // MARK: - 付费墙法律注(TASK-04,两付费墙共用)

    /// 付费墙法律注文案(免责/条款消费方 PaywallLegalFooter,两付费墙共用;
    /// bindingNotice 例外——仅命盘绑定型付费墙 PaywallView 直用,禁进 footer,
    /// 问事次数包不绑命盘)。
    enum PaywallLegal {
        /// 免责一行(命理内容口径,审核要求)。
        /// zh: "内容仅供娱乐参考";en: "For entertainment purposes only"
        static let disclaimer = String(localized: "paywall.legal.disclaimer")

        /// 使用条款(EULA)链接标题,跳 Apple 标准许可协议页。
        /// zh: "使用条款";en: "Terms of Use (EULA)"
        static let terms = String(localized: "paywall.legal.terms")

        /// 隐私政策链接标题(付费墙 footer 与「我的 · 关于」共用,跳官网 /privacy)。
        /// zh: "隐私政策";en: "Privacy Policy"
        static let privacy = String(localized: "paywall.legal.privacy")

        /// 按钮下小字:买断 + 改绑承诺。原 D1-B(2026-11-22)「更正出生信息需
        /// 重新购买」已被 TASK-32 改绑规则(2026-12-13,MONETIZATION.md §修改出生
        /// 信息)推翻——每笔购买可免费改绑到更正后的命盘一次;2026-12-14 付费墙
        /// 改版 P0 改成正面说法,从按钮上方移到按钮下方。不写时限,不逐项列不能
        /// 转的情形(新盘时辰未知 / 已退款 / 合盘对方存档不在),由改绑确认框说明。
        /// 仅命盘绑定型付费墙消费(问事次数包不绑命盘,不用)。
        /// zh: "一次买断，不含订阅 · 出生信息填错可免费更正一次"
        static let bindingNotice = String(localized: "paywall.binding.notice")
    }

    // MARK: - 付费墙购买成功 / 恢复没找到(2026-12-14 付费墙改版 D4)

    /// 登录移出付费墙后的两处绑定入口文案(消费方 PaywallView)。
    /// 模块相关的标题与绑定理由在 `PaywallModule.unlockedTitle` / `bindingPitch`。
    enum PaywallUnlocked {
        /// 绑定完成后的确认行。zh: "已绑定，换手机登录同一账号即可找回"
        static let bound = String(localized: "paywall.unlocked.bound")

        /// 未绑定时的离开入口(不绑也能读)。zh: "先去读";en: "Start reading"
        static let readFirst = String(localized: "paywall.unlocked.readFirst")

        /// 绑定完成后的离开入口。zh: "去读";en: "Start reading"
        static let read = String(localized: "paywall.unlocked.read")

        /// 恢复购买没找到且未绑定账号:匿名购买换机 / 重装后只能靠账号取回。
        /// zh: "这台设备上没有找到购买。在别的设备用账号买过？登录同一账号即可取回"
        static let signInToRecover = String(localized: "paywall.restore.signInToRecover")
    }

    // MARK: - 付费墙个人化内容(TASK-35,付费墙改版 D1)

    /// 主线桥接与每章「据」行的文案(消费方 `PaywallPersonalLines`)。
    /// 「交付」行除壹 / 肆 的新句外沿用 `PaywallModule.chapterTeasers`。
    /// 格式串的 `%@` 一律是**已是用户语言**的内容(模块文本、BaziTerms / BaziTermNotes
    /// 的显示词、DayMasterRelationPhrase 的方向短语),这里不再做语言判断。
    enum PaywallPersonal {
        /// 桥接:M0 结论句。zh: "你的主线：%@";en: "Your through-line: %@"
        static let bridgeHeadline = String(localized: "paywall.personal.bridge.headline")

        /// 桥接小字。zh: "后面陆章都接着这条主线写";en: "The next six chapters build on it"
        static let bridgeNote = String(localized: "paywall.personal.bridge.note")

        /// 命盘事实:日主 · 旺衰 · 喜用(en 用 App 现有的「Favored」标签)。
        static let bridgeFacts = String(localized: "paywall.personal.bridge.facts")

        /// 命盘事实只写两段:从格(喜忌为空)写「日主 · 格局词」,不写「喜」;
        /// 喜用为空的其它情形写「日主 · 旺衰」。
        static let bridgeFactsTwoParts = String(localized: "paywall.personal.bridge.facts.twoParts")

        /// 壹 据:M1 天赋与防御各自第一项的名字。
        static let basisTalentDefense = String(localized: "paywall.personal.basis.talentDefense")

        /// 贰 据:M0 主导十神(「名字 · 短释」)。
        static let basisDominant = String(localized: "paywall.personal.basis.dominant")

        /// 叁 据:静态,M4 会先问的两件事。
        static let basisAskHealth = String(localized: "paywall.personal.basis.askHealth")

        /// 肆 据:静态,M5 会先问的两件事。
        static let basisAskWealth = String(localized: "paywall.personal.basis.askWealth")

        /// 伍 据:M0 核心循环的起止十神。
        static let basisCoreLoop = String(localized: "paywall.personal.basis.coreLoop")

        /// 壹 交付(新句)。zh: "同一套结构，用好和用坏的两种样子"
        static let deliveryHighLow = String(localized: "paywall.personal.delivery.highLow")

        /// 肆 交付(新句)。zh: "稳健 / 平衡 / 进取三套做法"
        static let deliveryWealth = String(localized: "paywall.personal.delivery.wealth")

        /// 合盘 壹 据:五行互补的结论值。
        static let compatBasisFiveElements = String(localized: "paywall.personal.compat.basis.fiveElements")

        /// 合盘 贰 据:日主关系方向短语。
        static let compatBasisRelation = String(localized: "paywall.personal.compat.basis.relation")

        /// 合盘 肆 据:快照里的三个年份(起止两年,%lld)。
        static let compatBasisYears = String(localized: "paywall.personal.compat.basis.years")
    }

    // MARK: - 付费墙时辰未知拦截态(S07,iOS 一期临时态)

    /// 付费墙/内容拦截态文案(docs/时辰未知设计决策.md D5/D6)。
    /// 水墨克制表达:一句话 + 入口,无红色警示;S10 起 CTA 接线补时辰 sheet,
    /// 静默态(「我确实不知道」)文案降中性(D7 第 4 条)。
    enum PaywallGate {
        /// 拦截态主句(付费墙 sheet,日柱确定的无时辰用户)。
        /// zh: "补充出生时刻后解锁";en: "Add your birth hour to unlock"
        static let title = String(localized: "paywall.hourUnknown.title")

        // (S07 一期临时一句话 reason 已由 D9 二期正式版 `paywallReason` 取代,key 删除)

        /// 日柱歧义整拦态主句(深度解析不进内容页)。
        /// zh: "缺出生时辰，暂时无法解读";en: "Your birth hour is needed before this chart can be read"
        static let dayAmbiguousTitle = String(localized: "paywall.hourUnknown.dayAmbiguous.title")

        /// 日柱歧义为什么一句:子夜前后无时辰定不了日柱。
        /// zh: "你的生日落在子夜前后，没有时辰无法确定日柱——日柱是所有解读的起点"
        /// en: "Born near midnight? Without the hour, the day pillar — the anchor of every reading — can't be settled"
        static let dayAmbiguousReason = String(localized: "paywall.hourUnknown.dayAmbiguous.reason")

        /// 合盘对级拦截态主句(任一方无时辰,整对拦)。
        /// zh: "缺出生时辰 · 此对暂不可合盘";en: "Missing birth hour · this pair can't be read yet"
        static let compatibilityTitle = String(localized: "paywall.hourUnknown.compatibility.title")

        /// 合盘为什么一句:需要双方时柱与喜忌。
        /// zh: "合盘需要双方的时柱与喜忌;补上时辰即可解锁"
        /// en: "Compatibility needs both hour pillars and favorable elements — add the missing hour to unlock"
        static let compatibilityReason = String(localized: "paywall.hourUnknown.compatibility.reason")

        /// CTA(S10 已接线:打开补时辰 sheet,D7 触点 3——转化最高位置)。
        /// zh: "补上出生时刻";en: "Add your birth hour"
        static let cta = String(localized: "paywall.hourUnknown.cta")

        /// D9 二期正式版为什么拦(付费墙拦截页):双重收费的人话版——拦的不只是
        /// 精度,更是「先买三柱盘、补时辰换新盘还要再买一次」的必然二次收费。
        /// zh: "深度解读以时柱与喜忌为根基。为避免你在信息不全时先付费、补上时辰后还要重新购买，先补时辰再解锁。"
        /// en: "Deep readings are rooted in the hour pillar and favorable elements. So you don't pay now and again after adding the hour, the hour comes first."
        static let paywallReason = String(localized: "paywall.hourUnknown.paywallReason")

        /// S10 静默态(「我确实不知道」开启)拦截页降中性:如实陈述、不催促
        /// (「我的」入口保留,想起时辰随时可补)。
        /// zh: "时辰未知 · 完整解读暂不可购";en: "Hour unknown · full readings aren't purchasable yet"
        static let silentTitle = String(localized: "paywall.hourUnknown.silentTitle")

        /// 静默态为什么一句(中性陈述,无引导语气)。
        /// zh: "这份命盘先按三柱解读;想起时辰时，随时可以在「我的」里补上。"
        /// en: "This chart is read with three pillars for now. If the hour comes back to you, add it anytime in Profile."
        static let silentReason = String(localized: "paywall.hourUnknown.silentReason")

        /// 静默态 CTA(入口保留、文案中性:不催「补上」,只说可以补)。
        /// zh: "补充出生时辰";en: "Add birth hour"
        static let silentCta = String(localized: "paywall.hourUnknown.silentCta")

        /// 日柱歧义整拦页的逃生口(回表单重填)。
        /// zh: "返回表单";en: "Back to form"
        static let backToForm = String(localized: "paywall.hourUnknown.backToForm")

        /// 每日运势日柱歧义整拦态主句(S09,D5 全拦:免费降级亦不成立)。
        /// zh: "缺出生时辰，暂时无法看每日运势";en: "Your birth hour is needed before daily fortune can be read"
        static let dailyFortuneTitle = String(localized: "paywall.hourUnknown.dailyFortune.title")

        /// 每日运势为什么一句:日柱定不了,运势的起点就没了。
        /// zh: "你的生日落在子夜前后，没有时辰无法确定日柱——每日运势以日柱为起点"
        /// en: "Born near midnight? Without the hour, the day pillar — the anchor of daily fortune — can't be settled"
        static let dailyFortuneReason = String(localized: "paywall.hourUnknown.dailyFortune.reason")
    }

    // MARK: - 合盘 roster 不可合盘标记(S11)

    /// 合盘配置态名单标记文案(docs/时辰未知-slices/S11)。
    /// 水墨克制表达:置灰/留白记号 + 一句解释,无红色警示,无重试按钮。
    enum CompatibilityRosterGate {
        /// roster 行 / 存档多选行的「不可合盘」短标(他人无时辰 → 该对不可用)。
        /// zh: "时辰未知 · 不可合盘";en: "Hour unknown · can't pair yet"
        static let mark = String(localized: "compatibility.roster.hourUnknown.mark")

        /// 点击被标记行 / 被拦勾选时的轻提示一句(比发起后报错更早一层 UX)。
        /// zh: "这位命盘缺出生时辰，补上后即可合盘";en: "This chart is missing its birth hour — add it to unlock pairing"
        static let hint = String(localized: "compatibility.roster.hourUnknown.hint")

        /// 自己无时辰:名单整体标记解释行(全部对不可用,表单/行置灰)。
        /// zh: "你的命盘缺出生时辰，所有对暂不可合盘;补上时刻即可恢复"
        /// en: "Your chart is missing its birth hour — all pairs are on hold until it's added"
        static let selfBanner = String(localized: "compatibility.roster.hourUnknown.selfBanner")
    }

    // MARK: - 合盘结果壳人物牌(P1-P3,2026-09-29 结果页主页化)

    /// 结果壳头部人物牌(PartnerHeader)+ 换人 sheet(PartnerPickerSheet)文案。
    /// (2026-10-07:左牌称呼「我/Me」退役——并入 Compatibility.selfReferenceYou
    /// 「你/You」,全文一种叫法;hepan.partner.selfLabel key 已删)
    enum CompatibilityPartner {
        /// 对方牌 a11y(点按语义 = 打开换人 sheet)。
        /// zh: "切换对方，当前 %@";en: "Switch partner, current %@"
        static func switchA11y(_ name: String) -> String {
            String(format: String(localized: "hepan.partner.switchA11y"), name)
        }

        /// 无对方占位(名单空):dashed 框文案。**纯文案不带符号**——两处调用点
        /// (PartnerPickerSheet 添加行 / PartnerHeader 占位)各自画加号,P2-1 修复
        /// 2026-09-30:值自带「＋」曾渲染出双加号,且 VoiceOver 会读出符号。
        /// zh: "添加对方";en: "Add partner"
        static let addPartner = String(localized: "hepan.partner.addPartner")

        /// 无对方占位(名单非空)/ 换人 sheet 标题。
        /// zh: "选择对方";en: "Choose a partner"
        static let choosePartner = String(localized: "hepan.partner.choosePartner")

        /// 兜底名(无称呼时的统一派生;R1 后跨启动也用它)。%@ = 出生日期
        /// yyyy-MM-dd(出生城市时区)或临时人出生钟面前缀。
        /// zh: "对方 · %@";en: "Partner · %@"
        static func fallbackName(_ date: String) -> String {
            String(format: String(localized: "hepan.partner.fallbackName"), date)
        }

        /// 换人 sheet 添加行副注(非满员时)。
        /// zh: "不建档案 · 填出生信息即可";en: "No profile needed · birth details are enough"
        static let addRowSubtitle = String(localized: "hepan.partner.addRowSubtitle")

        /// P6 有选中但无缓存:内容区说明行(R3 恢复未命中缓存,不自动发请求)。
        /// zh: "这一位还没有合盘结果";en: "No saved match for this partner yet"
        static let selectedNoCacheHint = String(localized: "hepan.partner.selectedNoCacheHint")

        /// P6 有选中但无缓存:「重新合盘」入口(用户显式发起)。
        /// zh: "重新合盘";en: "Re-run match"
        static let recomputeCta = String(localized: "hepan.partner.recomputeCta")

        /// 「我」牌右侧补时辰入口(命主无时辰,S07 语义)。
        /// zh: "补时辰";en: "Add hour"
        static let addSelfHour = String(localized: "hepan.partner.addSelfHour")

        /// 换人 sheet 右上「完成」(关闭入口)。
        /// zh: "完成";en: "Done"
        static let done = String(localized: "hepan.partner.done")

        /// 结果壳内联推演态竖排短语(复用三墨点 breathe 语言,单选无 i/N)。
        /// zh: "推演合盘";en: "Reading the match"
        static let castingTitle = String(localized: "hepan.partner.castingTitle")

        /// 换人 sheet 标题栏「管理」按钮(管理模式入口,ink 色文字按钮)。
        /// zh: "管理";en: "Manage"
        static let manage = String(localized: "hepan.partner.manage")

        /// 满员时添加行副注。%lld = rosterMax(8)。
        /// zh: "名单已满 %lld 人，先移出一位";en: "Roster is full (%lld people) — remove someone first"
        static func rosterFullHint(_ count: Int) -> String {
            String(format: String(localized: "hepan.partner.rosterFullHint"), count)
        }

        /// 管理模式行尾「修改」(仅临时人)。
        /// zh: "修改";en: "Edit"
        static let rowEdit = String(localized: "hepan.partner.rowEdit")

        /// 管理模式行尾「移出」。
        /// zh: "移出";en: "Remove"
        static let rowRemove = String(localized: "hepan.partner.rowRemove")

        /// 行 a11y hint(已勾选 = 当前对方)。
        /// zh: "当前对方";en: "Current partner"
        static let rowSelectedHint = String(localized: "hepan.partner.rowSelectedHint")

        /// 行 a11y hint(未勾选,点按切换为当前对方)。
        /// zh: "点按切换为当前对方";en: "Tap to make this your current partner"
        static let rowSwitchHint = String(localized: "hepan.partner.rowSwitchHint")

        /// 行 a11y hint(管理模式——行主体不可选,P1-2)。
        /// zh: "管理名单中，行内修改或移出";en: "Managing list — use edit or remove in the row"
        static let rowManageHint = String(localized: "hepan.partner.rowManageHint")

        /// 管理模式「修改」按钮 a11y。%@ = 对方称呼。
        /// zh: "修改「%@」";en: "Edit %@"
        static func rowEditA11y(_ name: String) -> String {
            String(format: String(localized: "hepan.partner.rowEditA11y"), name)
        }

        /// 管理模式「移出」按钮 a11y。%@ = 对方称呼。
        /// zh: "移出「%@」";en: "Remove %@"
        static func rowRemoveA11y(_ name: String) -> String {
            String(format: String(localized: "hepan.partner.rowRemoveA11y"), name)
        }

        /// 移出确认弹窗标题。
        /// zh: "移出名单?";en: "Remove from roster?"
        static let removeConfirmTitle = String(localized: "hepan.partner.removeConfirm.title")

        /// 移出确认弹窗主按钮。
        /// zh: "移出名单";en: "Remove"
        static let removeConfirmAction = String(localized: "hepan.partner.removeConfirm.action")

        /// 移出确认弹窗说明。%@ = 对方称呼。
        /// zh: "「%@」移出后，重新加入需再填一次出生信息。"
        /// en: "Once you remove %@, adding them back means re-entering their birth details."
        static func removeConfirmMessage(_ name: String) -> String {
            String(format: String(localized: "hepan.partner.removeConfirm.message"), name)
        }

        // -- 添加/修改表单(PartnerBirthForm;字段标签复用 L10n.BirthForm)--

        /// 表单「称呼」字段标签。
        /// zh: "称呼";en: "Name"
        static let formAliasLabel = String(localized: "hepan.partner.form.aliasLabel")

        /// 「称呼」占位(可选字段)。
        /// zh: "可选，如「相亲对象甲」";en: "Optional, e.g. \"Date A\""
        static let formAliasPlaceholder = String(localized: "hepan.partner.form.aliasPlaceholder")

        /// 表单页标题(添加模式)。
        /// zh: "添加对方";en: "Add partner"
        static let formTitleAdd = String(localized: "hepan.partner.form.titleAdd")

        /// 表单页标题(修改模式)。
        /// zh: "修改对方";en: "Edit partner"
        static let formTitleEdit = String(localized: "hepan.partner.form.titleEdit")

        /// 提交 CTA(添加)。
        /// zh: "加入名单";en: "Add to roster"
        static let formCtaAdd = String(localized: "hepan.partner.form.ctaAdd")

        /// 提交 CTA(修改)。
        /// zh: "保存修改";en: "Save changes"
        static let formCtaEdit = String(localized: "hepan.partner.form.ctaEdit")

        /// 表单脚注(添加;P4 加入即合盘语义)。
        /// zh: "提交即加入名单并开始合盘 · 返回不保存"
        /// en: "Submitting adds them and starts the match — going back discards"
        static let formFootnoteAdd = String(localized: "hepan.partner.form.footnoteAdd")

        /// 表单脚注(修改)。
        /// zh: "若为当前对方，保存后将自动重新合盘"
        /// en: "If they're your current partner, saving recalculates the match"
        static let formFootnoteEdit = String(localized: "hepan.partner.form.footnoteEdit")

        /// 添加失败兜底文案(意外错误,校验/重复错误走 UserFacingError 原文案)。
        /// zh: "添加失败，请重试";en: "Couldn't add — please retry"
        static let formErrorAdd = String(localized: "hepan.partner.form.errorAdd")

        /// 保存失败兜底文案。
        /// zh: "保存失败，请重试";en: "Couldn't save — please retry"
        static let formErrorEdit = String(localized: "hepan.partner.form.errorEdit")

        // -- 首次进入 / 无已选态(P5/P6,S3)--

        /// P5 名单空时的留白说明(内联表单上方)。
        /// zh: "不建档案，填出生信息即可。填完即看合盘，以后点右上人物牌换人。"
        /// en: "No profile needed — just birth details. The reading starts right after; tap the card above to switch partners later."
        static let p5Intro = String(localized: "hepan.partner.p5.intro")

        /// P6 名单非空但无已选的一行说明。
        /// zh: "点右上「选择对方」，挑一位开始合盘"
        /// en: "Tap \"Choose a partner\" at the top right to pick someone"
        static let p6Hint = String(localized: "hepan.partner.p6.hint")
    }

    // MARK: - 合盘分享卡(TASK-36.1,2026-12-14 情人节 D4)

    /// 合盘分享卡文案(入口 chip / 预览 sheet / 卡面)。卡面文字全部经
    /// `PairShareCardContent` 产出,这里只放词条常量。
    /// 文案红线见 `docs/情人节合盘-plan.md` §5:不打分、不预设关系与性别(用 TA)、不造紧迫感。
    enum PairCard {
        /// TASK-36.2「发消息问 TA」:要发出的消息(不带链接——收消息的人不需要装 App,
        /// 上架前也没有 App Store 链接)。
        /// zh: "我在用观命看我们俩的合盘，还差你的出生时辰。你知道自己几点出生吗？不确定可以问问家里人。"
        static let askMessage = String(localized: "hepan.paircard.askMessage")

        /// 「发消息问 TA」按钮文字(zh-Hant 用台湾用语「發訊息」)。
        /// zh: "发消息问 TA";en: "Ask them"
        static let askCta = String(localized: "hepan.paircard.askCta")

        /// 补时辰 sheet 里那一行(按钮左侧的说明)。
        /// zh: "不知道 TA 的时辰？发消息问 TA";en: "Don't know their birth time? Ask them"
        static let askPrompt = String(localized: "hepan.paircard.askPrompt")

        /// 结果页底部入口 chip。
        /// zh: "分享合盘卡";en: "Share pair card"
        static let cta = String(localized: "hepan.paircard.cta")

        /// 预览 sheet 标题。zh: "合盘卡";en: "Pair card"
        static let title = String(localized: "hepan.paircard.title")

        /// 「卡上显示称呼」开关(每次打开默认关,D5)。
        /// zh: "卡上显示称呼";en: "Show names on the card"
        static let showNames = String(localized: "hepan.paircard.showNames")

        /// 分享按钮。zh: "分享";en: "Share"
        static let share = String(localized: "hepan.paircard.share")

        /// 卡面称呼行里发卡人一侧(卡是用户发出去的,收卡人读到的「我」就是发卡人;
        /// 不用结果页的 selfDisplay「你」)。
        /// zh: "我";en: "Me"
        static let selfLabel = String(localized: "hepan.paircard.self")

        /// 卡面页脚(与 knowfate.app 同行)。
        /// zh: "不打分 · 只讲清楚";en: "No scores — just clarity"
        static let tagline = String(localized: "hepan.paircard.tagline")

        /// 渲染失败(ImageRenderer 返回 nil)时 sheet 里的一行,不静默。
        /// zh: "合盘卡生成失败，请重试";en: "Couldn't make the card. Please try again."
        static let renderFailed = String(localized: "hepan.paircard.renderFailed")
    }

    // MARK: - 补时辰 sheet(S10,D7 补时辰升级闭环)

    /// 补时辰单一入口组件文案(AddHourSheet;四触点共用,编辑场景隔离只补时辰)。
    /// 静默是尊重不是惩罚:文案中性,无红色警示,不催促。
    enum AddHour {
        /// 章头标题(无别名时;老盘有 link 用 `forAlias` 带名字)。
        /// zh: "补充出生时辰";en: "Add your birth hour"
        static let title = String(localized: "addhour.sheet.title")

        /// 副题(编辑场景隔离的界面表达:只补时辰,其余不动,重算换新盘)。
        /// zh: "只补时辰这一个字段。出生日期、性别与出生地保持不变，命盘按新时辰重算，原盘归档保留。"
        /// en: "Only the hour changes. Birth date, gender and birthplace stay as they are — the chart recalculates with the new hour, and the old one is kept."
        static let subtitle = String(localized: "addhour.sheet.subtitle")

        /// 提交 CTA(重算)。
        /// zh: "保存并重算";en: "Save & recalculate"
        static let cta = String(localized: "addhour.sheet.cta")

        /// 提交 CTA loading。
        /// zh: "重算中…";en: "Recalculating…"
        static let ctaLoading = String(localized: "addhour.sheet.ctaLoading")

        /// 静默态开启后的 CTA(无重算可做,仅关闭 sheet)。
        /// zh: "完成";en: "Done"
        static let doneCta = String(localized: "addhour.sheet.doneCta")

        /// 「我确实不知道」静默态确认(D7 永久无时辰用户;直说不弱智化)。
        /// zh: "我确实不知道出生时辰";en: "I truly don't know my birth hour"
        static let giveUpToggle = String(localized: "addhour.sheet.giveUp.toggle")

        /// 静默态用途微注(可逆,不是一锤子买卖)。
        /// zh: "开启后不再提示补时辰;想补时随时可以再打开。"
        /// en: "We'll stop asking. You can always come back and add it."
        static let giveUpHint = String(localized: "addhour.sheet.giveUp.hint")

        /// 章头标题(带老盘别名;他人盘「为「妈妈」补充出生时辰」)。
        /// zh: "为「%@」补充出生时辰";en: "Add the birth hour for %@"
        static func forAlias(_ alias: String) -> String {
            String(format: String(localized: "addhour.sheet.forAlias"), alias)
        }

        /// 目标命盘读取失败(存档缺失 / 时区损坏;人话文案,技术细节记日志)。
        /// zh: "出生信息读取失败，暂时无法补时辰"
        /// en: "Couldn't read the birth record — can't add the hour right now"
        static let errorRebuild = String(localized: "addhour.error.rebuild")

        /// 重算失败(网络 / hash 未变守卫)。
        /// zh: "重算未完成，请重试";en: "Recalculation didn't finish — please retry"
        static let errorSubmit = String(localized: "addhour.error.submit")

        /// 静默态写档失败。
        /// zh: "设置未保存，请重试";en: "Couldn't save the setting — please retry"
        static let errorSilenceSave = String(localized: "addhour.error.silenceSave")

        /// 补时辰装配失败 alert 标题(五屏同款;2026-09-24 二段收编)。
        /// zh: "暂时无法补时辰";en: "Can't add birth hour right now"
        static let errorAlertTitle = String(localized: "addhour.error.alertTitle")
    }

    // MARK: - 章末反馈控件(2026-11-15 拍板:B6 极简 × B9 三拍退场)

    /// 章末「准 / 不准」三拍反馈词条。刻意不带问句(拍板 B6:刚读完一章
    /// 的人不需要被问);「收到」是瞬时回执,约一秒后随整组退场,不留常驻。
    enum ChapterFeedback {
        static let accurate = String(localized: "deepanalysis.feedback.accurate")
        static let inaccurate = String(localized: "deepanalysis.feedback.inaccurate")
        static let received = String(localized: "deepanalysis.feedback.received")
    }

    // MARK: - 深度解析命书链(2026-09-08 自动起链 + 断点续跑)

    /// 深度解析 v1 链进度文案(主页 chainBanner / 阅读页布算中消费)。
    /// 文风对齐「布算中」的克制命理语感;en 用 "min" 规避复数形态(仓库无 stringsdict)。
    enum DeepChain {
        /// 横幅主行:进度 + 预计耗时(S4:未购标「免费 i/N 章」说清分母只含
        /// 可跑章——付费章未购不生成,写 0/6 是虚报;已购去掉「免费」)。
        /// zh: "命书生成中 · 免费 %lld/%lld 章 · 约需 %lld 分钟"
        /// en: "Building your reading · %1$lld/%2$lld free chapters · about %3$lld min"
        static func bannerProgress(done: Int, total: Int, minutes: Int, isOwned: Bool) -> String {
            String(
                format: String(localized: isOwned ? "deepchain.banner.progressOwned" : "deepchain.banner.progress"),
                done, total, minutes
            )
        }

        /// 横幅副行:可离开提示。
        /// zh: "可先离开，章成自动点亮";en: "Feel free to leave — chapters light up as they finish"
        static let bannerLeaveHint = String(localized: "deepchain.banner.leaveHint")

        /// 阅读页布算中主提示(2026-09-08 从硬编码迁入:耗时口径 10-20 秒 → 约半分钟)。
        /// zh: "正在生成本章 · 约半分钟 · 失败不消耗次数"
        /// en: "Weaving this chapter · about half a minute · failures cost nothing"
        static let readingGenerating = String(localized: "deepchain.reading.generating")

        /// 阅读页章首「第几章,共几章」(2026-12-25)。中文用小写汉字数字(右侧已有
        /// 大写「贰」作章号,不重复),英文用阿拉伯数字。
        /// zh: "第二章 · 共八章";en: "Chapter 2 of 8"
        static func chapterPosition(_ index: Int, of total: Int) -> String {
            String(
                format: String(localized: "deepchain.reading.position"),
                chapterNumber(index), chapterNumber(total)
            )
        }

        private static func chapterNumber(_ n: Int) -> String {
            let table = ["零", "一", "二", "三", "四", "五", "六", "七", "八", "九", "十"]
            guard AppLanguage.current.isChinese, table.indices.contains(n) else { return String(n) }
            return table[n]
        }

        // MARK: 等待卡 + 完成通知(方案一/二/四,2026-10-11)

        /// 阅读页布算中大字(从硬编码 "布算中" 迁入,EN 此前无译文)。
        /// zh: "布算中";en: "Weaving"
        static let readingTitle = String(localized: "deepchain.reading.title")

        /// 等待卡全本进度行(链在跑时显示;单章重试不显示——其余章不在生成,
        /// 报全本 ETA 是虚诺)。
        /// zh: "全本已成 %lld/%lld 章 · 约需 %lld 分钟"
        /// en: "%lld/%lld chapters done · about %lld min left"
        static func waitChainStatus(done: Int, total: Int, minutes: Int) -> String {
            String(
                format: String(localized: "deepchain.wait.chainStatus"),
                done, total, minutes
            )
        }

        // -- 断链残留引导态(B1,2026-11-06)--

        /// 引导态状态说明(pending + 链停:本章未生成且无人会来生成)。
        /// zh: "本章尚未生成。命书生成中断过，点下方继续，从本章接着写。"
        /// en: "This chapter hasn't been written yet. Generation was interrupted — continue below to pick up where it left off."
        static let stalledPendingNote = String(localized: "deepchain.stalled.note")

        /// 引导态「继续生成」CTA。
        /// zh: "继续生成";en: "Continue writing"
        static let stalledPendingResume = String(localized: "deepchain.stalled.resume")

        /// 引导态 CTA 进行中标题。
        /// zh: "生成中…";en: "Writing…"
        static let stalledPendingResuming = String(localized: "deepchain.stalled.resuming")

        /// 等待卡可离开说明(点「先去逛逛」前的承诺)。
        /// zh: "生成在后台继续，可先去浏览其他章节"
        /// en: "Generation continues in the background — feel free to look around"
        static let waitLeaveHint = String(localized: "deepchain.wait.leaveHint")

        /// 等待卡通知承诺行(仅已授权时显示;未授权不虚诺)。
        /// zh: "成书后将通知你";en: "We'll notify you when it's ready"
        static let waitNotifyOn = String(localized: "deepchain.wait.notifyOn")

        /// T19(2026-11-23):未决定态的「成书时通知我」按钮(用户点了才弹
        /// 系统权限框;先解释再申请)。zh: "成书时通知我"
        static let waitNotifyAsk = String(localized: "deepchain.wait.notifyAsk")

        /// 等待卡「先去逛逛」CTA(回目录,横幅继续报进度)。
        /// zh: "先去逛逛";en: "Keep browsing"
        static let waitBrowse = String(localized: "deepchain.wait.browse")

        /// 目录行生成中小字(从硬编码 "生成中…" 迁入;行内另有呼吸墨点)。
        /// zh: "生成中";en: "Weaving"
        static let tocGenerating = String(localized: "deepchain.toc.generating")

        /// 目录行排队中小字(2026-10-15,静态无动画——呼吸墨点专属链头)。
        /// zh: "排队中";en: "Queued"
        static let tocQueued = String(localized: "deepchain.toc.queued")

        /// 排队章点击轻提示(页内底部小卡 ~2.2s 自收)。
        /// zh: "此章排队中 · 前面的章节完成后会自动生成"
        /// en: "Queued — it starts once earlier chapters finish"(短句:toast 单行
        /// lineLimit(1),长句在 375pt 机型截断)
        static let tocQueuedHint = String(localized: "deepchain.toc.queuedHint")

        /// 横幅副行·已授权通知变体(方案四:告知完成会通知)。
        /// zh: "可先离开 · 章成自动点亮 · 成书时通知你"
        /// en: "Feel free to leave — we'll notify you when it's done"
        static let bannerLeaveHintNotified = String(localized: "deepchain.banner.leaveHintNotified")

        /// 完成通知标题(toast 与系统通知共用;未购两章与已购全本分档,
        /// 「命书已成」只许已购全本用)。
        /// zh owned: "命书已成" / free: "免费章节已成"
        /// en owned: "Your reading is ready" / free: "Free chapters ready"
        static func notifyTitle(isOwned: Bool) -> String {
            String(localized: isOwned ? "deepchain.notify.titleOwned" : "deepchain.notify.titleFree")
        }

        /// 完成通知正文(章数为当下已成章数,随可跑口径浮动:未购 2;
        /// 已购且 M4/M5 输入已填 8;已购但 M4/M5 待输入时=6,如实报数不虚诺)。
        /// zh owned: "%lld 章俱备 · 回来续读" / free: "免费 %lld 章已成 · 回来开启"
        /// en owned: "%lld chapters woven — come back and read" / free: "%lld free chapters ready — come explore"
        static func notifyBody(chapterCount: Int, isOwned: Bool) -> String {
            String(
                format: String(localized: isOwned ? "deepchain.notify.bodyOwned" : "deepchain.notify.bodyFree"),
                chapterCount
            )
        }
    }

    // MARK: - 排盘等待页可收起(2026-09-08)

    /// 排盘中收起态横幅 + 收起/取消入口(Onboarding 表单页与深度 Tab 表单共用)。
    enum ChartCalc {
        /// 横幅主行:排盘中。
        /// zh: "排盘中";en: "Charting"
        static let bannerTitle = String(localized: "chartcalc.banner.title")

        /// 横幅副行:点横幅回全屏等待页。
        /// zh: "点击返回等待页";en: "Tap to return to the waiting view"
        static let bannerExpandHint = String(localized: "chartcalc.banner.expandHint")

        /// 全屏等待页「收起」入口(收起 = 回表单,排盘后台继续)。
        /// zh: "收起";en: "Hide"
        static let collapse = String(localized: "chartcalc.collapse")

        /// 横幅「×」取消按钮 VoiceOver 标签。
        /// zh: "取消排盘";en: "Cancel charting"
        static let cancel = String(localized: "chartcalc.cancel")

        /// 全屏等待页阶段文案(LoadingStage.text 事实源;banner 与全屏两处
        /// 展示同一状态,统一走本组 key 防双源漂移)。
        /// zh: "排盘中…";en: "Charting…"
        static let stageChart = String(localized: "chartcalc.stage.chart")

        /// T16(2026-11-23,P2):已知时辰的排盘等待文案——说真太阳时换算
        /// (与 T4 确认页预告、T3 说明页同一叙事线)。zh: "按出生地换算真太阳时,
        /// 排定四柱…";en: "Converting to true solar time and setting your four pillars…"
        static let stageChartSolar = String(localized: "chartcalc.stage.chartSolar")

        /// zh: "存档中…";en: "Archiving…"
        static let stageArchiving = String(localized: "chartcalc.stage.archiving")

        /// zh: "生成命书中…";en: "Building your reading…"(S4 2026-09-30 弃 book 比喻)
        static let stageGenerating = String(localized: "chartcalc.stage.generating")
    }

    // MARK: - 共享组件

    /// 共享文案(跨模块复用:CountdownResetLabel / DailyLimitReachedView / M4-M5 章头取消)。
    enum Common {
        /// 取消按钮(M4/M5 输入 sheet 章头等)。
        /// zh: "取消";en: "Cancel"
        static let cancel = String(localized: "common.cancel")

        /// 达上限提示(zh="今日机缘已尽，明日再来")
        static let limitReached = String(localized: "common.limitReached")

        /// 服务端池达限且未登录时的引导行(2026-10-08 拍板,CGNAT 共享出口
        /// 匿名撞限的出口指引;本地池与登录无关不显示)。
        /// zh: "登录后可获得独立额度";zh-Hant: "登錄後可獲得獨立額度";
        /// en: "Sign in for your own daily quota"
        static let loginQuotaHint = String(localized: "common.loginQuotaHint")

        /// 通用确认按钮(zh="好的";en="OK")。2026-09-24 二段:全仓 alert 收编。
        static let ok = String(localized: "common.ok")

        /// 通用未知错误兜底(zh="未知错误";en="Something went wrong")。
        /// 2026-09-24 二段:全仓 `?? "未知错误"` 兜底收编。
        static let unknownError = String(localized: "common.unknownError")

        /// 倒计时完整标签(zh="距重置:3 时 15 分", en="Resets in 3h 15m")
        static func countdownLabel(hours: Int, minutes: Int) -> String {
            let timeStr = String(
                format: String(localized: "common.countdown.timeFormat"), hours, minutes
            )
            return String(format: String(localized: "common.countdown"), timeStr)
        }

        /// 时辰未知(S05 时辰未知系列:柱留空 VoiceOver 标签 / 真太阳时行)。
        /// 中性陈述不是错误提示(无红字无感叹号,留白是水墨表达)。
        /// zh: "时辰未知";en: "Birth hour unknown"
        static let hourUnknown = String(localized: "common.hourUnknown")

        /// 章号圆徽朗读。zh: "第 3 章" / "第 3 章，未解锁";en: "Chapter 3" / "Chapter 3, locked"
        static func chapterNumber(_ number: Int, locked: Bool) -> String {
            String(format: locked
                ? String(localized: "common.chapterNumberLocked")
                : String(localized: "common.chapterNumber"), number)
        }
    }

    // MARK: - Tab 标签(2026-09-24 i18n 硬编码收编:原 RootTabView 字面量)

    /// 根 Tab 四枚短标签。EN 取短平行词(Today/Chart/Match/Me),
    /// 与 zh 两字标签同格。
    enum Tab {
        /// zh: "今日";en: "Today"
        static let today = String(localized: "tab.today")

        /// zh: "深度";en: "Chart"(深度解析,盘面+命书)
        static let deep = String(localized: "tab.deep")

        /// zh: "合盘";en: "Match"(两人磁场合拍)
        static let hepan = String(localized: "tab.hepan")

        /// zh: "我的";en: "Me"
        static let mine = String(localized: "tab.mine")
    }

    // MARK: - 用户可见错误(2026-09-24 i18n 硬编码收编:原 UserFacingError 字面量)

    /// `UserFacingError` 的标题/二级文案(三模块共享,错误显式传播约束:
    /// 用户文案走此表,技术细节归日志)。
    enum Errors {
        /// 网络不可用标题。zh: "天意未明";en: "No connection"
        static let networkTitle = String(localized: "error.userFacing.network.title")
        /// 网络不可用副标。zh: "网络不通或服务遥远，请稍后重试";en: "The network is down or the server is far away — try again in a moment"
        static let networkSubtitle = String(localized: "error.userFacing.network.subtitle")

        /// 排盘失败标题。zh: "排盘异常";en: "Chart calculation failed"
        static let chartTitle = String(localized: "error.userFacing.chart.title")
        /// 排盘失败副标。zh: "排盘引擎暂不可用，请稍后重试";en: "The calculation engine is unavailable — please try again shortly"
        static let chartSubtitle = String(localized: "error.userFacing.chart.subtitle")

        /// AI 解读失败标题。zh: "命书生成失败";en: "Reading failed"
        static let interpretTitle = String(localized: "error.userFacing.interpret.title")
        /// AI 解读失败副标。zh: "命书暂未能成形，可单独重试(命盘已就绪)";en: "Your reading didn't come through — you can retry it alone (your chart is ready)"
        static let interpretSubtitle = String(localized: "error.userFacing.interpret.subtitle")

        /// 达限标题。zh: "今日机缘已尽，明日再来";en: "Today's allotment is used up — come back tomorrow"
        static let limitTitle = String(localized: "error.userFacing.limit.title")
        /// 达限副标。zh: "今日免费解读次数已用完，重置后自动恢复";en: "Today's free
        /// readings are used up — they reset automatically"
        /// 2026-10-08 改写:达限有两个来源——本地 10 次/日池(午夜重置)与服务端
        /// 共享池 429(登录 user_id/匿名 IP,UTC 零点重置),文案不再钉死具体
        /// 次数与时刻,对两池都成立;倒计时各自按真实重置时刻显示。
        static let limitSubtitle = String(localized: "error.userFacing.limit.subtitle")

        /// 存档快照缺出生信息标题。zh: "命盘信息不完整";en: "Chart information incomplete"
        static let birthInfoTitle = String(localized: "error.userFacing.birthInfo.title")
        /// 存档快照缺出生信息副标。zh: "请重新排盘后继续";en: "Recalculate your chart to continue"
        static let birthInfoSubtitle = String(localized: "error.userFacing.birthInfo.subtitle")
        /// 「重新排盘」按钮(birthInfoUnavailable 态恢复出口,2026-10-08)。
        /// zh: "重新排盘";zh-Hant: "重新排盤";en: "Recalculate Chart"
        static let birthInfoRecalculate = String(localized: "error.userFacing.birthInfo.recalculate")
        /// 请求被拒绝标题。zh: "请求未被接受";zh-Hant: "請求未被接受";en: "Request not accepted"
        static let rejectedTitle = String(localized: "error.userFacing.rejected.title")
        /// 请求被拒绝副标。zh: "请检查填写的内容是否合乎要求";zh-Hant: "請檢查填寫的內容是否合乎要求";
        /// en: "Please review what you entered"
        static let rejectedSubtitle = String(localized: "error.userFacing.rejected.subtitle")
        /// 请求太频繁标题(TASK-32.7 限流)。zh: "请求太频繁，请稍后再试";
        /// zh-Hant: "請求太頻繁，請稍後再試";en: "Too many requests — try again shortly"
        static let rateLimitedTitle = String(localized: "error.userFacing.rateLimited.title")
        /// 请求太频繁副标。zh: "短时间内请求较多，等几秒再试即可";
        /// zh-Hant: "短時間內請求較多，等幾秒再試即可";
        /// en: "Several requests in quick succession — wait a few seconds and try again"
        static let rateLimitedSubtitle = String(localized: "error.userFacing.rateLimited.subtitle")
    }

    // MARK: - 盘面术语行脚手架(2026-09-27 展示层语言 U3)

    /// 深度解析盘面(hero / 四柱表 / 喜忌 / 当前柱 / 辅柱)的 L1 标签与格式串;
    /// 行内的术语值(十神/五行/纳音/长生/旺衰/算法标注)走 `BaziTerms`(L3),
    /// 此处只管标签与拼装格式。干支值(甲子/戌亥)按 §3 矩阵三语保持汉字,
    /// 不走 xcstrings。
    enum DeepChart {
        // -- 柱标(hero 行首 + 四柱表列头共用)--

        /// zh: "年";en: "Year"
        static let pillarYear = String(localized: "deepanalysis.pillar.year")

        /// zh: "月";en: "Month"
        static let pillarMonth = String(localized: "deepanalysis.pillar.month")

        /// zh: "日";en: "Day"
        static let pillarDay = String(localized: "deepanalysis.pillar.day")

        /// zh: "时";en: "Hour"
        static let pillarHour = String(localized: "deepanalysis.pillar.hour")

        /// 柱位空缺 VoiceOver 标签(hero 空位;%@ = 柱标显示值)。
        /// zh: "%@柱未定，点击补时辰";en: "%@ pillar unsettled — tap to add your birth hour"
        static func pillarUndetermined(_ label: String) -> String {
            String(format: String(localized: "deepanalysis.hero.pillarUndetermined"), label)
        }

        /// 四柱下的真太阳时一行。`solarDayOffset`:换算后落在前一天 -1 / 同一天 0 / 后一天 1。
        /// zh: "纽约 14:30，真太阳时是 13:47" / "波士顿 00:20，真太阳时是前一天 23:38"
        /// en: "2:30 PM in New York is 1:47 PM by the sun"
        static func sunTime(place: String, clock: String, solar: String, solarDayOffset: Int) -> String {
            let format: String
            switch solarDayOffset {
            case ..<0: format = String(localized: "deepanalysis.sunTime.dayBefore")
            case 0:    format = String(localized: "deepanalysis.sunTime.sameDay")
            default:   format = String(localized: "deepanalysis.sunTime.dayAfter")
            }
            return String(format: format, place, clock, solar)
        }

        // 日主那句话的模板在 `DayMasterVerdict.Template`(键 deepanalysis.verdict.*)。

        // -- 命书目录头 --

        /// 目录大标题。zh: "命书";en: "Your reading"(S4 已拍板 EN 弃 book 比喻)
        static let tocTitle = String(localized: "deepanalysis.toc.title")

        /// 已读进度条 VoiceOver 标签。zh: "已读进度";en: "Reading progress"
        static let readProgressA11y = String(localized: "deepanalysis.toc.progressA11y")

        /// 八章读完后的按钮(%@ = 首章名)。zh: "重读 · 壹 %@";en: "Read again · %@"
        static func reread(_ chapterName: String) -> String {
            String(format: String(localized: "deepanalysis.home.reread"), chapterName)
        }

        /// 盘面细目入口。zh: "盘面细目：辅柱、五行、神煞、大运全表"
        /// en: "Full chart: pillars, elements, omens, luck cycles"
        static let fullChart = String(localized: "deepanalysis.home.fullChart")

        // -- 四柱表(2026-10-14 表格重构:左侧行标签列承载语义,格内只放裸值不带前缀) --

        /// 表头柱名(%@ = 年/月/日/时)。zh: "%@柱";zh-Hant: "%@柱";en: "%@"
        static func pillarTitle(_ label: String) -> String {
            String(format: String(localized: "deepanalysis.chart.pillarTitleFormat"), label)
        }

        /// 行标签:主星(天干十神)。zh: "主星";en: "Star"
        static let rowStar = String(localized: "deepanalysis.pillars.row.star")

        /// 行标签:天干。zh: "天干";en: "Stem"
        static let rowStem = String(localized: "deepanalysis.pillars.row.stem")

        /// 行标签:地支。zh: "地支";en: "Branch"
        static let rowBranch = String(localized: "deepanalysis.pillars.row.branch")

        /// 行标签:藏干。zh: "藏干";en: "Hidden"
        static let rowHidden = String(localized: "deepanalysis.pillars.row.hidden")

        /// 行标签:纳音。zh: "纳音";zh-Hant: "納音";en: "Nayin"
        static let rowNayin = String(localized: "deepanalysis.pillars.row.nayin")

        /// 行标签:星运(十二长生)。zh: "星运";zh-Hant: "星運";en: "Stage"
        static let rowStage = String(localized: "deepanalysis.pillars.row.stage")

        /// 行标签:空亡(旬空)。zh: "空亡";en: "Void"
        static let rowVoid = String(localized: "deepanalysis.pillars.row.void")

        /// 四柱表脚注。zh: "星运以日主论长生;空亡按各柱所在旬。"
        /// en: "Stages follow the day master; void follows each pillar's ten-day cycle."
        static let pillarsCaption = String(localized: "deepanalysis.pillars.caption")

        /// 四柱节 trailing 日主注(%@ = 日干+五行显示串,如 辛金)。zh: "日主 %@";en: "Day master %@"
        static func dayMaster(_ display: String) -> String {
            String(format: String(localized: "deepanalysis.chart.dayMasterFormat"), display)
        }

        /// 五行分布节 trailing(%ld = 已知八字字数,时辰未知盘=6)。zh: "八字共 %ld 字";en: "%ld characters"
        static func elementTotal(_ count: Int) -> String {
            String(format: String(localized: "deepanalysis.chart.elementTotalFormat"), count)
        }

        /// 五行分布脚注。zh: "按天干地支本气计。";en: "Counted by stems and branches (main qi)."
        static let elementCaption = String(localized: "deepanalysis.chart.elementCaption")

        /// 五行为 0 的「缺」徽章。zh: "缺";zh-Hant: "缺";en: "Lacking"
        static let lackLabel = String(localized: "deepanalysis.chart.lackLabel")

        /// 页头生肖 chip(%@ = 生肖显示名,如 鸡/Rooster)。zh: "属%@";zh-Hant: "屬%@";en: "Year of the %@"
        static func zodiacTag(_ display: String) -> String {
            String(format: String(localized: "deepanalysis.chart.zodiacFormat"), display)
        }

        // -- 喜忌卡 --

        /// 喜用行标签。zh: "喜用";en: "Favored"
        static let xijiFavorable = String(localized: "deepanalysis.xiji.favorable")

        /// 忌神行标签。zh: "忌神";en: "Less supportive"
        static let xijiUnfavorable = String(localized: "deepanalysis.xiji.unfavorable")

        /// 喜忌常驻释义(去绝对化:喜忌是五行对命局平衡的方向,不是生活禁忌)。
        /// zh: "喜忌指五行对命局平衡的助益方向，不是生活禁忌(不涉及颜色、方位、职业的取舍)。"
        /// en: "Favored and less supportive describe how each element balances this chart — not things to avoid in daily life."
        static let xijiDisclaimer = String(localized: "deepanalysis.xiji.disclaimer")

        /// 喜用 accessibility 前缀。zh: "喜用";en: "Favored"
        static let xijiFavorableA11y = String(localized: "deepanalysis.xiji.favorableA11y")

        /// 忌神 accessibility 前缀。zh: "忌神";en: "Less supportive"
        static let xijiUnfavorableA11y = String(localized: "deepanalysis.xiji.unfavorableA11y")

        /// 算法标注行(%@ = xijiMethod 术语显示值)。
        /// zh: "算法:%@";en: "Method: %@"
        static func xijiMethod(_ method: String) -> String {
            String(format: String(localized: "deepanalysis.xiji.methodFormat"), method)
        }

        /// 从格特征行(%@ = 专旺/从格 术语显示值)。zh: "特征:%@";en: "Pattern: %@"
        static func patternHint(_ hint: String) -> String {
            String(format: String(localized: "deepanalysis.xiji.patternFormat"), hint)
        }

        /// 调候触发标记(XijiCard 正文)。zh: "◎ 调候用神已触发";en: "◎ Seasonal adjustment applied"
        static let tiaoshouAppliedBody = String(localized: "deepanalysis.xiji.tiaoshouBody")

        /// 调候触发标记(喜忌节 trailing 小注)。zh: "◎ 调候已触发";en: "◎ Seasonal adjustment on"
        static let tiaoshouAppliedTrailing = String(localized: "deepanalysis.xiji.tiaoshouTrailing")

        // -- 盘面细目图头小注 --

        /// 真太阳时(%@ = 已格式化时间串)。zh: "真太阳时 %@";en: "True solar time %@"
        static func trueSolarTime(_ formatted: String) -> String {
            String(format: String(localized: "deepanalysis.chart.trueSolarFormat"), formatted)
        }

        /// 真太阳时偏差(%@ = 正负号,%.0f = 分钟;T3 2026-11-22 改错:偏移相对
        /// 出生地时区中央经线算,不是北京时间——「较北京时间」对美国出生用户是
        /// 错误描述;小数点对用户无信息量,改整数)。
        /// zh: "较钟表时间 %@%.0f 分";zh-Hant: "較鐘錶時間 %1$@%2$.0f 分";
        /// en: "%@%.0f min vs. clock time"
        static func solarOffset(sign: String, minutes: Double) -> String {
            String(format: String(localized: "deepanalysis.chart.solarOffsetFormat"), sign, minutes)
        }

        // -- T2 真太阳时对照说明(2026-11-21 竞品差评对照;K1/K2 + K3a/b/c)--

        /// K1 钟表时间 vs 真太阳时逐柱差异(%1$@ = 柱名,%2$@ = 钟表柱,%3$@ = 本盘柱;
        /// %1$@ 在句尾复用,positional 格式)。en 柱名由调用方 lowercased()。
        static func solarNotePillarDiff(_ pillar: String, clock: String, actual: String) -> String {
            String(format: String(localized: "chart.solarNote.pillarDiff"), pillar, clock, actual)
        }

        /// K2 日主差异句(%1$@ = 本盘日主,%2$@ = 钟表口径日主)。
        static func solarNoteDayMasterDiff(_ actual: String, clock: String) -> String {
            String(format: String(localized: "chart.solarNote.dayMasterDiff"), actual, clock)
        }

        /// K3a 夏令时回拨(时间重复出现)。zh: "这个时间在当年出现过两次…"
        static let dstAmbiguousNote = String(localized: "chart.dst.ambiguous")

        /// K3b 夏令时跳段(时间不存在)。
        static let dstNonexistentNote = String(localized: "chart.dst.nonexistent")

        /// K3c 出生时间接近夏令时切换点。
        static let dstTransitionNote = String(localized: "chart.dst.transition")

        // -- 当前柱 --

        /// zh: "大运";en: "Luck cycle"
        static let currentLuck = String(localized: "deepanalysis.current.luck")

        /// zh: "流年";en: "Year"
        static let currentYear = String(localized: "deepanalysis.current.year")

        /// zh: "流日";en: "Day"
        static let currentDay = String(localized: "deepanalysis.current.day")

        /// zh: "流时";en: "Hour"
        static let currentHour = String(localized: "deepanalysis.current.hour")

        /// 未排占位(nil 值显式呈现,不静默)。zh: "未排";en: "Not charted"
        static let notCharted = String(localized: "deepanalysis.current.notCharted")

        // -- 辅柱 --

        /// zh: "命宫";en: "Life Palace"
        static let auxMingGong = String(localized: "deepanalysis.aux.mingGong")

        /// zh: "身宫";en: "Body Palace"
        static let auxShenGong = String(localized: "deepanalysis.aux.shenGong")

        /// zh: "胎元";en: "Conception Pillar"
        static let auxTaiYuan = String(localized: "deepanalysis.aux.taiYuan")
    }

    // MARK: - 账号删除(2026-11-24,Apple 5.1.1(v);ProfileView 设置区行)

    enum AccountDelete {
        /// 行标签。zh: "删除账号"
        static let row = String(localized: "account.delete.row")

        /// 确认标题。zh: "永久删除账号?"
        static let confirmTitle = String(localized: "account.delete.confirmTitle")

        /// 确认正文(外评 3.4 条件 3:明示本机保留 + 指引重置命盘;含 3.1 的
        /// 「已购章节与问事余额无法恢复」明示——Apple 允许删号丢内容,须说清)。
        static let confirmBody = String(localized: "account.delete.confirmBody")

        /// 确认按钮(destructive)。zh: "永久删除"
        static let confirmButton = String(localized: "account.delete.confirmButton")

        /// 取消。zh: "取消"
        static let cancel = String(localized: "account.delete.cancel")

        /// 成功提示。zh: "账号已删除。手机上的命盘已保留。"
        static let done = String(localized: "account.delete.done")

        /// 成功但本机 entitlement 失效未完成(待下次启动重试)。TASK-16。
        /// zh: "账号已删除。本机已购章节的状态会在下次打开 App 时更新。"
        static let doneLocalPending = String(localized: "account.delete.doneLocalPending")

        /// 失败标题。zh: "删除失败"
        static let failed = String(localized: "account.delete.failed")

        /// Apple 重认证失败文案(format 串,%@ = 错误描述)。
        /// zh: "Apple 认证失败:%@"
        static let appleAuthFailedFormat = String(localized: "account.delete.appleAuthFailed")

        /// DELETE 网络失败兜底。zh: "网络错误,账号未删除,请重试"
        static let networkFailed = String(localized: "account.delete.networkFailed")

        /// Apple 未返回认证码。zh: "Apple 未返回认证码,请重试"
        static let noAuthCode = String(localized: "account.delete.noAuthCode")
    }

    // MARK: - AI 数据授权(T12,2026-11-23;老用户补授权 sheet)

    /// 老用户补授权(D4=B:sheet 也带复选框,勾选后「同意并继续」可用)。
    enum DataConsentCopy {
        /// sheet 标题。zh: "数据使用说明";en: "How we use your data"
        static let sheetTitle = String(localized: "dataConsent.sheetTitle")

        /// 说明正文(继续使用即表示同意的口径;复选框标签复用 BirthForm.dataConsentText)。
        static let body = String(localized: "dataConsent.body")

        /// 主按钮。zh: "同意并继续";en: "Agree & continue"
        static let agree = String(localized: "dataConsent.agree")
    }

    // MARK: - 排盘口径说明页(T3,2026-11-22 竞品差评对照;ChartBasisSheet 四节)

    /// 四节静态说明:真太阳时 / 立春 vs 农历新年 / 生肖年份五行 vs 日主 / 子时换日。
    /// 文案三语落 xcstrings(chartBasis.*);个性化行(T6 生肖差异 K4)由
    /// ChartBasisSheet 追加,不在此枚举。
    enum ChartBasis {
        /// S0 页标题。zh: "排盘口径说明";zh-Hant: "排盤口徑說明";
        /// en: "How your chart is calculated"
        static let title = String(localized: "chartBasis.title")

        /// 第一节标题。zh: "为什么排盘时间和我填的不一样?"
        static let solarTitle = String(localized: "chartBasis.solar.title")

        /// 第一节正文(你填写的时间原样保存 + 真太阳时校正三件事)。
        static let solarBody = String(localized: "chartBasis.solar.body")

        /// 第二节标题。zh: "为什么生肖和其他网站不一样?"
        static let yearTitle = String(localized: "chartBasis.year.title")

        /// 第二节正文(立春换年 vs 农历新年换年,口径不同不是算错)。
        static let yearBody = String(localized: "chartBasis.year.body")

        /// 第三节标题。zh: "生肖、年份五行和日主有什么区别?"
        static let dayMasterTitle = String(localized: "chartBasis.dayMaster.title")

        /// 第三节正文(「木牛」来自年柱,日主是本命五行,两个都对)。
        static let dayMasterBody = String(localized: "chartBasis.dayMaster.body")

        /// T18(2026-11-23)第四节标题:「子时怎么算?」。
        /// zh: "子时怎么算?";en: "How is the Zi hour handled?"
        static let ziTitle = String(localized: "chartBasis.zi.title")

        /// T18 第四节正文(23:00 换日 vs 早晚子时两派;本 App 用前者;
        /// **不得提及可在设置中更改**——子时设置行已于 2026-10-18 拔除)。
        static let ziBody = String(localized: "chartBasis.zi.body")

        /// 关闭按钮。zh: "关闭";zh-Hant: "關閉";en: "Close"
        static let close = String(localized: "chartBasis.close")
    }

    // MARK: - 看别人的盘:弹层(TASK-49.3)

    enum ViewOther {
        /// 弹层标题。zh: "看别人的盘";en: "View someone else's chart"
        static let title = String(localized: "viewother.sheet.title")

        /// 说明。zh: "只换现在看的盘。买过的命书留在你自己的盘上，随时能换回来。"
        static let subtitle = String(localized: "viewother.sheet.subtitle")

        /// 第一项标签。zh: "怎么称呼";en: "What do you call them?"
        static let nameLabel = String(localized: "viewother.name.label")

        /// 提示字。zh: "妈妈 / 爸爸 / 朋友";en: "Mom / Dad / Friend"
        static let namePlaceholder = String(localized: "viewother.name.placeholder")

        /// 小胶囊。zh: "妈妈";en: "Mom"
        static let nameMom = String(localized: "viewother.name.mom")

        /// 小胶囊。zh: "爸爸";en: "Dad"
        static let nameDad = String(localized: "viewother.name.dad")

        /// 称呼空着时的错。zh: "写一个称呼，换过去后好认是谁的盘"
        static let nameEmpty = String(localized: "viewother.name.empty")
    }

    // MARK: - 看别人的盘:顶上一行与换回提示(TASK-49.2)

    enum Viewing {
        /// 顶上一行:正在看别人的盘(%@ = 称呼)。zh: "正在看 · %@的命盘";en: "Viewing · %@'s chart"
        static func stripOther(_ alias: String) -> String {
            String(format: String(localized: "viewing.strip.other"), alias)
        }

        /// 顶上一行:看自己。zh: "我自己的命盘";en: "My own chart"
        static let stripOwn = String(localized: "viewing.strip.own")

        /// 「换回我的盘」(顶上一行的按钮 / 深度页看出别人时的三个出口 / 「我的」页描边按钮)。
        /// zh: "换回我的盘";en: "Back to my chart"
        static let back = String(localized: "viewing.back")

        /// 换回后底部提示。zh: "已换回你自己的盘";en: "You're back on your own chart"
        static let toastReturned = String(localized: "viewing.toast.returned")

        /// 付费墙标题下的小字(TASK-49.5;看别人时;%@ = 称呼)。
        /// zh: "这是%@的命书，和你自己那份分开购买";en: "This is %@'s reading, bought separately from yours"
        static func paywallOwnerOther(_ alias: String) -> String {
            String(format: String(localized: "paywall.owner.other"), alias)
        }
    }

    // MARK: - 修改出生信息(TASK-32.8)

    enum EditBirth {
        /// sheet 标题。zh: "修改出生信息";en: "Edit your birth details"
        static let title = String(localized: "editbirth.sheet.title")

        /// 副题(改完重排;旧解读删除;已购内容可转)。
        static let subtitle = String(localized: "editbirth.sheet.subtitle")

        /// 副题,正在更正别人的盘(TASK-49.4):称呼不变。zh: "填错了在这里改。称呼不变。"
        static let subtitleOther = String(localized: "editbirth.sheet.subtitleOther")

        /// 提交 CTA。zh: "保存并重排";en: "Save & recalculate"
        static let cta = String(localized: "editbirth.sheet.cta")

        /// 当前盘的出生信息读不出(存档缺失 / 缺原料)。
        static let errorPrepare = String(localized: "editbirth.error.prepare")

        /// 重排失败(网络 / 收集受影响购买失败)。
        static let errorSubmit = String(localized: "editbirth.error.submit")

        /// 服务端已定、本机没落地(再按一次确认重做本机这一步)。
        static let errorFinish = String(localized: "editbirth.error.finish")

        /// 装配失败 alert 标题。
        static let errorAlertTitle = String(localized: "editbirth.error.alertTitle")

        /// 当前盘有已购买的内容,不能改成「不知道出生时间」(TASK-33.1):表单上该选项置灰时的
        /// 说明,也是强行提交时表单里的错误行。
        /// zh: "这张命盘有已购买的内容，出生时间不能改成「不知道」"
        /// en: "This chart has purchases, so the birth time can't be changed to unknown."
        static let hourUnknownPurchased = String(localized: "editbirth.hourUnknown.purchased")
    }

    // MARK: - 换盘时的购买转移确认框(TASK-32.8)

    enum Rebind {
        static let title = String(localized: "rebind.sheet.title")
        /// 没有购买时的标题(TASK-49.4「确认更正」;合盘修改对方不传,仍用 `title`)。
        /// zh: "确认更正";en: "Confirm the correction"
        static let titleNone = String(localized: "rebind.sheet.titleNone")
        /// 有可转的项时主按钮(TASK-49.4;更正自己的盘)。zh: "是我填错了，转移";en: "My mistake — move it"
        static let actionCorrect = String(localized: "rebind.sheet.action.correct")
        /// 「不是填错,我想看别人的盘」描边按钮(TASK-49.4)。
        /// zh: "不是填错，我想看别人的盘";en: "Not a mistake — I want to view someone else's chart"
        static let actionViewOther = String(localized: "rebind.sheet.action.viewOther")
        /// 预检在飞 / 本机判定前的占位。zh: "正在核对购买…"
        static let checking = String(localized: "rebind.sheet.checking")
        static let intro = String(localized: "rebind.sheet.intro")
        static let moduleDeep = String(localized: "rebind.sheet.module.deep")
        static let moduleCompatibility = String(localized: "rebind.sheet.module.compatibility")

        /// 逐项状态文案。键是驼峰(`alreadyRebound`),与 `RebindStatus.rawValue` 的
        /// 蛇形(`already_rebound`)不同——不能拿 rawValue 拼键(拼出来查不到,会把键名
        /// 当文案显示给用户)。
        static func status(_ status: RebindStatus) -> String {
            let key: String = switch status {
            case .movable: "rebind.sheet.status.movable"
            case .revertible: "rebind.sheet.status.revertible"
            case .alreadyRebound: "rebind.sheet.status.alreadyRebound"
            case .rebound: "rebind.sheet.status.rebound"
            case .notAvailable: "rebind.sheet.status.notAvailable"
            case .sameChart: "rebind.sheet.status.sameChart"
            case .targetEntitled: "rebind.sheet.status.targetEntitled"
            }
            return String(localized: String.LocalizationValue(key))
        }

        static func unavailable(_ reason: AffectedPurchase.UnavailableReason) -> String {
            let key: String = switch reason {
            case .newChartHourUnknown: "rebind.sheet.unavailable.newChartHourUnknown"
            case .partnerBirthInfoMissing: "rebind.sheet.unavailable.partnerBirthInfoMissing"
            case .partnerHourUnknown: "rebind.sheet.unavailable.partnerHourUnknown"
            case .selfBirthInfoMissing: "rebind.sheet.unavailable.selfBirthInfoMissing"
            case .selfHourUnknown: "rebind.sheet.unavailable.selfHourUnknown"
            }
            return String(localized: String.LocalizationValue(key))
        }

        /// 规则一:每笔只能转一次,转错可改回一次。
        static let ruleOnce = String(localized: "rebind.sheet.rule.once")
        /// 规则二:确认后旧解读删除。
        static let ruleDeleteReadings = String(localized: "rebind.sheet.rule.deleteReadings")
        /// 确认按钮(有可转的项 / 没有可转的项)。
        static let actionConfirm = String(localized: "rebind.sheet.action.confirm")
        static let actionConfirmNone = String(localized: "rebind.sheet.action.confirmNone")
        static let committing = String(localized: "rebind.sheet.committing")
        /// 预检 / 提交失败(网络、限流之外的错误)。
        static let errorNetwork = String(localized: "rebind.error.network")
        /// 服务端已定、本机没落地。
        static let errorFinish = String(localized: "rebind.error.finish")
        /// 请求被服务端拒绝(422):重试没用,要重新排盘。
        static let errorRejected = String(localized: "rebind.error.rejected")
        /// 修改对方失败后名单没能还原。
        static let errorRestore = String(localized: "rebind.error.restore")
        static let errorAlertTitle = String(localized: "rebind.error.alertTitle")
    }
}
