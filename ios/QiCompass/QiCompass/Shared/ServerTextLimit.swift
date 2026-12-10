// 输入截断的双端口径(TASK-31.6)。
//
// 后端 Pydantic 的 `max_length` 按码位计(Python `len()`),iOS 的 `String.count` /
// `prefix(n)` 按字符(字素簇)计。一个 emoji 可能由多个码位组成:👨‍👩‍👧‍👦 是 1 个字符、
// 7 个码位。只按字符截,含较多 emoji 的输入会超出后端上限被 422 拒掉,而 iOS 把合盘的
// INVALID_INPUT 当终态,用户只看到「请求未被接受」,看不出是称呼的问题。
//
// 规则:先按字符截到 `maxCharacters`,再从末尾逐个去掉**整个**字符,直到码位数不超过
// `maxScalars`。绝不在字符中间截断(会留下半个 emoji 或孤立的变音符号)。
// 上限值与后端 schema 一一对应,改后端 `max_length` 时同步改这里的调用点。

extension String {
    /// 按「最多 `maxCharacters` 个字符,且最多 `maxScalars` 个码位」截断,只在字符边界截。
    ///
    /// 结果恒为原串的前缀;两个上限都不超时原样返回。
    func clampedForServer(maxCharacters: Int, maxScalars: Int) -> String {
        precondition(maxCharacters >= 0 && maxScalars >= 0, "上限不能为负")
        var clamped = count > maxCharacters ? String(prefix(maxCharacters)) : self
        // removeLast() 去掉的是最后一个完整字符;空串时码位数为 0,循环条件自然不成立
        while clamped.unicodeScalars.count > maxScalars {
            clamped.removeLast()
        }
        return clamped
    }
}
