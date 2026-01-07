from flask import Flask, request, jsonify, send_from_directory
from flask_cors import CORS
import os, threading

from openai import OpenAI

# ===== VOICE / SYSTEM CONTROL =====
import speech_recognition as sr
import pyttsx3
import screen_brightness_control as sbc
from pycaw.pycaw import AudioUtilities, IAudioEndpointVolume
from ctypes import cast, POINTER
from comtypes import CLSCTX_ALL

# ================== APP ==================
app = Flask(__name__)
CORS(app)

# ================== OPENROUTER (FIXED) ==================
# 🔑 Direct API key assignment (no os.getenv)
OPENROUTER_API_KEY = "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"

# ✅ FIXED: No trailing spaces in base_url
client = OpenAI(
    api_key=OPENROUTER_API_KEY,
    base_url="https://openrouter.ai/api/v1"
)

# ================== TTS ==================
engine = pyttsx3.init()
engine.setProperty("rate", 170)

tts_lock = threading.Lock()
STOP_MODE = False  # 🔴 STOP FLAG

def speak(text):
    global STOP_MODE
    if STOP_MODE:
        return
    with tts_lock:
        engine.say(text)
        engine.runAndWait()

# ================== VOLUME CONTROL ==================
try:
    devices = AudioUtilities.GetSpeakers()
    interface = devices.Activate(IAudioEndpointVolume._iid_, CLSCTX_ALL, None)
    volume = cast(interface, POINTER(IAudioEndpointVolume))
except Exception as e:
    print("⚠️ Volume control not available:", e)
    volume = None

def volume_up():
    if volume: volume.SetMasterVolumeLevelScalar(0.9, None); speak("Volume increased")

def volume_down():
    if volume: volume.SetMasterVolumeLevelScalar(0.3, None); speak("Volume decreased")

def volume_mute():
    if volume: volume.SetMute(1, None); speak("Volume muted")

# ================== BRIGHTNESS CONTROL ==================
def brightness_up():
    try:
        sbc.set_brightness(90)
        speak("Brightness increased")
    except Exception as e:
        speak("Brightness control not available")

def brightness_down():
    try:
        sbc.set_brightness(30)
        speak("Brightness decreased")
    except Exception as e:
        speak("Brightness control not available")

# ================== APP LAUNCHER ==================
APPS = {
    "chrome": r"C:\Program Files\Google\Chrome\Application\chrome.exe",
    "notepad": "notepad.exe",
    "calculator": "calc.exe",
    "vs code": os.path.expandvars(r"C:\Users\%USERNAME%\AppData\Local\Programs\Microsoft VS Code\Code.exe")
}

def open_app(name):
    app_path = APPS.get(name.lower())
    if app_path and os.path.exists(app_path if not app_path.startswith("notepad") else ""):
        os.startfile(app_path)
        speak(f"Opening {name}")
    else:
        speak("Application not found")

# ================== SYSTEM COMMANDS ==================
def lock_pc():
    os.system("rundll32.exe user32.dll,LockWorkStation")
    speak("Screen locked")

def shutdown_pc():
    speak("Shutting down system in 5 seconds")
    os.system("shutdown /s /t 5")

def restart_pc():
    speak("Restarting system in 5 seconds")
    os.system("shutdown /r /t 5")

# ================== AI REPLY (NON-BLOCKING) ==================
def ai_reply(text):
    def run():
        try:
            response = client.chat.completions.create(
                model="meta-llama/llama-3.1-8b-instruct",  # ✅ Valid OpenRouter model
                messages=[
                    {"role": "system", "content": "You are ZORO, a helpful futuristic assistant. Reply short, in simple Hinglish/English mix."},
                    {"role": "user", "content": text}
                ]
            )
            answer = response.choices[0].message.content.strip()
            speak(answer)
        except Exception as e:
            print("AI Error:", str(e))
            speak("AI service temporarily unavailable")

    threading.Thread(target=run, daemon=True).start()

# ================== VOICE COMMANDS ==================
WAKE_WORDS = ["zoro", "hey zoro", "wake up", "start", "hello zoro"]
STOP_WORDS = ["stop", "chup", "silent", "sleep", "band karo"]

recognizer = sr.Recognizer()
mic = sr.Microphone()

def process_voice_command(cmd):
    global STOP_MODE
    c = cmd.lower()

    # 🔴 STOP
    if any(w in c for w in STOP_WORDS):
        STOP_MODE = True
        speak("Okay, going silent. Say 'wake up' to reactivate.")
        return

    # 🟢 WAKE
    if any(w in c for w in WAKE_WORDS):
        STOP_MODE = False
        speak("Yes, I'm listening. What can I do for you?")
        return

    if STOP_MODE:
        return

    # 🔊 VOLUME
    if "volume up" in c:
        volume_up()
    elif "volume down" in c:
        volume_down()
    elif "mute" in c:
        volume_mute()
    # 💡 BRIGHTNESS
    elif "brightness up" in c:
        brightness_up()
    elif "brightness down" in c:
        brightness_down()
    # 🖥️ APPS
    elif c.startswith("open "):
        app_name = c.replace("open ", "").strip()
        open_app(app_name)
    # 🔒 SYSTEM
    elif "lock" in c:
        lock_pc()
    elif "shutdown" in c:
        shutdown_pc()
    elif "restart" in c:
        restart_pc()
    # 🤖 AI
    else:
        ai_reply(cmd)

# ================== BACKGROUND LISTENER ==================
def wake_listener():
    speak("Zoro is now active in the background.")
    while True:
        try:
            with mic as source:
                recognizer.adjust_for_ambient_noise(source, duration=0.5)
                print("Listening... (say 'zoro' to wake)")
                audio = recognizer.listen(source, timeout=5, phrase_time_limit=5)

            text = recognizer.recognize_google(audio).lower()
            print("Heard:", text)
            process_voice_command(text)

        except sr.WaitTimeoutError:
            continue
        except Exception as e:
            pass  # Silent on mic errors

# Start background thread
threading.Thread(target=wake_listener, daemon=True).start()

# ================== FLASK ROUTES ==================
@app.route("/")
def home():
    return send_from_directory(".", "index.html")

@app.route("/ask", methods=["POST"])
def ask():
    q = request.json.get("question", "")
    ai_reply(q)
    return jsonify({"status": "processing"})

# ================== RUN ==================
if __name__ == "__main__":
    print("🚀 Zoro AI Assistant Starting...")
    print("📍 Open http://localhost:5000 in your browser")
    app.run(host="0.0.0.0", port=5000, debug=False)