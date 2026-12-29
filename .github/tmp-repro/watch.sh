#!/bin/bash
# 后台监视:每 1.5 秒一张截图 + 一次 CPU;主线程卡住(App 自己写的 BLOCKED)或 CPU 连续打满就抓调用栈
UDID="$1"; TAG="$2"; OUT="$3"; FLAG="$4"
i=0; hot=0; samples=0
while [ -f "$FLAG" ]; do
  i=$((i + 1)); now=$(date +%s)
  if [ $((i % 2)) -eq 1 ]; then
    xcrun simctl io "$UDID" screenshot --type=jpeg "$OUT/shots/$TAG-$now.jpg" >/dev/null 2>&1
  fi
  pid=$(pgrep -f 'QiCompass\.app/QiCompass( |$)' | tail -1)
  if [ -n "$pid" ]; then
    cpu=$(top -l 2 -s 1 -pid "$pid" -stats cpu 2>/dev/null | tail -1 | tr -d ' ')
    last=$(tail -1 "$(xcrun simctl get_app_container "$UDID" com.qicompass.app data 2>/dev/null)/Documents/repro.log" 2>/dev/null)
    echo "$now pid=$pid cpu=$cpu app_log=$last" >> "$OUT/$TAG.cpu.log"
    if [ "${cpu%%.*}" -ge 85 ] 2>/dev/null; then hot=$((hot + 1)); else hot=0; fi
    case "$last" in *BLOCKED\ *) stuck=1 ;; *) stuck=0 ;; esac
    case "$last" in *UNBLOCKED*) stuck=0 ;; esac
    if [ "$samples" -lt 12 ] && { [ "$stuck" -eq 1 ] || [ "$hot" -ge 2 ]; }; then
      samples=$((samples + 1))
      sample "$pid" 2 -file "$OUT/samples/$TAG-$now-stuck$stuck-hot$hot.txt" >/dev/null 2>&1 \
        || sudo sample "$pid" 2 -file "$OUT/samples/$TAG-$now-stuck$stuck-hot$hot.txt" >/dev/null 2>&1
    fi
  else
    sleep 1
  fi
done
