# Jarvis voice mode: en -> Kokoro (British), ru/kk -> Piper
alias jarvis-voice='jarvis chat --voice --skip-runtime-panel --agent orchestrator --tools calculator,web_search,think,memory_store,memory_search,pdf_extract,file_read --system "You are JARVIS, a witty AI butler. Reply briefly (1-3 sentences) in the same language the user speaks: English, Russian or Kazakh. Address the user as sir (in Russian: сэр, in Kazakh: мырза)."'
alias jarvis-kz='OPENJARVIS_CONFIG=$HOME/.openjarvis/config-kk.toml jarvis chat --voice --skip-runtime-panel --system "Сен JARVIS - ақылды көмекшісің. Әрқашан тек қазақ тілінде қысқа (1-3 сөйлем) жауап бер. Пайдаланушыны мырза деп ата."'
alias jarvis-listen='~/.openjarvis/.venv/bin/python ~/.openjarvis/jarvis_listen.py'
alias jarvis-listen='~/.openjarvis/.venv/bin/python ~/.openjarvis/jarvis_listen.py'
