#!/bin/bash
# Assembla "Personal Finance.app" e la mette in Applicazioni.
#
#   bash mac_app/build_app.sh            compila l'interfaccia e assembla l'app
#
# L'app contiene un proprio Python: non dipende da quello del Mac né dalla cartella
# del progetto. I dati restano in ~/Library/Application Support/PersonalFinance.
set -euo pipefail

SOURCE="$(cd "$(dirname "${BASH_SOURCE[0]}")/.." && pwd)"
NAME="Personal Finance"
BUNDLE_ID="local.personalfinance.app"
DATA_DIR="${PERSONAL_FINANCE_DATA_DIR:-$HOME/Library/Application Support/PersonalFinance}"
PROJECT_DB="${PF_PROJECT_DB:-$SOURCE/bank_cleaner.db}"
PROJECT_CONFIG="${PF_PROJECT_CONFIG:-$SOURCE/config}"
LOCK="${PF_LOCK:-$SOURCE/mac_app/requirements.lock}"
PYTHON_URL="${PF_PYTHON_URL:-https://github.com/astral-sh/python-build-standalone/releases/download/20261215/cpython-3.12.16%2B20261215-aarch64-apple-darwin-install_only_stripped.tar.gz}"
PYTHON_SHA256="${PF_PYTHON_SHA256:-608715a9847420a9928bdf8d2fb8138b85fdd688880a5f957c25513160597255}"

say() { printf '• %s\n' "$1"; }
stop() { printf '\nMi fermo: %s\n' "$1" >&2; exit 1; }

if [ "${PF_TEST_PLATFORM:-}" != "1" ]; then
  [ "$(uname -s)" = "Darwin" ] || stop "questa app si assembla solo su un Mac."
  [ "$(uname -m)" = "arm64" ] || stop "serve un Mac con Apple Silicon."
fi
if [ -n "${PF_APPLICATIONS:-}" ]; then
  APPLICATIONS="$PF_APPLICATIONS"
elif [ -w /Applications ]; then
  APPLICATIONS="/Applications"
else
  APPLICATIONS="$HOME/Applications"
fi
TARGET="$APPLICATIONS/$NAME.app"

if pgrep -f "$NAME.app/Contents/MacOS/" >/dev/null 2>&1; then
  stop "$NAME è aperta. Chiudila e rilancia lo stesso comando."
fi
if [ -e "$TARGET" ] && ! grep -q "$BUNDLE_ID" "$TARGET/Contents/Info.plist" 2>/dev/null; then
  stop "in $APPLICATIONS c'è già un'altra app che si chiama $NAME. Non la tocco."
fi

if [ "${PF_SKIP_FRONTEND_BUILD:-}" != "1" ]; then
  command -v npm >/dev/null 2>&1 || stop "per compilare l'interfaccia serve npm."
  say "Compilo l'interfaccia"
  [ -d "$SOURCE/frontend/node_modules" ] || (cd "$SOURCE/frontend" && npm ci --no-audit --no-fund)
  (cd "$SOURCE/frontend" && VITE_API_BASE_URL="" npm run build >/dev/null)
fi
[ -f "$SOURCE/frontend/dist/index.html" ] || stop "manca l'interfaccia compilata."

WORK="$(mktemp -d)"
trap 'rm -rf "$WORK"' EXIT
APP="$WORK/$NAME.app"
RESOURCES="$APP/Contents/Resources"
mkdir -p "$APP/Contents/MacOS" "$RESOURCES/app/frontend" "$RESOURCES/app/mac_app"

say "Scarico il motore Python (circa 23 MB)"
curl -fL --retry 3 --silent --show-error -o "$WORK/python.tar.gz" "$PYTHON_URL" || stop "non riesco a scaricare Python. Controlla la connessione."
if command -v shasum >/dev/null 2>&1; then
  FOUND="$(shasum -a 256 "$WORK/python.tar.gz" | cut -d' ' -f1)"
else
  FOUND="$(sha256sum "$WORK/python.tar.gz" | cut -d' ' -f1)"
fi
[ "$FOUND" = "$PYTHON_SHA256" ] || stop "il file di Python scaricato non è quello atteso."
tar -xzf "$WORK/python.tar.gz" -C "$RESOURCES"
PYTHON_HOME="$RESOURCES/python"

say "Installo i componenti (un paio di minuti)"
"$PYTHON_HOME/bin/python3.12" -I -m pip install --quiet --disable-pip-version-check --no-warn-script-location \
  --no-cache-dir --require-hashes -r "$LOCK" || stop "non riesco a installare i componenti."

say "Assemblo l'app"
cp -R "$SOURCE/src" "$SOURCE/db" "$SOURCE/analytics.py" "$RESOURCES/app/"
mkdir -p "$RESOURCES/app/config"
cp "$SOURCE"/config/*.json "$RESOURCES/app/config/"
cp -R "$SOURCE/frontend/dist" "$RESOURCES/app/frontend/dist"
cp "$SOURCE/mac_app/desktop.py" "$SOURCE/mac_app/migrate.py" "$RESOURCES/app/mac_app/"
cp "$SOURCE/mac_app/AppIcon.icns" "$RESOURCES/AppIcon.icns"
cp "$SOURCE/mac_app/Info.plist" "$APP/Contents/Info.plist"
cp "$PYTHON_HOME/bin/python3.12" "$APP/Contents/MacOS/PersonalFinanceEngine"
if ! cc -O2 -o "$APP/Contents/MacOS/PersonalFinance" "$SOURCE/mac_app/launcher.c" 2>"$WORK/cc.log"; then
  cat "$WORK/cc.log" >&2
  stop "non riesco a compilare il lanciatore. Servono gli strumenti di sviluppo Apple: xcode-select --install"
fi
# Parti di Python che all'app non servono.
LIB="$PYTHON_HOME/lib/python3.12"
rm -rf "$LIB/test" "$LIB/idlelib" "$LIB/tkinter" "$LIB/turtledemo" "$LIB/ensurepip" "$LIB/site-packages/pip" \
  "$PYTHON_HOME/bin" "$PYTHON_HOME/include" "$PYTHON_HOME/share"
find "$RESOURCES/app" -name __pycache__ -type d -prune -exec rm -rf {} +
ENGINE=(env -u PYTHONPATH PYTHONHOME="$PYTHON_HOME" PYTHONNOUSERSITE=1 "$APP/Contents/MacOS/PersonalFinanceEngine")
"${ENGINE[@]}" -m compileall -q --invalidation-mode unchecked-hash "$RESOURCES/app" "$LIB" >/dev/null 2>&1 || true
if command -v codesign >/dev/null 2>&1; then
  codesign --force --sign - "$APP/Contents/MacOS/PersonalFinanceEngine" 2>/dev/null || true
  codesign --force --sign - "$APP" 2>/dev/null || true
fi

say "Provo ad avviarla con dati vuoti"
PERSONAL_FINANCE_DATA_DIR="$WORK/prova" "$APP/Contents/MacOS/PersonalFinance" --check >"$WORK/check.log" 2>&1 \
  || { tail -30 "$WORK/check.log" >&2; stop "l'app non supera la prova di avvio. Non ho installato nulla."; }

say "Copio i dati"
"${ENGINE[@]}" "$RESOURCES/app/mac_app/migrate.py" "$PROJECT_DB" "$PROJECT_CONFIG" "$DATA_DIR"

say "La metto in $APPLICATIONS"
mkdir -p "$APPLICATIONS"
[ -e "$TARGET" ] && mv "$TARGET" "$WORK/versione-precedente.app"
if ! mv "$APP" "$TARGET"; then
  [ -e "$WORK/versione-precedente.app" ] && mv "$WORK/versione-precedente.app" "$TARGET"
  stop "non riesco a scrivere in $APPLICATIONS."
fi
touch "$TARGET"
printf '\nPronta: %s\n' "$TARGET"
