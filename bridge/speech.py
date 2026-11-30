"""Local speech output for the demo on Windows."""
import subprocess
import sys

_POWERSHELL = (
    "$ErrorActionPreference = 'Stop'; "
    "[Console]::InputEncoding = [Text.Encoding]::UTF8; "
    "Add-Type -AssemblyName System.Speech; "
    "$voice = New-Object System.Speech.Synthesis.SpeechSynthesizer; "
    "$voice.Rate = 2; "
    "try { $voice.Speak([Console]::In.ReadToEnd()) } finally { $voice.Dispose() }"
)


def speak(text):
    if sys.platform != "win32":
        return False
    try:
        subprocess.run(
            ["powershell.exe", "-NoProfile", "-NonInteractive", "-Command", _POWERSHELL],
            input=text.encode("utf-8"), capture_output=True, check=True, timeout=40,
            creationflags=subprocess.CREATE_NO_WINDOW,
        )
    except (OSError, subprocess.SubprocessError):
        return False
    return True
