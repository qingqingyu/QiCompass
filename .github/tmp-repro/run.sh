#!/bin/bash
# 临时复现:模拟器里真点一遍「合盘 → 分享合盘卡 → 分享」,简 / 英 / 繁各一遍
set -uo pipefail
HERE="$(cd "$(dirname "$0")" && pwd)"; ROOT="$(cd "$HERE/../.." && pwd)"
OUT="$ROOT/repro-out"; mkdir -p "$OUT/shots" "$OUT/samples" "$OUT/keyshots"
APPID=com.qicompass.app
limit() { perl -e 'alarm shift; exec @ARGV' "$@"; }

IFS=$'\t' read -r UDID LABEL <<<"$(python3 "$HERE/pick_device.py")"
[ -n "$UDID" ] || { echo "没有挑到模拟器"; exit 1; }
echo "REPRO device=$LABEL udid=$UDID"
xcrun simctl boot "$UDID"; limit 600 xcrun simctl bootstatus "$UDID" -b | tail -1

# 计划:「改法@系统文字大小:测试,测试 …」,同一台机器里依次编译、依次点。改法相同就不重编。
# 改法 = variants/<名字>/:REF 文件写提交号 = 整个 ios/ 换成那一版;*.swift.txt = 盖上这几个文件
PLAN="${REPRO_PLAN:-current@large:test1_zh,test2_en}"

xcodebuild build-for-testing -project "$HERE/uitest/Repro.xcodeproj" -scheme Repro \
  -destination "id=$UDID" -derivedDataPath "$ROOT/ddt" > "$OUT/build-uitest.log" 2>&1 \
  || { grep -E "error:" "$OUT/build-uitest.log" | sort -u | head -30; tail -40 "$OUT/build-uitest.log"; exit 1; }
echo "REPRO uitest build ok $(date +%T)"

build() {
  xcodebuild build -project "$ROOT/ios/QiCompass/QiCompass.xcodeproj" -scheme QiCompass \
    -configuration Debug -destination "id=$UDID" -derivedDataPath "$ROOT/dd" \
    USE_MOCK_API_CLIENT=YES COMPILER_INDEX_STORE_ENABLE=NO "$@" > "$OUT/build-$variant.log" 2>&1
}

# 换源码:从提交里的 ios/ 出发,再换成这一种改法,最后打复现补丁
prepare() {
  local dir="$HERE/variants/$variant" ref=HEAD f name target
  if [ -f "$dir/REF" ]; then
    git -C "$ROOT" fetch -q --depth 1 origin "$(cat "$dir/REF")" || return 1
    ref="$(cat "$dir/REF")"
  fi
  rm -rf "$ROOT/ios" && git -C "$ROOT" checkout -q "$ref" -- ios || return 1
  for f in "$dir"/*.swift.txt; do
    [ -f "$f" ] || continue
    name="$(basename "$f" .txt)"
    target="$(find "$ROOT/ios/QiCompass/QiCompass" -name "$name" | head -1)"
    [ -n "$target" ] || { echo "找不到 $name"; return 1; }
    cp "$f" "$target"; echo "REPRO $variant 换上 $name"
  done
  echo "REPRO $variant 源码 = $(git -C "$ROOT" log -1 --format='%h %ad' --date=iso "$ref")"
  python3 "$HERE/patch_app.py"
}

failed=0; built=""
for item in $PLAN; do
  head="${item%%:*}"; tests="$(echo "${item#*:}" | tr ',' ' ')"
  variant="${head%%@*}"; size=large; [ "$head" = "$variant" ] || size="${head#*@}"
  if [ "$variant" != current ] && [ ! -d "$HERE/variants/$variant" ]; then
    echo "没有 variants/$variant"; exit 1
  fi
  if [ "$built" != "$variant" ]; then
    prepare || exit 1
    echo "REPRO $variant build start $(date +%T)"
    if ! build CODE_SIGN_IDENTITY=- CODE_SIGN_STYLE=Manual DEVELOPMENT_TEAM= PROVISIONING_PROFILE_SPECIFIER=; then
      grep -E "error:" "$OUT/build-$variant.log" | sort -u | head -40; tail -30 "$OUT/build-$variant.log"; exit 1
    fi
    built="$variant"
    echo "REPRO $variant build ok $(date +%T)"
  fi
  APP="$ROOT/dd/Build/Products/Debug-iphonesimulator/QiCompass.app"
  xcrun simctl ui "$UDID" content_size "$size" || exit 1
  echo "REPRO 系统文字大小 = $(xcrun simctl ui "$UDID" content_size)"

  for t in $tests; do
    tag="$variant-$size-$t"
    if [ "$t" = test4_systemZh ]; then
      xcrun simctl spawn "$UDID" defaults write "Apple Global Domain" AppleLanguages -array zh-Hans-CN en-CN
      xcrun simctl spawn "$UDID" defaults write "Apple Global Domain" AppleLocale zh_CN
      xcrun simctl shutdown "$UDID"; xcrun simctl boot "$UDID"
      limit 600 xcrun simctl bootstatus "$UDID" -b | tail -1
    fi
    xcrun simctl terminate "$UDID" $APPID >/dev/null 2>&1
    xcrun simctl uninstall "$UDID" $APPID >/dev/null 2>&1
    xcrun simctl install "$UDID" "$APP" || { echo "安装失败"; exit 1; }
    flag="$OUT/.watch-$tag"; touch "$flag"
    bash "$HERE/watch.sh" "$UDID" "$tag" "$OUT" "$flag" & watcher=$!
    mkdir -p "$OUT/keyshots/$tag"
    TEST_RUNNER_REPRO_OUT="$OUT/keyshots/$tag" limit 420 xcodebuild test-without-building \
      -project "$HERE/uitest/Repro.xcodeproj" -scheme Repro -destination "id=$UDID" \
      -derivedDataPath "$ROOT/ddt" -only-testing:"ReproUITests/ReproUITests/$t" \
      -test-timeouts-enabled YES -default-test-execution-time-allowance 300 \
      -maximum-test-execution-time-allowance 360 \
      -resultBundlePath "$OUT/$tag.xcresult" > "$OUT/$tag.log" 2>&1
    rc=$?
    rm -f "$flag"; wait $watcher 2>/dev/null
    cp "$(xcrun simctl get_app_container "$UDID" $APPID data)/Documents/repro.log" "$OUT/$tag.app.log" 2>/dev/null
    [ $rc -eq 0 ] || failed=1
    echo "===== $tag rc=$rc $(date +%T) ====="
    grep -E "REPRO-UI|error: |Test Case .*(passed|failed)|Failed to|Timed out|Crash|crash" "$OUT/$tag.log" | cut -c1-300 | head -80
    echo "--- App 自己的记录"; cat "$OUT/$tag.app.log" 2>/dev/null | head -80
    echo "--- CPU"; awk '{print $1, $3}' "$OUT/$tag.cpu.log" 2>/dev/null | paste -sd' ' - | cut -c1-1500
    for f in $(ls "$OUT"/samples/"$tag"-*.txt 2>/dev/null | head -3); do
      echo "===== SAMPLE $(basename "$f")"
      sed -n '/^Call graph/,/^$/p' "$f" | cut -c1-230 | head -90
    done
  done
done
exit $failed
