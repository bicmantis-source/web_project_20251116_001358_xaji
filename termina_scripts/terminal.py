#!/usr/bin/env python3
# -*- coding: utf-8 -*-
"""
Terminal AI completo con Mistral (llama-cpp-python 0.3.16).
Archivo integrado: terminal.py
Características incluidas:
 - Interfaz tipo terminal (Tkinter)
 - Chat (historial), /cmd, /code
 - TTS femenino (Sabina por defecto) + selector de voces
 - Panel derecho: esfera 3D + visualizador
 - /publicar -> crea repo en GitHub, sube archivos, activa GitHub Pages (si aplica)
 - Usa variable de entorno GITHUB_TOKEN para autenticación (no incluyo tokens aquí)
"""

import os
import sys
import math
import time
import threading
import subprocess
import tempfile
import json
import random
import re
import webbrowser
import shutil
import string
import requests
from datetime import datetime
import tkinter as tk
from tkinter import scrolledtext, messagebox, filedialog

# ---------------- CONFIG ----------------
# Ajusta esta ruta a la de tu modelo .gguf (si usas llamacpp local)
MODEL_PATH = r"C:/Users/jesus/Downloads/mistral-7b-instruct-v0.1.Q4_K_M (1).gguf"

LLAMA_CONFIG = {
    "model_path": MODEL_PATH,
    "n_ctx": 4096,
    "n_threads": 6
}

LLM_PARAMS = {
    "max_tokens": 512,
    "temperature": 0.2
}

EXEC_TIMEOUT = 12  # segundos para comandos / ejecución de código
VOICE_CONFIG_FILE = os.path.join(os.path.expanduser("~"), ".terminal_ai_voice_config.json")
GITHUB_API = "https://api.github.com"
GITHUB_TOKEN = os.getenv("GITHUB_TOKEN")

# Mensajes de salida de modo
EXIT_CODE_MSG = "Modo código desactivado. Regresando al chat."
EXIT_CMD_MSG = "Modo comandos desactivado. Volviendo al chat."

# PREINSTALLED VOICES: según lista que proporcionaste (display name, registry token)
PREINSTALLED_VOICES = [
    ("Microsoft Sabina Desktop - Spanish (Mexico)", "HKEY_LOCAL_MACHINE\\SOFTWARE\\Microsoft\\Speech\\Voices\\Tokens\\TTS_MS_ES-MX_SABINA_11.0"),
    ("Microsoft Zira Desktop - English (United States)", "HKEY_LOCAL_MACHINE\\SOFTWARE\\Microsoft\\Speech\\Voices\\Tokens\\TTS_MS_EN-US_ZIRA_11.0"),
    ("Microsoft Helena Desktop - Spanish (Spain)", "HKEY_LOCAL_MACHINE\\SOFTWARE\\Microsoft\\Speech\\Voices\\Tokens\\TTS_MS_ES-ES_HELENA_11.0"),
    ("Microsoft David Desktop - English (United States)", "HKEY_LOCAL_MACHINE\\SOFTWARE\\Microsoft\\Speech\\Voices\\Tokens\\TTS_MS_EN-US_DAVID_11.0"),
]

# ---------------- imports LLM y TTS ----------------
try:
    from llama_cpp import Llama
except Exception as e:
    Llama = None
    print("⚠️ llama-cpp-python no está disponible. Instálalo con: pip install llama-cpp-python")
    print("Error:", e)

try:
    import pyttsx3
except Exception:
    pyttsx3 = None
    print("⚠️ pyttsx3 no disponible. Instálalo con: pip install pyttsx3")

# ---------------- globals ----------------
llm = None
tts_engine = None
chosen_voice_id = None
speak_enabled = True  # true por defecto

# System prompt (CIRC)
SYSTEM_PROMPT_CIRC = (
    "Eres una ia llamada Mistral con la personalidad de agente táctico. "
    "Respondes de forma clara, concisa, profesional y analítica. No uses emojis. "
    "Prioriza instrucciones claras, evaluaciones tácticas y seguridad. "
    "Si el usuario pide código, devuélvelo en un bloque de código."
)

# ---------------- util ----------------
def timestamp():
    return datetime.now().strftime("%Y-%m-%d %H:%M:%S")

def save_voice_choice(voice_id):
    try:
        data = {"voice_id": voice_id}
        with open(VOICE_CONFIG_FILE, "w", encoding="utf-8") as f:
            json.dump(data, f)
    except Exception:
        pass

def load_voice_choice():
    try:
        if os.path.exists(VOICE_CONFIG_FILE):
            with open(VOICE_CONFIG_FILE, "r", encoding="utf-8") as f:
                data = json.load(f)
                return data.get("voice_id")
    except Exception:
        pass
    return None

# ---------------- inicializadores ----------------
def init_llm():
    global llm
    if Llama is None:
        return False, "llama_cpp no disponible"
    try:
        llm = Llama(**LLAMA_CONFIG)
        return True, "Modelo cargado"
    except Exception as e:
        return False, f"Error cargando modelo: {e}"

def init_tts(default_voice_id=None):
    """
    Inicializa pyttsx3 y establece la voz por defecto (si se encuentra).
    Devuelve (ok, mensaje).
    """
    global tts_engine, chosen_voice_id
    if pyttsx3 is None:
        return False, "pyttsx3 no disponible"

    try:
        tts_engine = pyttsx3.init()
        voices = tts_engine.getProperty("voices") or []
        applied = False
        applied_name = None

        # 1) If there's a saved preference, try that
        saved = load_voice_choice()
        if saved:
            for v in voices:
                if getattr(v, "id", "") == saved or getattr(v, "name", "") == saved:
                    try:
                        tts_engine.setProperty("voice", v.id)
                        chosen_voice_id = v.id
                        applied = True
                        applied_name = v.name
                        break
                    except Exception:
                        pass

        # 2) If default_voice_id was provided (from PREINSTALLED_VOICES), try to apply
        if not applied and default_voice_id:
            for v in voices:
                try:
                    if default_voice_id.lower() in getattr(v, "id", "").lower() or default_voice_id.lower() in getattr(v, "name", "").lower():
                        tts_engine.setProperty("voice", v.id)
                        chosen_voice_id = v.id
                        applied = True
                        applied_name = v.name
                        break
                except Exception:
                    pass

        # 3) heuristics female names
        if not applied:
            for v in voices:
                vn = getattr(v, "name", "").lower()
                vid = getattr(v, "id", "").lower()
                if any(k in vn for k in ("zira", "sabin", "sabina", "samantha", "helena", "aria", "ana")) or any(k in vid for k in ("zira", "sabina", "samantha", "helena", "aria")):
                    try:
                        tts_engine.setProperty("voice", v.id)
                        chosen_voice_id = v.id
                        applied = True
                        applied_name = v.name
                        break
                    except Exception:
                        pass

        # 4) fallback
        if not applied and voices:
            try:
                tts_engine.setProperty("voice", voices[0].id)
                chosen_voice_id = voices[0].id
                applied_name = voices[0].name
                applied = True
            except Exception:
                pass

        # Ajustes de rate/volume
        try:
            rate = tts_engine.getProperty("rate")
            tts_engine.setProperty("rate", max(120, int(rate * 0.95)))
            tts_engine.setProperty("volume", 1.0)
        except Exception:
            pass

        if chosen_voice_id:
            save_voice_choice(chosen_voice_id)

        return True, f"Voz inicializada: {applied_name if applied_name else 'default'}"
    except Exception as e:
        return False, f"TTS init error: {e}"

def speak_text_async(text):
    """Habla en un hilo, texto ya limpio (sin etiquetas)."""
    if not speak_enabled or tts_engine is None:
        return
    def _s():
        try:
            tts_engine.say(text)
            tts_engine.runAndWait()
        except Exception:
            pass
    threading.Thread(target=_s, daemon=True).start()

# ---------------- llama call ----------------
def call_llm_chat(messages):
    """
    Envía messages (lista dict role/content) usando llm.chat.
    Devuelve texto assistant.
    """
    if llm is None:
        return "[IA no inicializada. Verifica MODEL_PATH y llama_cpp.]"
    try:
        if hasattr(llm, "chat"):
            out = llm.chat(messages=messages, max_tokens=LLM_PARAMS["max_tokens"], temperature=LLM_PARAMS["temperature"])
            if isinstance(out, dict):
                choices = out.get("choices") or out.get("generations")
                if choices and isinstance(choices, list) and len(choices) > 0:
                    c = choices[0]
                    if isinstance(c, dict) and c.get("message"):
                        return c["message"].get("content", "").strip()
                    txt = c.get("text") or c.get("content")
                    if txt:
                        return txt.strip()
            if hasattr(out, "generations") and len(out.generations) > 0:
                g = out.generations[0]
                txt = getattr(g, "text", None) or getattr(g, "content", None)
                if txt:
                    return str(txt).strip()
            return str(out)[:4096]
        else:
            if callable(llm):
                prompt_combined = "\n".join([f"{m['role'].upper()}: {m['content']}" for m in messages])
                out = llm(prompt_combined, max_tokens=LLM_PARAMS["max_tokens"], temperature=LLM_PARAMS["temperature"])
                if isinstance(out, dict):
                    choices = out.get("choices") or out.get("generations")
                    if choices and len(choices) > 0:
                        c = choices[0]
                        txt = c.get("text") or c.get("content")
                        if txt:
                            return txt.strip()
                return str(out)
    except Exception as e:
        return f"[Error LLM: {e}]"

# ---------------- util code & extraction ----------------
def run_cmd(command: str) -> str:
    try:
        if os.name == "nt":
            proc = subprocess.run(["cmd", "/c", command], capture_output=True, text=True, timeout=EXEC_TIMEOUT)
        else:
            proc = subprocess.run(["/bin/bash", "-lc", command], capture_output=True, text=True, timeout=EXEC_TIMEOUT)
        out = proc.stdout or ""
        err = proc.stderr or ""
        if err:
            return out + "\n[ERR]\n" + err
        return out
    except subprocess.TimeoutExpired:
        return "[Error] Tiempo de ejecución agotado."
    except Exception as e:
        return f"[Error ejecutando comando: {e}]"

def execute_user_code(code_text: str) -> (str, str):
    try:
        fd, path = tempfile.mkstemp(suffix=".py", text=True)
        with os.fdopen(fd, "w", encoding="utf-8") as f:
            f.write(code_text)
        proc = subprocess.run([sys.executable, path], capture_output=True, text=True, timeout=EXEC_TIMEOUT)
        os.remove(path)
        return proc.stdout or "", proc.stderr or ""
    except subprocess.TimeoutExpired:
        return "", "[Error] Tiempo de ejecución agotado."
    except Exception as e:
        return "", f"[Error ejecutando código: {e}]"

def extract_code_block(text: str) -> tuple[str | None, str | None]:
    if not text or not text.strip():
        return None, None
    fences = re.findall(r"```(\w+)?\s*([\s\S]*?)```", text, flags=re.IGNORECASE)
    if fences:
        lang, code = fences[0]
        lang = (lang or "").lower().strip()
        code = code.strip("\n\r ")
        return (lang if lang else None, code)
    lowered = text.lower()
    html_pos = lowered.find("<!doctype")
    if html_pos == -1:
        html_pos = lowered.find("<html")
    lt_pos = lowered.find("<")
    py_pos = lowered.find("\ndef ")
    if py_pos == -1:
        py_pos = lowered.find("\nimport ")
    if py_pos == -1:
        py_pos = lowered.find("def ")
    js_pos = lowered.find("console.log")
    script_pos = lowered.find("<script")
    candidates = []
    if html_pos != -1:
        candidates.append(("html", html_pos))
    if lt_pos != -1 and (lt_pos < 100 or "<html" in lowered[:200]):
        candidates.append(("html", lt_pos))
    if py_pos != -1:
        candidates.append(("python", py_pos))
    if script_pos != -1 or js_pos != -1:
        candidates.append(("js", script_pos if script_pos != -1 else js_pos))
    if candidates:
        candidates.sort(key=lambda x: x[1])
        lang, pos = candidates[0]
        code = text[pos:].strip()
        return (lang, code)
    lines = text.strip().splitlines()
    if len(lines) >= 3:
        joined = "\n".join(lines[:20])
        if ("def " in joined) or ("import " in joined) or ("print(" in joined):
            return ("python", text.strip())
        if "<html" in joined or "<!doctype" in joined:
            return ("html", text.strip())
        if "console.log" in joined or "function(" in joined:
            return ("js", text.strip())
    return (None, None)

def clean_for_tts(text: str) -> str:
    if not text:
        return ""
    t = text.strip()
    if t.startswith("[") and "]" in t:
        closing = t.find("]")
        if closing < 40:
            t = t[closing+1:].strip()
    t = re.sub(r'^\s*(mistral|ia|assistant|asistente)\s*[:>\-\—]+\s*', '', t, flags=re.IGNORECASE)
    t = re.sub(r'^\s*(mistral|ia|assistant|asistente)\s+', '', t, flags=re.IGNORECASE)
    return t.strip()

# ---------------- Utilidad para ignorar carpetas problemáticas ----------------
def ignore_git(dir, files):
    ignore_list = []
    if '.git' in files:
        ignore_list.append('.git')
    if '__pycache__' in files:
        ignore_list.append('__pycache__')
    return ignore_list


# ---------------- GitHub publishing utilities ----------------
def check_github_token():
    """
    Comprueba que GITHUB_TOKEN está configurado y válido.
    Devuelve (ok, mensaje, usuario)
    """
    token = GITHUB_TOKEN
    if not token:
        return False, "La variable de entorno GITHUB_TOKEN no está configurada.", None
    try:
        r = requests.get(f"{GITHUB_API}/user", headers={"Authorization": f"token {token}"}, timeout=10)
        if r.status_code != 200:
            return False, f"Token inválido o sin permisos: {r.text}", None
        user = r.json().get("login")
        return True, f"Token OK. Usuario: {user}", user
    except Exception as e:
        return False, f"Error verificando token: {e}", None


def generar_nombre_proyecto(tipo="web"):
    ahora = datetime.now().strftime("%Y%m%d_%H%M%S")
    alea = ''.join(random.choices(string.ascii_lowercase + string.digits, k=4))
    return f"{tipo}_project_{ahora}_{alea}"


def crear_repo_github(nombre_repo):
    token = GITHUB_TOKEN
    url = f"{GITHUB_API}/user/repos"
    payload = {"name": nombre_repo, "private": False, "auto_init": False}
    r = requests.post(url, json=payload, headers={"Authorization": f"token {token}"}, timeout=15)
    if r.status_code not in (200, 201):
        return False, f"Error creando repo: {r.status_code} {r.text}"
    return True, r.json()


def inicializar_git_y_push(ruta, nombre_repo, usuario):
    """
    Inicializa git en la carpeta, hace commit y push usando token en la URL remota.
    """
    token = GITHUB_TOKEN
    if not token:
        return False, "GITHUB_TOKEN no configurado."
    try:
        git_path = os.path.join(ruta, ".git")
        if os.path.exists(git_path):
            shutil.rmtree(git_path)

        subprocess.run(["git", "init"], cwd=ruta, check=True)
        subprocess.run(["git", "add", "."], cwd=ruta, check=True)
        subprocess.run(["git", "commit", "-m", "Initial commit"], cwd=ruta, check=True)

        remote_url = f"https://{token}:x-oauth-basic@github.com/{usuario}/{nombre_repo}.git"

        subprocess.run(["git", "remote", "add", "origin", remote_url], cwd=ruta, check=True)
        subprocess.run(["git", "branch", "-M", "main"], cwd=ruta, check=True)
        subprocess.run(["git", "push", "-u", "origin", "main"], cwd=ruta, check=True)

        return True, f"Archivos subidos a https://github.com/{usuario}/{nombre_repo}"

    except subprocess.CalledProcessError as e:
        return False, f"Error git: {e}"
    except Exception as e:
        return False, f"Error subiendo archivos: {e}"


def activar_github_pages(usuario, nombre_repo):
    token = GITHUB_TOKEN
    url = f"{GITHUB_API}/repos/{usuario}/{nombre_repo}/pages"
    payload = {"source": {"branch": "main", "path": "/"}}

    r = requests.post(url, json=payload, headers={"Authorization": f"token {token}"}, timeout=15)

    if r.status_code not in (200, 201):
        return False, f"No se pudo activar Pages: {r.status_code} {r.text}"

    return True, f"https://{usuario}.github.io/{nombre_repo}/"


def publicar_proyecto_local(path_dir, tipo="web"):
    """
    Alta nivel: crea repo, sube archivos y activa Pages si detecta index.html
    Devuelve (ok, mensaje)
    """
    ok, msg, usuario = check_github_token()
    if not ok:
        return False, msg

    if not os.path.isdir(path_dir):
        return False, f"La ruta no es un directorio válido: {path_dir}"

    # ---- Crear carpeta temporal limpia sin .git ----
    temp_dir = os.path.join(os.getcwd(), "_temp_publish")

    import stat

    def _force_remove_readonly(func, path, excinfo):
        # Forzar permisos y eliminar archivos bloqueados
        try:
            os.chmod(path, stat.S_IWRITE)
            func(path)
        except:
            pass

    if os.path.exists(temp_dir):
        shutil.rmtree(temp_dir, onerror=_force_remove_readonly)

    shutil.copytree(
        path_dir,
        temp_dir,
        dirs_exist_ok=True,
        ignore=ignore_git     # ← CORRECCIÓN QUE ELIMINA TU ERROR
    )

    nombre_repo = generar_nombre_proyecto(tipo)

    ok, data = crear_repo_github(nombre_repo)
    if not ok:
        return False, data

    ok, push_msg = inicializar_git_y_push(temp_dir, nombre_repo, usuario)
    if not ok:
        return False, push_msg

    # Si hay HTML, intentar activar Pages
    has_html = any(fn.lower().endswith(".html") for fn in os.listdir(path_dir))

    if tipo == "web" or has_html:
        ok_pages, pages_msg = activar_github_pages(usuario, nombre_repo)
        if ok_pages:
            return True, f"Repo creado: https://github.com/{usuario}/{nombre_repo}\nPages: {pages_msg}"
        else:
            return True, f"Repo creado: https://github.com/{usuario}/{nombre_repo}\nNo se activó Pages: {pages_msg}"

    return True, f"Repo creado: https://github.com/{usuario}/{nombre_repo}\n{push_msg}"

# ---------------- GUI APP ----------------
class TerminalAIApp:
    def __init__(self, root):
        self.root = root
        root.title("Terminal AI — CIRC")
        root.geometry("1180x720")
        root.minsize(1050, 620)

        # style
        self.bg_color = "#000000"
        self.fg_color = "#7CFC00"
        self.panel_border = "#1F1F1F"
        self.cmd_color = "#FFFF00"
        self.code_color = "#3AA0FF"
        self.user_color = "#B2FF66"
        self.ai_color = "#7CFC00"

        root.configure(bg=self.bg_color)

        # state
        self.mode = "normal"
        self.code_mode = False
        self.cmd_mode = False

        self.chat_history = [{"role": "system", "content": SYSTEM_PROMPT_CIRC}]
        self.lock = threading.Lock()

        # voice list (populate later)
        self.available_voices = []  # list of tuples (display_name, id)
        self.current_voice_display = tk.StringVar(value="(cargando voces...)")

        self._build_ui()
        self._bind_keys()

        threading.Thread(target=self._init_backends, daemon=True).start()

        self.earth_angle = 0.0
        self._start_animations()

    def _build_ui(self):
        main = tk.Frame(self.root, bg=self.bg_color)
        main.pack(fill=tk.BOTH, expand=True, padx=10, pady=10)

        # left chat
        left = tk.Frame(main, bg=self.bg_color, bd=2, relief=tk.SOLID)
        left.pack(side=tk.LEFT, fill=tk.BOTH, expand=True, padx=(0,10))

        head = tk.Label(left, text=" TERMINAL AI — CIRC ", bg=self.bg_color, fg=self.fg_color,
                        font=("Consolas", 14, "bold"), anchor="w")
        head.pack(fill=tk.X, padx=6, pady=(6,0))

        self.chat_display = scrolledtext.ScrolledText(left, wrap=tk.WORD, bg=self.bg_color, fg=self.fg_color,
                                                      font=("Consolas", 12), insertbackground=self.fg_color)
        self.chat_display.pack(fill=tk.BOTH, expand=True, padx=6, pady=6)
        self.chat_display.tag_config("user", foreground=self.user_color, font=("Consolas", 12, "bold"))
        self.chat_display.tag_config("ai", foreground=self.ai_color)
        self.chat_display.tag_config("time", foreground="#999999", font=("Consolas", 9))
        self.chat_display.tag_config("cmd", foreground=self.cmd_color)
        self.chat_display.tag_config("code", foreground=self.code_color)
        self.chat_display.configure(state=tk.DISABLED)

        # input
        bottom = tk.Frame(left, bg=self.bg_color)
        bottom.pack(fill=tk.X, padx=6, pady=(0,6))

        self.input_var = tk.StringVar()
        self.input_entry = tk.Entry(bottom, textvariable=self.input_var, font=("Consolas", 12),
                                    bg="#0A0A0A", fg=self.fg_color, insertbackground=self.fg_color)
        self.input_entry.pack(side=tk.LEFT, fill=tk.X, expand=True, ipady=6)
        self.input_entry.focus_set()

        send_btn = tk.Button(bottom, text="Enviar", command=self.on_send, bg="#111111", fg=self.fg_color, font=("Consolas", 11))
        send_btn.pack(side=tk.LEFT, padx=(6,0))

        self.mode_label = tk.Label(bottom, text="Modo: normal", fg=self.fg_color, bg=self.bg_color,
                                   font=("Consolas", 10, "italic"))
        self.mode_label.pack(side=tk.LEFT, padx=(8,0))

        # right decorativos
        right = tk.Frame(main, width=360, bg=self.bg_color, bd=2, relief=tk.SOLID)
        right.pack(side=tk.RIGHT, fill=tk.Y)

        right_head = tk.Label(right, text="Decorativos", bg=self.bg_color, fg=self.fg_color, font=("Consolas", 12, "bold"))
        right_head.pack(anchor="nw", padx=8, pady=(6,0))

        # Earth canvas
        self.earth_canvas = tk.Canvas(right, width=340, height=320, bg="#050505", bd=0, highlightthickness=0)
        self.earth_canvas.pack(padx=8, pady=(8,6))
        tk.Frame(right, height=1, bg=self.panel_border).pack(fill=tk.X, padx=8)

        # Visualizer
        vis_lbl = tk.Label(right, text="Visualizador de sonido", bg=self.bg_color, fg=self.fg_color, font=("Consolas", 10))
        vis_lbl.pack(anchor="nw", padx=8, pady=(6,0))
        self.vis_canvas = tk.Canvas(right, width=340, height=180, bg="#050505", bd=0, highlightthickness=0)
        self.vis_canvas.pack(padx=8, pady=8)

        # Voice controls
        tk.Label(right, text="Voz activa:", bg=self.bg_color, fg="#999999", font=("Consolas", 9)).pack(anchor="nw", padx=8, pady=(6,0))
        self.voice_label = tk.Label(right, textvariable=self.current_voice_display, bg=self.bg_color, fg=self.fg_color, font=("Consolas", 10))
        self.voice_label.pack(anchor="nw", padx=8, pady=(0,6))

        # Dropdown for voices
        self.voice_option_var = tk.StringVar()
        self.voice_option_menu = tk.OptionMenu(right, self.voice_option_var, ())
        self.voice_option_menu.config(bg="#0A0A0A", fg=self.fg_color, font=("Consolas", 10), width=30)
        self.voice_option_menu.pack(anchor="nw", padx=8, pady=(0,6))

        # Buttons: apply / install
        btn_frame = tk.Frame(right, bg=self.bg_color)
        btn_frame.pack(anchor="nw", padx=8, pady=(0,6))
        apply_btn = tk.Button(btn_frame, text="Aplicar voz", command=self._apply_selected_voice, bg="#111111", fg=self.fg_color, font=("Consolas", 10))
        apply_btn.pack(side=tk.LEFT, padx=(0,6))
        install_btn = tk.Button(btn_frame, text="Instalar voces", command=self._open_install_voices, bg="#111111", fg=self.fg_color, font=("Consolas", 10))
        install_btn.pack(side=tk.LEFT)

        tk.Label(right, text="Comandos: /cmd  /code  /salir  /publicar", bg=self.bg_color, fg="#999999", font=("Consolas", 9)).pack(side=tk.BOTTOM, pady=6)

        # menu
        menubar = tk.Menu(self.root)
        filemenu = tk.Menu(menubar, tearoff=0)
        filemenu.add_command(label="Guardar historial", command=self.save_history)
        filemenu.add_command(label="Limpiar chat", command=self.clear_chat)
        filemenu.add_separator()
        filemenu.add_command(label="Salir", command=self._on_close)
        menubar.add_cascade(label="Archivo", menu=filemenu)
        self.root.config(menu=menubar)

    def _bind_keys(self):
        self.input_entry.bind("<Return>", self._on_enter)
        self.root.protocol("WM_DELETE_WINDOW", self._on_close)

    def _on_enter(self, event=None):
        self.on_send()
        return "break"

    # Chat insert helpers
    def _insert_system(self, text):
        self.chat_display.configure(state=tk.NORMAL)
        self.chat_display.insert(tk.END, f"[SYSTEM {timestamp()}] {text}\n", ("time",))
        self.chat_display.see(tk.END)
        self.chat_display.configure(state=tk.DISABLED)

    def _insert_user(self, text, tag="user"):
        self.chat_display.configure(state=tk.NORMAL)
        self.chat_display.insert(tk.END, f"\n[USER {timestamp()}]\n", ("time",))
        self.chat_display.insert(tk.END, text + "\n", (tag,))
        self.chat_display.see(tk.END)
        self.chat_display.configure(state=tk.DISABLED)

    def _insert_ai(self, text, tag="ai"):
        self.chat_display.configure(state=tk.NORMAL)
        self.chat_display.insert(tk.END, f"\n[IA {timestamp()}]\n", ("time",))
        self.chat_display.insert(tk.END, text + "\n", (tag,))
        self.chat_display.see(tk.END)
        self.chat_display.configure(state=tk.DISABLED)

    # Main send handler
    def on_send(self):
        text = self.input_var.get().strip()
        if not text:
            return
        self.input_var.set("")

        # Mode commands
        if text.lower() == "/cmd":
            self.mode = "cmd"
            self.cmd_mode = True
            self.code_mode = False
            self.mode_label.config(text="Modo: CMD")
            self._insert_system("Modo CMD activado. Escribe comandos; /salir para volver.")
            return
        if text.lower() == "/code":
            self.mode = "code"
            self.code_mode = True
            self.cmd_mode = False
            self.mode_label.config(text="Modo: CODE")
            self._insert_system("Modo CODE activado. Todo lo que envíes será tratado como solicitud de código. /salir para volver.")
            return
        if text.lower() == "/salir":
            was_code = self.code_mode
            was_cmd = self.cmd_mode
            self.code_mode = False
            self.cmd_mode = False
            self.mode = "normal"
            self.mode_label.config(text="Modo: normal")
            self._insert_system("Modo normal activado.")
            # TTS only when exiting a mode (and only if voice available)
            if speak_enabled and tts_engine is not None:
                if was_code:
                    speak_text_async(clean_for_tts(EXIT_CODE_MSG))
                elif was_cmd:
                    speak_text_async(clean_for_tts(EXIT_CMD_MSG))
            return

        if text.lower() == "/publicar":
            # Publicar: preguntar carpeta o usar diálogo
            self._insert_system("Iniciando proceso de publicación. Elige la carpeta del proyecto.")
            threading.Thread(target=self._handle_publicar_thread, daemon=True).start()
            return

        if self.cmd_mode:
            self._insert_user(text)
            threading.Thread(target=self._exec_cmd_thread, args=(text,), daemon=True).start()
            return

        if self.code_mode:
            self._insert_user(text, tag="code")
            threading.Thread(target=self._handle_code_thread, args=(text,), daemon=True).start()
            return

        # Normal chat
        self._insert_user(text)
        threading.Thread(target=self._handle_chat_thread, args=(text,), daemon=True).start()

    def _exec_cmd_thread(self, command):
        self._insert_system("Ejecutando comando...")
        out = run_cmd(command)
        self.chat_display.configure(state=tk.NORMAL)
        self.chat_display.insert(tk.END, f"\n[CMD OUTPUT {timestamp()}]\n", ("time",))
        self.chat_display.insert(tk.END, out + "\n", ("cmd",))
        self.chat_display.see(tk.END)
        self.chat_display.configure(state=tk.DISABLED)

    def _handle_chat_thread(self, user_text):
        with self.lock:
            self.chat_history.append({"role": "user", "content": user_text})
            self._insert_system("Obteniendo respuesta de la IA...")
            resp = call_llm_chat(self.chat_history)
            # Insert exact response (keeps model labels) into chat
            self._insert_ai(resp, tag="ai")
            self.chat_history.append({"role": "assistant", "content": resp})

        # TTS: only in normal mode
        if speak_enabled and tts_engine is not None and not self.code_mode and not self.cmd_mode:
            to_speak = clean_for_tts(resp)
            if to_speak:
                speak_text_async(to_speak)

    def _handle_code_thread(self, user_text):
        with self.lock:
            prompt = f"Genera únicamente el código solicitado por el usuario. Instrucciones: {user_text}"
            self.chat_history.append({"role": "user", "content": prompt})
            self._insert_system("Generando código con la IA...")
            resp = call_llm_chat(self.chat_history)
            self._insert_ai(resp, tag="code")
            self.chat_history.append({"role": "assistant", "content": resp})

        lang, code = extract_code_block(resp)
        if not code:
            self._insert_system("No se detectó un bloque de código explícito.")
            save_any = messagebox.askyesno("Guardar respuesta", "No se detectó un bloque de código específico. ¿Deseas guardar la respuesta completa en un archivo de texto?")
            if save_any:
                path = filedialog.asksaveasfilename(defaultextension=".txt", filetypes=[("Text files","*.txt"),("All files","*.*")])
                if path:
                    try:
                        with open(path, "w", encoding="utf-8") as f:
                            f.write(resp)
                        self._insert_system(f"Respuesta guardada en: {path}")
                    except Exception as e:
                        messagebox.showerror("Error guardando", str(e))
            return

        lang = (lang or "").lower()
        ext_map = {
            "html": ".html", "htm": ".html",
            "python": ".py", "py": ".py",
            "javascript": ".js", "js": ".js",
            "css": ".css",
            "bash": ".sh", "sh": ".sh", "shell": ".sh",
            "batch": ".bat", "bat": ".bat",
            "json": ".json", "txt": ".txt"
        }
        ext = ext_map.get(lang, None)
        if ext is None:
            lowc = code.lower()
            if "<html" in lowc or "<!doctype" in lowc:
                ext = ".html"
            elif "def " in code or "import " in code or "print(" in code:
                ext = ".py"
            elif "console.log" in code or "function(" in code:
                ext = ".js"
            else:
                ext = ".txt"

        code_lines = code.splitlines()
        start_idx = 0
        for i, ln in enumerate(code_lines):
            ln_stripped = ln.strip()
            if not ln_stripped:
                continue
            if ln_stripped.startswith(("<!DOCTYPE", "<html", "<!doctype", "<", "def ", "import ", "print(", "function ", "//", "/*", "<script")):
                start_idx = i
                break
            if ln_stripped.startswith("<"):
                start_idx = i
                break
        cleaned_code = "\n".join(code_lines[start_idx:]).strip()
        if not cleaned_code:
            cleaned_code = code.strip()

        default_ext = ext
        save_it = messagebox.askyesno("Guardar código", f"Se detectó código como '{lang}' (extensión {default_ext}). ¿Deseas guardar el archivo?")
        saved_path = None
        if save_it:
            default_name = f"script_{datetime.now().strftime('%Y%m%d_%H%M%S')}{default_ext}"
            path = filedialog.asksaveasfilename(defaultextension=default_ext, initialfile=default_name,
                                                filetypes=[(f"{lang.upper()} files", f"*{default_ext}"), ("All files","*.*")])
            if path:
                try:
                    with open(path, "w", encoding="utf-8") as f:
                        f.write(cleaned_code)
                    saved_path = path
                    self._insert_system(f"Código guardado en: {path}")
                except Exception as e:
                    messagebox.showerror("Error guardando", str(e))

        if default_ext == ".py":
            run_it = messagebox.askyesno("Ejecutar código Python", "¿Deseas ejecutar el archivo Python ahora? (Se ejecutará en tu equipo)")
            if run_it:
                self._insert_system("Ejecutando el código Python generado...")
                stdout, stderr = execute_user_code(cleaned_code)
                if stdout:
                    self.chat_display.configure(state=tk.NORMAL)
                    self.chat_display.insert(tk.END, f"\n[CODE STDOUT {timestamp()}]\n", ("time",))
                    self.chat_display.insert(tk.END, stdout + "\n", ("ai",))
                    self.chat_display.see(tk.END)
                    self.chat_display.configure(state=tk.DISABLED)
                if stderr:
                    self.chat_display.configure(state=tk.NORMAL)
                    self.chat_display.insert(tk.END, f"\n[CODE STDERR {timestamp()}]\n", ("time",))
                    self.chat_display.insert(tk.END, stderr + "\n", ("cmd",))
                    self.chat_display.see(tk.END)
                    self.chat_display.configure(state=tk.DISABLED)
        else:
            if saved_path:
                if default_ext in (".html",):
                    prompt_open = messagebox.askyesno("Abrir archivo", "¿Deseas abrir el archivo HTML en tu navegador ahora?")
                    if prompt_open:
                        try:
                            webbrowser.open(saved_path)
                        except Exception:
                            pass
                elif default_ext in (".js", ".css", ".txt", ".json"):
                    prompt_open = messagebox.askyesno("Abrir archivo", "¿Deseas abrir el archivo guardado con el editor predeterminado ahora?")
                    if prompt_open:
                        try:
                            if os.name == "nt":
                                os.startfile(saved_path)
                            else:
                                subprocess.Popen(["xdg-open", saved_path])
                        except Exception:
                            pass

    # animations
    def _start_animations(self):
        self._animate_earth()
        self._animate_visualizer()

    def _animate_earth(self):
        c = self.earth_canvas
        c.delete("all")
        w = int(c["width"])
        h = int(c["height"])
        cx = w // 2
        cy = h // 2
        r = min(w, h) // 2 - 14
        c.create_oval(cx - r, cy - r, cx + r, cy + r, outline="#00A0FF", width=2)
        angle = self.earth_angle
        random.seed(42)
        blobs = [
            (20, (angle * 12 + 20) % 360, 0.9),
            (-10, (angle * 8 + 110) % 360, 0.8),
            (40, (angle * 6 + 200) % 360, 0.6),
            (-30, (angle * 10 + 300) % 360, 0.5)
        ]
        for i, (lat, lon, scale) in enumerate(blobs):
            theta = math.radians(lon)
            phi = math.radians(lat)
            x = cx + int((r * 0.62) * math.cos(phi) * math.cos(theta))
            y = cy + int((r * 0.62) * math.sin(phi))
            blob_r = int(r * 0.16 * scale)
            wob = int(6 * math.sin(math.radians(angle * 10 + i * 40)))
            c.create_oval(x - blob_r - wob, y - blob_r, x + blob_r - wob, y + blob_r, fill="#005500", outline="#003300")
        for i in range(0, 360, 12):
            theta = math.radians(i + angle * 2)
            ex = cx + int(r * math.cos(theta) * 0.98)
            ey = cy + int(r * 0.14 * math.sin(theta))
            c.create_oval(ex - 1, ey - 1, ex + 1, ey + 1, fill="#0077AA")
        self.earth_angle = (self.earth_angle + 1.2) % 360
        self.root.after(60, self._animate_earth)

    def _animate_visualizer(self):
        c = self.vis_canvas
        c.delete("all")
        w = int(c["width"])
        h = int(c["height"])
        n = 26
        bar_w = (w - 20) / n
        t = time.time()
        for i in range(n):
            amp = (math.sin(t * 2.0 + i * 0.42) + 1.5) / 2.5
            amp *= (0.5 + 0.5 * math.sin(t * 0.5 + i))
            amp += random.random() * 0.14
            amp = max(0.04, min(1.0, amp))
            bar_h = int(amp * (h - 20))
            x0 = 10 + i * bar_w
            y0 = h - 10
            x1 = x0 + bar_w * 0.78
            y1 = y0 - bar_h
            c.create_rectangle(x0, y1, x1, y0, outline="", fill="#00FF66")
        self.root.after(80, self._animate_visualizer)

    # voice UI handlers
    def _open_install_voices(self):
        try:
            if sys.platform.startswith("win"):
                try:
                    os.startfile("ms-settings:speech")
                except Exception:
                    subprocess.Popen(["start", "ms-settings:speech"], shell=True)
            else:
                messagebox.showinfo("Instalar voces", "Abrir configuración de voces solo está implementado para Windows.")
        except Exception as e:
            messagebox.showerror("Error", f"No se pudo abrir la configuración: {e}")

    def _populate_voices_menu(self):
        """Populate the OptionMenu with system voices and the PREINSTALLED_VOICES as names."""
        global tts_engine
        self.available_voices.clear()
        try:
            if tts_engine is None:
                try:
                    eng = pyttsx3.init()
                    voices = eng.getProperty("voices") or []
                    eng.stop()
                except Exception:
                    voices = []
            else:
                voices = tts_engine.getProperty("voices") or []

            for v in voices:
                display = getattr(v, "name", "") or getattr(v, "id", "")
                vid = getattr(v, "id", "")
                self.available_voices.append((display, vid))

            for name, token in PREINSTALLED_VOICES:
                if not any(name.lower() in d[0].lower() for d in self.available_voices):
                    self.available_voices.append((name, token))
        except Exception:
            for n, tok in PREINSTALLED_VOICES:
                self.available_voices.append((n, tok))

        menu = self.voice_option_menu["menu"]
        menu.delete(0, "end")
        for display, vid in self.available_voices:
            menu.add_command(label=display, command=lambda v=display: self.voice_option_var.set(v))

        current_voice = None
        try:
            if tts_engine is not None:
                vid = tts_engine.getProperty("voice")
                for d, v in self.available_voices:
                    if v == vid or (d.lower() in (getattr(tts_engine, "name", "") or "").lower()):
                        current_voice = d
                        break
                if current_voice is None:
                    current_voice = self.available_voices[0][0] if self.available_voices else "(sin voces)"
        except Exception:
            current_voice = self.available_voices[0][0] if self.available_voices else "(sin voces)"

        self.voice_option_var.set(current_voice)
        self.current_voice_display.set(current_voice)

    def _apply_selected_voice(self):
        choice_display = self.voice_option_var.get()
        if not choice_display:
            messagebox.showinfo("Voz", "Selecciona una voz primero.")
            return
        selected_id = None
        for d, vid in self.available_voices:
            if d == choice_display:
                selected_id = vid
                break
        if selected_id is None:
            messagebox.showerror("Voz", "No se pudo identificar la voz seleccionada.")
            return
        try:
            applied = False
            if tts_engine is not None:
                try:
                    tts_engine.setProperty("voice", selected_id)
                    chosen = selected_id
                    applied = True
                except Exception:
                    for v in (tts_engine.getProperty("voices") or []):
                        if choice_display.lower() in (getattr(v, "name", "") or "").lower() or choice_display.lower() in (getattr(v, "id", "") or "").lower():
                            try:
                                tts_engine.setProperty("voice", v.id)
                                chosen = v.id
                                applied = True
                                break
                            except Exception:
                                pass
            if applied:
                save_voice_choice(selected_id)
                self.current_voice_display.set(choice_display)
                messagebox.showinfo("Voz", f"Voz aplicada: {choice_display}")
            else:
                messagebox.showwarning("Voz", "No se pudo aplicar la voz seleccionada en este sistema.")
        except Exception as e:
            messagebox.showerror("Voz", f"Error aplicando voz: {e}")

    # util UI
    def save_history(self):
        try:
            path = filedialog.asksaveasfilename(defaultextension=".json", filetypes=[("JSON","*.json"),("All files","*.*")])
            if not path:
                return
            with open(path, "w", encoding="utf-8") as f:
                json.dump(self.chat_history, f, ensure_ascii=False, indent=2)
            self._insert_system(f"Historial guardado en: {path}")
        except Exception as e:
            messagebox.showerror("Error guardando", str(e))

    def clear_chat(self):
        if messagebox.askyesno("Limpiar chat", "¿Deseas limpiar el chat?"):
            self.chat_display.configure(state=tk.NORMAL)
            self.chat_display.delete("1.0", tk.END)
            self.chat_display.configure(state=tk.DISABLED)
            with self.lock:
                self.chat_history = [{"role": "system", "content": SYSTEM_PROMPT_CIRC}]
            self._insert_system("Chat limpio. Historial reiniciado (solo system prompt).")

    def _init_backends(self):
        ok, msg = init_llm()
        self._insert_system(msg if ok else f"⚠️ {msg}")
        default_token = PREINSTALLED_VOICES[0][1] if PREINSTALLED_VOICES else None
        ok2, msg2 = init_tts(default_voice_id=default_token)
        if ok2:
            self._insert_system(f"TTS inicializado ({msg2})")
        else:
            self._insert_system(f"⚠️ TTS: {msg2}")
        self._populate_voices_menu()

    def _on_close(self):
        if messagebox.askokcancel("Salir", "¿Salir de Terminal AI?"):
            try:
                if llm is not None and hasattr(llm, "free"):
                    try:
                        llm.free()
                    except Exception:
                        pass
            except Exception:
                pass
            try:
                if tts_engine is not None:
                    try:
                        tts_engine.stop()
                    except Exception:
                        pass
            except Exception:
                pass
            self.root.destroy()

    # ---------- PUBLICAR THREAD ----------
    def _handle_publicar_thread(self):
        """
        Thread que pregunta por carpeta y publica usando GitHub API.
        """
        # Preguntar carpeta con diálogo (se ejecuta en hilo aparte, use askdirectory desde mainloop via after)
        def ask_dir_and_start():
            path = filedialog.askdirectory(title="Selecciona la carpeta del proyecto a publicar")
            if not path:
                self._insert_system("Publicación cancelada (no se seleccionó carpeta).")
                return
            self._insert_system(f"Publicando carpeta: {path}")
            ok, msg = publicar_proyecto_local(path, tipo="web")
            if ok:
                self._insert_system("Publicación completada:")
                self._insert_system(msg)
                self._insert_ai(f"Publicación finalizada. {msg}", tag="ai")
            else:
                self._insert_system("Error durante la publicación:")
                self._insert_ai(msg, tag="cmd")
        # ask directory must run on main thread
        self.root.after(0, ask_dir_and_start)

# ---------------- MAIN ----------------
def main():
    root = tk.Tk()
    app = TerminalAIApp(root)
    root.mainloop()

if __name__ == "__main__":
    main()
