import base64
import subprocess
import winsound
from collections import deque

import numpy as np
import speech_recognition as sr
import sounddevice as sd
from rapidfuzz import process, fuzz

# ---------- Settings ----------
MIC_DEVICE = None        # set to your mic's number if needed
SPEECH_LEVEL = 1500      # volume that counts as "you are speaking"
MAX_SECONDS = 8          # stop recording after this long

# ---------- Product database ----------
PRODUCTS = {
    "maggi":   {"aisle": 3, "shelf": "B", "section": "Instant food"},
    "milk":    {"aisle": 1, "shelf": "A", "section": "Dairy"},
    "biscuit": {"aisle": 4, "shelf": "C", "section": "Snacks"},
}
ALIASES = {
    "maggie": "maggi", "magi": "maggi", "maggy": "maggi", "noodles": "maggi",
    "biscuits": "biscuit", "cookies": "biscuit",
}

# ---------- Text to speech (Windows built-in voice) ----------
def speak(text):
    print("Bot:", text)
    safe = text.replace("'", "")
    script = ("Add-Type -AssemblyName System.Speech; "
              "(New-Object System.Speech.Synthesis.SpeechSynthesizer)"
              f".Speak('{safe}')")
    encoded = base64.b64encode(script.encode("utf-16-le")).decode()
    try:
        subprocess.run(
            ["powershell", "-NoProfile", "-EncodedCommand", encoded],
            stdin=subprocess.DEVNULL,
            stdout=subprocess.DEVNULL,
            stderr=subprocess.DEVNULL,
        )
    except OSError as err:
        print("(Speech unavailable:", err, ")")

# ---------- Speech to text ----------
def listen():
    dev = MIC_DEVICE if MIC_DEVICE is not None else sd.default.device[0]
    fs = int(sd.query_devices(dev)["default_samplerate"])
    chunk = int(0.1 * fs)
    pre = deque(maxlen=3)
    frames, started, silent = [], False, 0

    print("\n>>> Listening... speak now")
    try:
        winsound.Beep(1000, 200)
    except Exception:
        pass

    try:
        with sd.InputStream(samplerate=fs, channels=1,
                            dtype="int16", device=dev) as stream:
            for i in range(MAX_SECONDS * 10 + 50):
                data, _ = stream.read(chunk)
                level = int(np.abs(data).max())
                if level > SPEECH_LEVEL:
                    if not started:
                        started = True
                        frames.extend(pre)
                    silent = 0
                elif started:
                    silent += 1
                if started:
                    frames.append(data)
                    if silent >= 10 or len(frames) >= MAX_SECONDS * 10:
                        break
                else:
                    pre.append(data)
                    if i >= 100:
                        break
    except Exception as e:
        print("Microphone error:", e)
        return ""

    if not frames:
        print("Did not hear anything.")
        return ""

    rec = np.concatenate(frames)
    print("Volume level:", int(np.abs(rec).max()), "| Recognizing...")

    r = sr.Recognizer()
    r.operation_timeout = 10
    audio = sr.AudioData(rec.tobytes(), fs, 2)
    try:
        return r.recognize_google(audio).lower()
    except sr.UnknownValueError:
        print("Could not understand the audio.")
        return ""
    except sr.RequestError as e:
        print("Google speech service error (check internet):", e)
        return ""

# ---------- Find the product in the sentence ----------
def find_product(text):
    words = text.split()
    for w in words:
        w = ALIASES.get(w, w)
        if w in PRODUCTS:
            return w
    names = list(PRODUCTS) + list(ALIASES)
    for w in words:
        if len(w) < 3:
            continue
        best = process.extractOne(w, names, scorer=fuzz.ratio, score_cutoff=75)
        if best:
            return ALIASES.get(best[0], best[0])
    return None

# ---------- Main loop ----------
def main():
    speak("Hello, ask me where any product is.")
    while True:
        text = listen()
        if not text:
            continue
        print("You:", text)

        if "stop" in text or "exit" in text or "quit" in text:
            speak("Goodbye")
            break

        item = find_product(text)
        if item:
            p = PRODUCTS[item]
            speak(f"{item} is in aisle {p['aisle']}, shelf {p['shelf']}, "
                  f"in the {p['section']} section.")
        else:
            speak("Sorry, I could not find that product.")

if __name__ == "__main__":
    main()
    