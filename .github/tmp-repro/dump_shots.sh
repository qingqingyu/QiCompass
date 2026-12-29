#!/bin/bash
# 关键截图缩小后以 base64 打进日志(取不到 artifact 时的备用)
OUT="$(cd "$(dirname "$0")/../.." && pwd)/repro-out"
find "$OUT/keyshots" -name '*.png' | sort | while read -r f; do
  j="${f%.png}.small.jpg"
  sips -Z 800 -s format jpeg -s formatOptions 45 "$f" --out "$j" >/dev/null 2>&1 || continue
  echo "REPRO-IMG BEGIN $(basename "$(dirname "$f")")/$(basename "$f" .png)"
  base64 -i "$j" | fold -w 4000; echo
  echo "REPRO-IMG END"
done
