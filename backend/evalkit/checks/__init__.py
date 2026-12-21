"""evalkit 判据层。

L1 确定性(deterministic)/ L2 接地(grounding)/ L3 裁判(rubric + judge,
在上级目录)。签名 module-agnostic:(module, parsed_output, engine_result),
二期接老 3 模块(bazi_deep 等)时 runner 不改分支。

style(2026-12-21 去 AI 味)不在上面的判据分层里:它是给合盘 / 问事量文风的
「尺子」,只出信号不进 verdict,由采样脚本单独调用(plan S2 的
``evalkit/style_sample.py``,随后落地;主 runner 不 import 它)。
"""
