#!/usr/bin/env python3
"""生肖 chip 小图标:从 512px 细线原图生成 24pt 专用图(2026-12-25)。

为什么要单独一套:原图是 512px 的 1-2px 细线稿,给 140pt 大图用刚好;chip 里直接
缩到 60px 时,GPU 双线性采样每个目标像素只看 2×2 个源像素,8 倍缩小下大半线条
落在采样点之间 → 线断成碎点。这里先把线加粗再按面积平均缩小,输出与屏幕像素
1:1 的 @2x / @3x,运行时不再缩放。

产物 = Assets.xcassets/ZodiacChip_{Name}.imageset(黑色 + alpha 的 template 图,
颜色由调用侧 token 决定,所以没有 dark 变体)。勿手改,改参数后重跑本脚本。

用法:
  python3 tools/build_zodiac_chip_icons.py           # 生成
  python3 tools/build_zodiac_chip_icons.py --check   # 重算比对(像素级,不比 PNG 压缩字节)

纯标准库(Pillow 未批准引入)。
"""
from __future__ import annotations

import json
import struct
import sys
import zlib
from pathlib import Path

ASSETS = Path(__file__).resolve().parents[1] / "ios/QiCompass/QiCompass/Resources/Assets.xcassets"
NAMES = ("Rat", "Ox", "Tiger", "Rabbit", "Dragon", "Snake",
         "Horse", "Goat", "Monkey", "Rooster", "Dog", "Pig")
POINT_SIZE = 24          # 与 ZodiacRevealView.chipImageSize 一致
SCALES = (2, 3)          # iPhone 只有 @2x / @3x
STROKE_RADIUS = 2.0      # 源图像素:线条每侧加粗这么多
ALPHA_GAIN = 1.6         # 各原图线条浓淡不一(虎 / 蛇偏灰),拉到接近实墨
PNG_SIGNATURE = b"\x89PNG\r\n\x1a\n"


def read_alpha(path: Path) -> tuple[int, int, bytearray]:
    """读 8-bit RGBA 非隔行 PNG,返回 (宽, 高, alpha 平面)。其他格式直接报错。"""
    data = path.read_bytes()
    if data[:8] != PNG_SIGNATURE:
        raise ValueError(f"{path}: 不是 PNG")
    pos, idat, header = 8, b"", None
    while pos < len(data):
        length, kind = struct.unpack(">I4s", data[pos:pos + 8])
        body = data[pos + 8:pos + 8 + length]
        if kind == b"IHDR":
            header = struct.unpack(">IIBBBBB", body)
        elif kind == b"IDAT":
            idat += body
        pos += 12 + length
    if header is None or header[2:] != (8, 6, 0, 0, 0):
        raise ValueError(f"{path}: 只支持 8-bit RGBA 非隔行,实际 IHDR={header}")
    width, height = header[:2]
    stride, raw = width * 4, zlib.decompress(idat)
    prev, alpha = bytearray(stride), bytearray()
    for y in range(height):
        start = y * (stride + 1)
        kind, line = raw[start], bytearray(raw[start + 1:start + 1 + stride])
        for i in range(stride):
            left = line[i - 4] if i >= 4 else 0
            up = prev[i]
            if kind == 0:
                break
            if kind == 1:
                pred = left
            elif kind == 2:
                pred = up
            elif kind == 3:
                pred = (left + up) // 2
            elif kind == 4:
                corner = prev[i - 4] if i >= 4 else 0
                p = left + up - corner
                pa, pb, pc = abs(p - left), abs(p - up), abs(p - corner)
                pred = left if pa <= pb and pa <= pc else up if pb <= pc else corner
            else:
                raise ValueError(f"{path}: 未知 PNG 行过滤器 {kind}")
            line[i] = (line[i] + pred) & 0xFF
        alpha += line[3::4]
        prev = line
    return width, height, alpha


def thicken(width: int, height: int, alpha: bytearray) -> bytearray:
    """圆形邻域取最大值 = 每条线两侧各加粗 STROKE_RADIUS 像素。"""
    reach = int(STROKE_RADIUS)
    disk = [(dx, dy) for dy in range(-reach, reach + 1) for dx in range(-reach, reach + 1)
            if dx * dx + dy * dy <= STROKE_RADIUS * STROKE_RADIUS]
    out = bytearray(width * height)
    for index, value in enumerate(alpha):
        if value == 0:
            continue
        value = min(255, round(value * ALPHA_GAIN))
        x, y = index % width, index // width
        for dx, dy in disk:
            nx, ny = x + dx, y + dy
            if 0 <= nx < width and 0 <= ny < height and out[ny * width + nx] < value:
                out[ny * width + nx] = value
    return out


def _spans(source: int, target: int) -> list[list[tuple[int, float]]]:
    """每个目标像素覆盖哪些源像素、各占多少(面积平均的一维权重)。"""
    ratio, spans = source / target, []
    for t in range(target):
        low, high = t * ratio, (t + 1) * ratio
        spans.append([(s, min(high, s + 1) - max(low, s))
                      for s in range(int(low), min(source, int(high) + 1))
                      if min(high, s + 1) > max(low, s)])
    return spans


def shrink(width: int, height: int, alpha: bytearray, size: int) -> bytes:
    """按面积平均缩小:每个源像素都计入,线不会断。"""
    columns, rows = _spans(width, size), _spans(height, size)
    lines = [[sum(alpha[y * width + s] * w for s, w in span) for span in columns]
             for y in range(height)]
    area = (width / size) * (height / size)
    return bytes(min(255, round(sum(lines[s][x] * w for s, w in span) / area))
                 for span in rows for x in range(size))


def write_png(path: Path, size: int, alpha: bytes) -> None:
    rows = b"".join(
        b"\0" + b"".join(b"\0\0\0" + alpha[y * size + x:y * size + x + 1] for x in range(size))
        for y in range(size))

    def chunk(kind: bytes, body: bytes) -> bytes:
        return struct.pack(">I", len(body)) + kind + body + struct.pack(">I", zlib.crc32(kind + body))

    path.write_bytes(PNG_SIGNATURE
                     + chunk(b"IHDR", struct.pack(">IIBBBBB", size, size, 8, 6, 0, 0, 0))
                     + chunk(b"IDAT", zlib.compress(rows, 9)) + chunk(b"IEND", b""))


def contents_json(name: str) -> str:
    images = [{"filename": f"ZodiacChip_{name}@{s}x.png", "idiom": "universal", "scale": f"{s}x"}
              for s in SCALES]
    return json.dumps({
        "images": images,
        "info": {"author": "xcode", "version": 1},
        "properties": {"template-rendering-intent": "template"},
    }, indent=2) + "\n"


def main() -> int:
    if sys.argv[1:] not in ([], ["--check"]):
        print(__doc__)
        return 2
    check, stale = bool(sys.argv[1:]), []
    for name in NAMES:
        width, height, alpha = read_alpha(ASSETS / f"Zodiac_{name}.imageset/Zodiac_{name}.png")
        bold = thicken(width, height, alpha)
        folder = ASSETS / f"ZodiacChip_{name}.imageset"
        manifest = folder / "Contents.json"
        if check:
            if not manifest.is_file() or manifest.read_text(encoding="utf-8") != contents_json(name):
                stale.append(str(manifest.relative_to(ASSETS)))
        else:
            folder.mkdir(exist_ok=True)
            manifest.write_text(contents_json(name), encoding="utf-8")
        for scale in SCALES:
            size = POINT_SIZE * scale
            expected = shrink(width, height, bold, size)
            path = folder / f"ZodiacChip_{name}@{scale}x.png"
            if not check:
                write_png(path, size, expected)
            elif not path.is_file() or read_alpha(path) != (size, size, expected):
                stale.append(str(path.relative_to(ASSETS)))
    if stale:
        print("FAIL 生肖 chip 小图标与生成结果不一致,重跑 python3 tools/build_zodiac_chip_icons.py:")
        print("\n".join(f"  {item}" for item in stale))
        return 1
    print(f"PASS 生肖 chip 小图标 {len(NAMES)} 套 × @2x/@3x " + ("一致" if check else "已生成"))
    return 0


if __name__ == "__main__":
    sys.exit(main())
