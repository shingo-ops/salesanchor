#!/usr/bin/env bash
# SA Phone Secretary - 最小アプリのビルドスクリプト（proot内ツールのみで完結）。
# 手順は release-line-auto-export-app/tools/line-auto-export-app/build.sh を踏襲する。
#
# aapt package -m -J (R.java生成) -> javac(--release 8) -> dalvik-exchange(classes.dex)
#   -> aapt package(base apk) -> aapt add(dex同梱) -> zipalign -> apksigner(debug鍵で署名)
#
# 再実行可能。失敗したら即停止する(set -e)。
set -euo pipefail

APP_DIR="$(cd "$(dirname "${BASH_SOURCE[0]}")" && pwd)"
cd "$APP_DIR"

# javac は API23 でコンパイルする（minSdk 23 に合わせ、新しいAPIを誤って使わないため）。
# aapt のリソース解決に使う jar の場所は下の AAPT_JAR で決める（参照のみ・書き込まない）。
ANDROID_JAR="/usr/lib/android-sdk/platforms/android-23/android.jar"
# aapt のリソース解決だけ API34 の jar を「参照のみ」で使う。jar はリポジトリに入れない
# （tools/line-auto-export-app/.gitignore の sdk/ と同じ扱い）ので、同じ作業ツリーの
# 隣のアプリにあればそれを使い、無ければ別の作業ツリーの既存の置き場を見る。
AAPT_JAR="$APP_DIR/../line-auto-export-app/sdk/android-34.jar"
if [ ! -f "$AAPT_JAR" ]; then
  AAPT_JAR="/root/worktrees/salesanchor/release-line-auto-export-app/tools/line-auto-export-app/sdk/android-34.jar"
fi
BUILD_DIR="$APP_DIR/build"
OUT_DIR="$APP_DIR/out"
GEN_DIR="$BUILD_DIR/gen"
CLASSES_DIR="$BUILD_DIR/classes"
DEX_FILE="$BUILD_DIR/classes.dex"
KEYSTORE="$BUILD_DIR/debug.keystore"
# 署名の鍵は build/ に置く（リポジトリには入れない）。鍵が変わると実機の更新が
# 「署名が違う」で弾かれて入れ直しになるため、開発機に既にある鍵を引き継ぐ。
LEGACY_KEYSTORE="${SA_PHONE_SECRETARY_KEYSTORE:-/root/phone-secretary-app/build/debug.keystore}"
KEYSTORE_PASS="android"
KEY_ALIAS="sa-phone-secretary-debug"

echo "== SA Phone Secretary build =="

if [ ! -f "$KEYSTORE" ] && [ -f "$LEGACY_KEYSTORE" ]; then
  mkdir -p "$BUILD_DIR"
  cp -p "$LEGACY_KEYSTORE" "$KEYSTORE"
  echo "OK: 既存の署名鍵を引き継ぎました ($LEGACY_KEYSTORE)"
fi

if [ ! -f "$ANDROID_JAR" ]; then
  echo "ERROR: android.jar not found at $ANDROID_JAR" >&2
  exit 1
fi

if [ ! -f "$AAPT_JAR" ]; then
  echo "ERROR: android-34.jar not found at $AAPT_JAR (aaptのリソース解決に必要)" >&2
  exit 1
fi

rm -rf "$GEN_DIR" "$CLASSES_DIR" "$DEX_FILE" \
  "$OUT_DIR/app-unsigned.apk" "$OUT_DIR/app-aligned.apk" "$OUT_DIR/app-debug.apk"
mkdir -p "$GEN_DIR" "$CLASSES_DIR" "$OUT_DIR"

echo "-- [1/7] aapt package -m -J (R.java生成) --"
aapt package -f -m -J "$GEN_DIR" \
  -M AndroidManifest.xml \
  -S res \
  -I "$AAPT_JAR"
echo "OK: $GEN_DIR"

echo "-- [2/7] javac --release 8 (API23) --"
mapfile -t JAVA_SOURCES < <(find src/java "$GEN_DIR" -name '*.java')
javac --release 8 -encoding UTF-8 -cp "$ANDROID_JAR" -d "$CLASSES_DIR" "${JAVA_SOURCES[@]}"
echo "OK: javac compiled ${#JAVA_SOURCES[@]} file(s) -> $CLASSES_DIR"

echo "-- [3/7] dalvik-exchange (classes -> classes.dex) --"
dalvik-exchange --dex --output="$DEX_FILE" "$CLASSES_DIR"
echo "OK: $DEX_FILE"

echo "-- [4/7] aapt package (resources + manifest -> app-unsigned.apk) --"
aapt package -f \
  -M AndroidManifest.xml \
  -S res \
  -I "$AAPT_JAR" \
  -F "$OUT_DIR/app-unsigned.apk"
echo "OK: $OUT_DIR/app-unsigned.apk"

echo "-- [5/7] aapt add (classes.dex を同梱) --"
(cd "$BUILD_DIR" && aapt add "$OUT_DIR/app-unsigned.apk" classes.dex)
echo "OK: classes.dex embedded"

echo "-- [6/7] zipalign --"
zipalign -f -p 4 "$OUT_DIR/app-unsigned.apk" "$OUT_DIR/app-aligned.apk"
echo "OK: $OUT_DIR/app-aligned.apk"

echo "-- [7/7] debug keystore (keytool, 初回のみ作成) + apksigner sign --"
if [ ! -f "$KEYSTORE" ]; then
  keytool -genkeypair -v \
    -keystore "$KEYSTORE" \
    -storepass "$KEYSTORE_PASS" \
    -keypass "$KEYSTORE_PASS" \
    -alias "$KEY_ALIAS" \
    -keyalg RSA -keysize 2048 -validity 10000 \
    -dname "CN=SA Phone Secretary Debug, OU=dev, O=salesanchor, C=JP"
  echo "OK: created $KEYSTORE"
else
  echo "OK: reusing existing $KEYSTORE"
fi

apksigner sign \
  --ks "$KEYSTORE" \
  --ks-pass "pass:$KEYSTORE_PASS" \
  --key-pass "pass:$KEYSTORE_PASS" \
  --ks-key-alias "$KEY_ALIAS" \
  --out "$OUT_DIR/app-debug.apk" \
  "$OUT_DIR/app-aligned.apk"
echo "OK: $OUT_DIR/app-debug.apk"

echo "== build complete: $OUT_DIR/app-debug.apk =="
