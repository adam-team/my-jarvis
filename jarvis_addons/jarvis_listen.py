"""Hands-free Jarvis: always listening for "Hey Jarvis", then does the task.

Run:  jarvis-listen         (alias in ~/.zshrc)
Stop: Ctrl-C, or say "Hey Jarvis ... stop listening" / "... хватит слушать".

Flow: wake word (openWakeWord, local) -> beep -> record until silence ->
Whisper STT -> OpenJarvis orchestrator agent with tools -> spoken reply
(Kokoro for English, Piper for Russian/Kazakh). Nothing leaves the Mac except
web searches the agent decides to make.
"""

from __future__ import annotations

import io
import os
import queue
import re
import subprocess
import sys
import time
import warnings

warnings.filterwarnings("ignore")
os.environ.setdefault("TOKENIZERS_PARALLELISM", "false")
os.environ.setdefault("HF_HUB_VERBOSITY", "error")

import numpy as np
import sounddevice as sd
import soundfile as sf
from rich.console import Console

from openjarvis.cli._voice_chat import VoiceSession, speak
from openjarvis.core.config import load_config
from openjarvis.sdk import Jarvis
from openjarvis.speech.piper_tts import detect_language

RATE = 16000
FRAME = 1280                 # 80 ms, what openWakeWord expects
WAKE_THRESHOLD = float(os.environ.get("JARVIS_WAKE_THRESHOLD", "0.5"))
SILENCE_RMS = 500            # same threshold as OpenJarvis voice_io
SILENCE_SEC = 1.5            # pause that ends a command
START_TIMEOUT_SEC = 6.0      # give up if nothing is said after the beep
MAX_CMD_SEC = 30.0
BEEP_SEC = 0.4               # wait for the beep to finish before recording
MIN_LOUD_FRAMES = 3          # 3 x 80 ms loud frames in a row = speech started
TOOLS = [
    "calculator", "web_search", "think",
    "pdf_extract", "file_read",
]
# Persona is written in the user's language: the small model answers in the
# language of its instructions, not of the question.
PERSONAS = {
    "en": (
        "You are JARVIS, a witty, helpful AI butler on the user's Mac. Reply briefly "
        "(1-3 sentences) in English and address the user as sir. Use tools (web search, "
        "calculator, files) only when the task really needs them; for small talk just answer.",
        "Answer in English.",
    ),
    "ru": (
        "Ты — ДЖАРВИС, остроумный и полезный ИИ-дворецкий на Mac пользователя. Отвечай "
        "коротко (1-3 предложения) и только на русском языке, обращайся к пользователю «сэр». "
        "Используй инструменты (поиск в интернете, калькулятор, файлы) только когда задача "
        "действительно этого требует; на обычный разговор просто отвечай.",
        "Ответь только на русском языке.",
    ),
    "kk": (
        "Сен — ДЖАРВИС, пайдаланушының Mac компьютеріндегі ақылды әрі көмекші ИИ-қызметшісің. "
        "Тек қазақ тілінде қысқа (1-3 сөйлем) жауап бер, пайдаланушыны «мырза» деп ата. "
        "Құралдарды (интернеттен іздеу, калькулятор, файлдар) тек қажет болғанда қолдан.",
        "Тек қазақ тілінде жауап бер.",
    ),
}
STOP_PHRASES = re.compile(
    r"stop listening|go to sleep|хватит слушать|перестань слушать|стоп слушать",
    re.I,
)

console = Console()


def beep(kind: str = "wake") -> None:
    sound = "Tink" if kind == "wake" else "Pop"
    subprocess.Popen(
        ["afplay", f"/System/Library/Sounds/{sound}.aiff"],
        stdout=subprocess.DEVNULL, stderr=subprocess.DEVNULL,
    )


def rms(frame: np.ndarray) -> float:
    return float(np.sqrt(np.mean(frame.astype(np.float32) ** 2))) if frame.size else 0.0


def main() -> None:
    console.print("[bold cyan]J.A.R.V.I.S. — hands-free mode[/bold cyan]")
    console.print("[dim]Loading wake word, speech and agent models…[/dim]")

    from openwakeword.model import Model

    wake = Model(wakeword_models=["hey_jarvis"], inference_framework="onnx")
    config = load_config()
    voice = VoiceSession(config)
    stt = voice.get_stt_backend()
    if stt is None:
        console.print("[red]No speech-to-text backend. Install OpenJarvis[speech].[/red]")
        sys.exit(1)
    voice.warm_up()
    jarvis = Jarvis(config=config)
    history: list[tuple[str, str]] = []

    frames: "queue.Queue[np.ndarray]" = queue.Queue()

    def on_audio(indata, _frames, _time, status) -> None:  # noqa: ANN001
        frames.put(indata[:, 0].copy())

    def flush() -> None:
        while not frames.empty():
            frames.get_nowait()
        wake.reset()

    def record_command() -> np.ndarray:
        chunks: list[np.ndarray] = []
        # Let the beep finish and drop its echo: the mic hears the speakers,
        # and a beep counted as "speech" used to end the recording before the
        # user even started talking.
        time.sleep(BEEP_SEC)
        flush()
        start_idx = -1
        loud_run = 0
        silent_for = 0.0
        t0 = time.time()
        while True:
            f = frames.get()
            chunks.append(f)
            dur = len(f) / RATE
            if rms(f) >= SILENCE_RMS:
                loud_run += 1
                silent_for = 0.0
                # Real speech = several loud frames in a row, not one click.
                if start_idx < 0 and loud_run >= MIN_LOUD_FRAMES:
                    start_idx = max(len(chunks) - loud_run - 3, 0)
            else:
                loud_run = 0
                silent_for += dur
            elapsed = time.time() - t0
            if start_idx < 0 and elapsed > START_TIMEOUT_SEC:
                return np.zeros(0, dtype=np.int16)
            if start_idx >= 0 and silent_for >= SILENCE_SEC:
                break
            if elapsed > MAX_CMD_SEC:
                break
        return np.concatenate(chunks[max(start_idx, 0):])

    def listen_for_command() -> str:
        """Record + transcribe; ask once more if nothing usable was heard."""
        for attempt in range(2):
            if attempt:
                console.print("[yellow]Didn't catch that — say it again…[/yellow]")
                beep("wake")
            audio = record_command()
            if audio.size == 0:
                continue
            beep("done")
            console.print("[dim]Transcribing…[/dim]")
            text = transcribe(audio)
            if len(re.sub(r"\W", "", text)) >= 2:
                return text
        return ""

    def transcribe(audio: np.ndarray) -> str:
        buf = io.BytesIO()
        sf.write(buf, audio, RATE, format="WAV", subtype="PCM_16")
        res = stt.transcribe(buf.getvalue(), format="wav", language=voice.get_stt_language())
        return (res.text or "").strip()

    def think(command: str) -> str:
        persona, reminder = PERSONAS[detect_language(command)]
        recent = "\n".join(f"User: {u}\nJARVIS: {a}" for u, a in history[-3:])
        prompt = f"{persona}\n\n" + (f"Recent conversation:\n{recent}\n\n" if recent else "")
        prompt += f"User: {command}\n\n({reminder})"
        return jarvis.ask(prompt, agent="orchestrator", tools=TOOLS).strip()

    with sd.InputStream(samplerate=RATE, channels=1, dtype="int16",
                        blocksize=FRAME, callback=on_audio):
        console.print(
            "[green]Ready.[/green] Say [bold]“Hey Jarvis”[/bold], wait for the beep, "
            "then give the task. Ctrl-C to quit.\n"
        )
        while True:
            frame = frames.get()
            score = wake.predict(frame).get("hey_jarvis", 0.0)
            if score < WAKE_THRESHOLD:
                continue

            beep("wake")
            console.print(f"[cyan]● Listening…[/cyan] [dim](wake {score:.2f})[/dim]")
            command = listen_for_command()
            if not command:
                console.print("[dim]Nothing heard. Standby — say “Hey Jarvis”.[/dim]\n")
                flush()
                continue
            console.print(f"[bold]You:[/bold] {command}")

            if STOP_PHRASES.search(command):
                speak("Very well, sir. Going offline.", console, voice)
                break

            console.print("[dim]Thinking…[/dim]")
            try:
                answer = think(command)
            except Exception as exc:  # keep listening even if one task fails
                answer = f"Sorry sir, something went wrong: {exc}"
            console.print(f"[bold magenta]JARVIS:[/bold magenta] {answer}\n")
            history.append((command, answer))
            speak(answer, console, voice)

            # Ignore whatever the mic picked up while Jarvis was talking.
            flush()
            console.print("[dim]Standby — say “Hey Jarvis”.[/dim]")

    jarvis.close()


if __name__ == "__main__":
    try:
        main()
    except KeyboardInterrupt:
        console.print("\n[dim]Jarvis offline.[/dim]")
