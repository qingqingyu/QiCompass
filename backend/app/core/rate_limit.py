"""应用内令牌桶限流(只用标准库;D4 拍板,TASK-32.6)。

为什么需要:入口 Caddy 不限流,应用的每日额度只数真正调用 AI 的请求。排盘一次约
55–80 ms,2 核服务器每秒几十个纯计算请求(排盘 / 合盘 / 每日端点、命中缓存或被拒的
解读、注定失败的翻译核验)就能把 CPU 占满。

每个 worker 进程各自持有一份桶(`WEB_CONCURRENCY=2` 时实际上限翻倍)——不做跨进程
协调:这是防 CPU 被占满的粗闸,不是精确计费。

内存有上界:每个桶最多记 `max_keys` 个键,超过就淘汰最久未用的键。被淘汰的键下次
按满桶算——宁可放行,也不让内存无界。
"""

from __future__ import annotations

import threading
import time
from collections import OrderedDict
from typing import Callable, Optional


class TokenBucketLimiter:
    """按 key 的令牌桶:容量 `capacity`,每秒补充 `refill_per_sec`。"""

    def __init__(self, *, capacity: int, refill_per_sec: float, max_keys: int,
                 clock: Callable[[], float] = time.monotonic) -> None:
        if capacity <= 0:
            raise ValueError(f"capacity 必须为正(收到 {capacity})")
        if refill_per_sec <= 0:
            raise ValueError(f"refill_per_sec 必须为正(收到 {refill_per_sec})")
        if max_keys <= 0:
            raise ValueError(f"max_keys 必须为正(收到 {max_keys})")
        self.capacity = float(capacity)
        self.refill_per_sec = float(refill_per_sec)
        self.max_keys = int(max_keys)
        self._clock = clock
        self._lock = threading.Lock()
        # key -> (剩余令牌, 上次更新的时钟读数);OrderedDict 按最近使用排序
        self._buckets: "OrderedDict[str, tuple[float, float]]" = OrderedDict()

    def try_acquire(self, key: str, cost: int = 1) -> Optional[float]:
        """取 `cost` 个令牌。放行返回 None;否则返回还要等多少秒。

        被拒的请求不扣令牌,但会把桶的「上次更新」推到此刻(此后的补充从现在算起)。
        cost 大于容量时永远等不到,按配置错误抛 ValueError(不返回一个看似有效、
        实际永远满足不了的等待时间)。
        """
        if cost <= 0:
            raise ValueError(f"cost 必须为正(收到 {cost})")
        if cost > self.capacity:
            raise ValueError(f"cost={cost} 超过桶容量 {self.capacity:g}")
        with self._lock:
            now = self._clock()
            entry = self._buckets.get(key)
            if entry is None:
                if len(self._buckets) >= self.max_keys:
                    self._buckets.popitem(last=False)  # 淘汰最久未用的键
                tokens = self.capacity
            else:
                tokens, last = entry
                tokens = min(self.capacity, tokens + (now - last) * self.refill_per_sec)
                self._buckets.move_to_end(key)  # 刚用过的键挪到最新
            if tokens >= cost:
                self._buckets[key] = (tokens - cost, now)
                return None
            self._buckets[key] = (tokens, now)
            return (cost - tokens) / self.refill_per_sec

    def __len__(self) -> int:
        """当前在记的键数(测试与诊断用)。"""
        with self._lock:
            return len(self._buckets)
