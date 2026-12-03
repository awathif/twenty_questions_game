#!/usr/bin/env bash
set -euo pipefail

ROOT="$(cd "$(dirname "${BASH_SOURCE[0]}")/.." && pwd)"
VERSION="${1:-${GITHUB_REF_NAME:-0.1.0}}"
VERSION="${VERSION#v}"
cd "$ROOT"

if ! command -v appimagetool >/dev/null 2>&1; then
  echo "appimagetool is required. Install it from AppImageKit or use the release workflow." >&2
  exit 1
fi

npm ci --prefix frontend
npm run generate --prefix frontend
python3 -m pip install -r requirements.txt -r installer/requirements-build.txt

rm -rf build/AppDir dist/TwentyQuestions
python3 -m PyInstaller --noconfirm --clean --onedir --name TwentyQuestions \
  --paths . \
  --add-data 'frontend/.output/public:frontend/.output/public' \
  --collect-all langgraph \
  --collect-all langchain_core \
  --collect-all langchain_openai \
  --collect-all openai \
  --collect-all psycopg \
  --collect-all psycopg_binary \
  --hidden-import twenty.llm \
  --hidden-import twenty.models \
  installer/launcher.py

APPDIR="$ROOT/build/AppDir"
mkdir -p "$APPDIR/usr/bin" "$ROOT/dist"
cp -a "$ROOT/dist/TwentyQuestions" "$APPDIR/usr/bin/"
cp "$ROOT/installer/AppRun" "$APPDIR/AppRun"
cp "$ROOT/installer/twenty-questions.desktop" "$APPDIR/twenty-questions.desktop"
cp "$ROOT/installer/twenty-questions.svg" "$APPDIR/twenty-questions.svg"
chmod +x "$APPDIR/AppRun" "$APPDIR/usr/bin/TwentyQuestions/TwentyQuestions"
ARCH=x86_64 appimagetool "$APPDIR" "$ROOT/dist/TwentyQuestions-$VERSION.AppImage"
echo "Built dist/TwentyQuestions-$VERSION.AppImage"
