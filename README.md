# My Jarvis — OpenJarvis with Russian 🇷🇺 & Kazakh 🇰🇿 voice and “Hey Jarvis” hands-free mode

This repository is the full source code of
[OpenJarvis](https://github.com/open-jarvis/OpenJarvis) (Stanford Hazy Research &
Scaling Intelligence Lab, Apache-2.0), taken at upstream commit
[`049fae8`](https://github.com/open-jarvis/OpenJarvis/commit/049fae8e3cdbf4951e3516c20063d66ea40f1d6b),
plus my own additions. Everything runs locally on a Mac: no cloud LLM, no cloud speech.

The original OpenJarvis README is kept as [`README_OPENJARVIS.md`](README_OPENJARVIS.md).

## What I added

| Feature | Where |
|---|---|
| **Russian and Kazakh text-to-speech** via [Piper](https://github.com/OHF-Voice/piper1-gpl), picked automatically per sentence: Kazakh letters (ә ғ қ ң ө ұ ү һ і) → Kazakh voice, other Cyrillic → Russian voice, Latin → British English (Kokoro) | [`src/openjarvis/speech/piper_tts.py`](src/openjarvis/speech/piper_tts.py) (new), one line in [`src/openjarvis/speech/__init__.py`](src/openjarvis/speech/__init__.py) |
| **Hands-free mode**: always listens for **“Hey Jarvis”** ([openWakeWord](https://github.com/dscripka/openWakeWord)), records until silence, runs the tool-using agent, speaks the answer | [`jarvis_addons/jarvis_listen.py`](jarvis_addons/jarvis_listen.py) |
| **Answers in the language you speak** — the persona prompt is switched to EN/RU/KK, because small models reply in the prompt's language | `jarvis_addons/jarvis_listen.py` |
| **Beep-echo fix** — the wake beep is not mistaken for speech; asks again if nothing was heard | `jarvis_addons/jarvis_listen.py` |
| Voice config, shell commands, installer | [`jarvis_addons/`](jarvis_addons/) |

### Pipeline

```
mic ─► openWakeWord "hey_jarvis" ─► record until 1.5 s of silence ─► Whisper (faster-whisper small)
    ─► OpenJarvis orchestrator agent (qwen3.5:2b on Ollama; tools: web_search, calculator, file_read, pdf_extract)
    ─► TTS: Kokoro (EN, bm_george) / Piper (RU ru_RU-dmitri, KK kk_KZ-issai) ─► speakers
```

## Install (macOS, Apple Silicon)

```bash
# 1. OpenJarvis installer, pointed at this repository instead of upstream
export OPENJARVIS_REPO_URL=https://github.com/adam-team/my-jarvis.git
curl -fsSL https://open-jarvis.github.io/OpenJarvis/install.sh | bash

# 2. Voice add-ons: speech packages, Piper voices, wake word, config, shell commands
~/.openjarvis/src/jarvis_addons/install.sh

# 3. Open a new terminal
jarvis-listen        # say “Hey Jarvis”, wait for the beep, give the task
```

Other commands: `jarvis-voice` (press Enter to talk), `jarvis-kz` (Kazakh speech recognition forced).

The add-on installer also works on top of a normal upstream OpenJarvis install.

## Known limits

- qwen3.5:2b is small: answers can be wrong; Kazakh replies are weak.
- Whisper auto-detect confuses Kazakh with Azerbaijani, so `jarvis-kz` forces `language = "kk"`; recognition with the `small` model is still rough.
- Only read-only tools are enabled on purpose — spoken commands can be misheard.

---

## По-русски

Это полный исходный код OpenJarvis (Стэнфорд, лицензия Apache-2.0) плюс мои добавления:
русский и казахский голос через Piper с автовыбором языка, режим постоянного слушания
по слову «Hey Jarvis» и ответы на языке пользователя. Всё работает на Mac без облака.

## License

Apache-2.0, same as OpenJarvis — see [`LICENSE`](LICENSE). Files I changed carry a
`MODIFIED in my-jarvis` note. Piper voices, Kokoro, Whisper and openWakeWord models are
downloaded at install time and keep their own licenses.
