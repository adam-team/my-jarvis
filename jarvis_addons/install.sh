#!/usr/bin/env bash
# Adds trilingual voice (EN/RU/KK) + "Hey Jarvis" hands-free mode on top of an
# existing OpenJarvis install (https://github.com/open-jarvis/OpenJarvis).
set -euo pipefail

HERE="$(cd "$(dirname "$0")" && pwd)"
OJ="${OPENJARVIS_HOME:-$HOME/.openjarvis}"
PY="$OJ/.venv/bin/python"
SRC="$OJ/src"
export PATH="$HOME/.local/bin:$PATH"

[[ -x "$PY" && -d "$SRC/.git" ]] || {
  echo "OpenJarvis not found in $OJ. Install it first:"
  echo "  curl -fsSL https://open-jarvis.github.io/OpenJarvis/install.sh | bash"
  exit 1
}

echo "[1/5] Python packages (speech, voice, Piper, openWakeWord)…"
(cd "$SRC" && uv pip install --python "$PY" -e '.[speech,voice]' piper-tts openwakeword \
  "en_core_web_sm @ https://github.com/explosion/spacy-models/releases/download/en_core_web_sm-3.8.0/en_core_web_sm-3.8.0-py3-none-any.whl")

echo "[2/5] Piper TTS backend…"
cp "$HERE/openjarvis_patch/speech/piper_tts.py" "$SRC/src/openjarvis/speech/"
if ! grep -q '"piper_tts"' "$SRC/src/openjarvis/speech/__init__.py"; then
  (cd "$SRC" && git apply "$HERE/openjarvis_patch/speech_init.patch")
fi

echo "[3/5] Voices (Russian, Kazakh) and wake word model…"
mkdir -p "$OJ/voices/piper"
(cd "$OJ/voices/piper" && "$PY" -m piper.download_voices \
  ru_RU-dmitri-medium ru_RU-irina-medium kk_KZ-issai-high)
"$PY" -c "from openwakeword.utils import download_models; download_models(model_names=['hey_jarvis'])"

echo "[4/5] Config…"
cp "$HERE/jarvis_listen.py" "$OJ/"
if ! grep -q '^\[speech\]' "$OJ/config.toml"; then
  { echo; cat "$HERE/config/speech.toml"; } >> "$OJ/config.toml"
fi
cp "$OJ/config.toml" "$OJ/config-kk.toml"
sed -i '' 's/^language = .*/language = "kk"/' "$OJ/config-kk.toml"

echo "[5/5] Shell commands…"
if ! grep -q "jarvis-listen" "$HOME/.zshrc" 2>/dev/null; then
  { echo; cat "$HERE/config/aliases.zsh"; } >> "$HOME/.zshrc"
fi

echo
echo "Done. Open a new terminal and run:  jarvis-listen   (then say \"Hey Jarvis\")"
