#!/bin/bash
# 临时复现:模拟器里真点一遍「合盘 → 分享合盘卡 → 分享」,简 / 英 / 繁各一遍
set -uo pipefail
HERE="$(cd "$(dirname "$0")" && pwd)"; ROOT="$(cd "$HERE/../.." && pwd)"
OUT="$ROOT/repro-out"; mkdir -p "$OUT/shots" "$OUT/samples" "$OUT/keyshots"
APPID=com.qicompass.app
TESTS="${REPRO_TESTS:-test1_zh test2_en test3_zhHant test5_enThenZh test4_systemZh}"
limit() { perl -e 'alarm shift; exec @ARGV' "$@"; }

IFS=$'\t' read -r UDID LABEL <<<"$(python3 "$HERE/pick_device.py")"
[ -n "$UDID" ] || { echo "没有挑到模拟器"; exit 1; }
echo "REPRO device=$LABEL udid=$UDID variant=${REPRO_VARIANT:-current}"
xcrun simctl boot "$UDID"; limit 600 xcrun simctl bootstatus "$UDID" -b | tail -1

if [ "${REPRO_VARIANT:-current}" = before ]; then
  for f in PairShareSheet PairShareCardView; do
    cp "$HERE/before/$f.swift.txt" "$ROOT/ios/QiCompass/QiCompass/Features/Compatibility/$f.swift"
  done
  echo "REPRO 换回修复前的分享页"
fi
python3 "$HERE/patch_app.py" || exit 1

build() {
  xcodebuild build -project "$ROOT/ios/QiCompass/QiCompass.xcodeproj" -scheme QiCompass \
    -configuration Debug -destination "id=$UDID" -derivedDataPath "$ROOT/dd" \
    USE_MOCK_API_CLIENT=YES COMPILER_INDEX_STORE_ENABLE=NO "$@" > "$OUT/build.log" 2>&1
}
echo "REPRO build start $(date +%T)"
if ! build CODE_SIGN_IDENTITY=- CODE_SIGN_STYLE=Manual DEVELOPMENT_TEAM= PROVISIONING_PROFILE_SPECIFIER=; then
  grep -E "error:|error " "$OUT/build.log" | sort -u | head -30
  echo "REPRO 临时签名没编过,改用不签名"
  build CODE_SIGNING_ALLOWED=NO || { grep -E "error:" "$OUT/build.log" | sort -u | head -40; tail -30 "$OUT/build.log"; exit 1; }
fi
echo "REPRO build ok $(date +%T)"
APP="$ROOT/dd/Build/Products/Debug-iphonesimulator/QiCompass.app"
/usr/libexec/PlistBuddy -c "Print :UseMockAPIClient" "$APP/Info.plist"

xcodebuild build-for-testing -project "$HERE/uitest/Repro.xcodeproj" -scheme Repro \
  -destination "id=$UDID" -derivedDataPath "$ROOT/ddt" > "$OUT/build-uitest.log" 2>&1 \
  || { grep -E "error:" "$OUT/build-uitest.log" | sort -u | head -30; tail -40 "$OUT/build-uitest.log"; exit 1; }
echo "REPRO uitest build ok $(date +%T)"

failed=0
for t in $TESTS; do
  if [ "$t" = test4_systemZh ]; then
    xcrun simctl spawn "$UDID" defaults write "Apple Global Domain" AppleLanguages -array zh-Hans-CN en-CN
    xcrun simctl spawn "$UDID" defaults write "Apple Global Domain" AppleLocale zh_CN
    xcrun simctl shutdown "$UDID"; xcrun simctl boot "$UDID"
    limit 600 xcrun simctl bootstatus "$UDID" -b | tail -1
  fi
  xcrun simctl terminate "$UDID" $APPID >/dev/null 2>&1
  xcrun simctl uninstall "$UDID" $APPID >/dev/null 2>&1
  xcrun simctl install "$UDID" "$APP" || { echo "安装失败"; exit 1; }
  flag="$OUT/.watch-$t"; touch "$flag"
  bash "$HERE/watch.sh" "$UDID" "$t" "$OUT" "$flag" & watcher=$!
  mkdir -p "$OUT/keyshots/$t"
  echo "::group::REPRO $t"
  TEST_RUNNER_REPRO_OUT="$OUT/keyshots/$t" limit 600 xcodebuild test-without-building \
    -project "$HERE/uitest/Repro.xcodeproj" -scheme Repro -destination "id=$UDID" \
    -derivedDataPath "$ROOT/ddt" -only-testing:"ReproUITests/ReproUITests/$t" \
    -test-timeouts-enabled YES -default-test-execution-time-allowance 480 \
    -maximum-test-execution-time-allowance 540 \
    -resultBundlePath "$OUT/$t.xcresult" > "$OUT/$t.log" 2>&1
  rc=$?
  rm -f "$flag"; wait $watcher 2>/dev/null
  cp "$(xcrun simctl get_app_container "$UDID" $APPID data)/Documents/repro.log" "$OUT/$t.app.log" 2>/dev/null
  echo "::endgroup::"
  [ $rc -eq 0 ] || failed=1
  echo "===== $t rc=$rc ====="
  grep -E "REPRO-UI|error: |Test Case .*(passed|failed)|Failed to|Timed out|Crash|crash" "$OUT/$t.log" | cut -c1-300 | head -80
  echo "--- App 自己的记录"; cat "$OUT/$t.app.log" 2>/dev/null | head -80
  echo "--- CPU"; awk '{print $1, $3}' "$OUT/$t.cpu.log" 2>/dev/null | paste -sd' ' - | cut -c1-1500
done
ls "$OUT/samples"
for f in "$OUT"/samples/*.txt; do
  [ -f "$f" ] || continue
  echo "===== SAMPLE $(basename "$f")"
  sed -n '/^Call graph/,/^$/p' "$f" | cut -c1-230 | head -90
done
exit $failed
