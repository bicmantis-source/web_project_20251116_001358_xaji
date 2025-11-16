import tkinter as tk
import time
import random
import threading
import subprocess
import sys
import os

LINES_TO_SHOW = 30
TYPE_SPEED = 0.00000001
LINE_DELAY = 0.0001
LOGO_DISPLAY_TIME = 2.4
LOGO_COLOR = "#00ff99"
GLITCH_COLOR = "#ff0033"
TERMINAL_BG = "#000000"
TEXT_COLOR = "#00ff99"
PREFIXES = ["[ OK ]", "[INFO]", "[BOOT]", ">>>", "[LOAD]", "[SYS]"]

def play_beep():
    """Beep glitch corto (solo en Windows)."""
    try:
        import winsound
        for f, d in [(900, 30), (600, 20), (1500, 25), (800, 15)]:
            winsound.Beep(f, d)
    except Exception:
        pass

def read_self_lines():
    """Lee las primeras líneas del propio archivo."""
    try:
        with open(__file__, "r", encoding="utf-8") as f:
            lines = f.readlines()
    except Exception:
        lines = ["# error al leer archivo\n"]
    return [ln.rstrip("\n") for ln in lines[:LINES_TO_SHOW]]

# ---------------- CLASE PRINCIPAL ----------------
class BootScreen:
    def __init__(self):
        self.root = tk.Tk()
        self.root.title("eDEX UI Boot")
        self.root.configure(bg=TERMINAL_BG)
        self.root.geometry("1024x640")
        self.root.resizable(False, False)

        self.text = tk.Text(self.root, bg=TERMINAL_BG, fg=TEXT_COLOR,
                            insertbackground=TEXT_COLOR, font=("Consolas", 12), bd=0)
        self.text.pack(fill="both", expand=True)
        self.text.config(state="disabled")

        self.lines = [random.choice(PREFIXES) + " " + l for l in read_self_lines()]

        threading.Thread(target=self.type_lines, daemon=True).start()
        self.root.protocol("WM_DELETE_WINDOW", self.safe_close)
        self.root.mainloop()

    def safe_close(self):
        try:
            self.root.destroy()
        except:
            pass

    def type_lines(self):
        """Escribe el código línea por línea con efecto máquina de escribir."""
        for line in self.lines:
            for c in line:
                self.text.config(state="normal")
                self.text.insert("end", c)
                self.text.see("end")
                self.text.config(state="disabled")
                time.sleep(TYPE_SPEED)
            self.text.config(state="normal")
            self.text.insert("end", "\n")
            self.text.config(state="disabled")
            self.text.see("end")
            time.sleep(LINE_DELAY)

        self.show_logo()

    def show_logo(self):
        play_beep()
        logo = [
            " ███████╗██████╗ ███████╗██╗  ██╗    ██╗   ██╗██╗",
            " ██╔════╝██╔══██╗██╔════╝██║  ██║    ╚██╗ ██╔╝██║",
            " █████╗  ██████╔╝█████╗  ███████║     ╚████╔╝ ██║",
            " ██╔══╝  ██╔══██╗██╔══╝  ██╔══██║      ╚██╔╝  ██║",
            " ██║     ██║  ██║███████╗██║  ██║       ██║   ██║",
            " ╚═╝     ╚═╝  ╚═╝╚══════╝╚═╝  ╚═╝       ╚═╝   ╚═╝",
        ]
        self.text.config(state="normal")
        self.text.insert("end", "\n\n")
        for line in logo:
            self.text.insert("end", f"{line}\n", ("logo",))
        self.text.tag_config("logo", foreground=LOGO_COLOR, font=("Consolas", 20, "bold"))
        self.text.config(state="disabled")
        self.text.see("end")

        time.sleep(LOGO_DISPLAY_TIME)
        self.glitch_logo(logo)

    def glitch_logo(self, logo):
        """Hace un glitch visual (rojo y distorsionado)."""
        play_beep()
        for _ in range(3):
            self.text.config(state="normal")
            self.text.delete("end-8l", "end")
            for line in logo:
                glitched = ''.join(random.choice((c, "#", "@", "%", "$", "!", c)) for c in line)
                self.text.insert("end", f"{glitched}\n", ("glitch",))
            self.text.tag_config("glitch", foreground=GLITCH_COLOR, font=("Consolas", 20, "bold"))
            self.text.config(state="disabled")
            self.text.see("end")
            time.sleep(0.1)

        self.launch_main()

    def launch_main(self):
        """Cierra el arranque y abre la interfaz principal + barra de carga."""
        base_dir = os.path.dirname(os.path.abspath(__file__))
        terminal_path = os.path.join(base_dir, "terminal.py")

        if not os.path.exists(terminal_path):
            self.text.config(state="normal")
            self.text.insert("end", f"\n[ERROR] No se encontró: {terminal_path}\n")
            self.text.config(state="disabled")
            self.text.see("end")
            time.sleep(2)
            self.safe_close()
            return

        subprocess.Popen([sys.executable, terminal_path], shell=True)

        threading.Thread(target=self.progress_bar, daemon=True).start()
        self.safe_close()

    def progress_bar(self):
        """Muestra una barra de carga animada tipo eDEX UI."""
        bar = tk.Tk()
        bar.title("System Initialization")
        bar.configure(bg="black")
        bar.geometry("640x140+400+400")
        bar.overrideredirect(True)

        label = tk.Label(bar, text="SYSTEM INITIALIZING...", fg="#00ff99", bg="black",
                         font=("Consolas", 14, "bold"))
        label.pack(pady=10)

        progress_label = tk.Label(bar, text="", fg="#00ff99", bg="black", font=("Consolas", 14))
        progress_label.pack()

        bar.update()
        play_beep()

        for i in range(0, 101, 2):
            filled = "█" * (i // 5)
            empty = "▒" * ((100 - i) // 5)
            progress_label.config(text=f"[{filled}{empty}] {i}%")
            bar.update()
            time.sleep(0.05)

        label.config(text="SYSTEM READY ✔")
        play_beep()
        bar.update()
        time.sleep(0.8)
        bar.destroy()


if __name__ == "__main__":
    BootScreen()
    try:
        while True:
            time.sleep(1)
    except KeyboardInterrupt:
        pass
