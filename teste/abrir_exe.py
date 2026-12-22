"""Abre o .exe de verdade (dados num APPDATA de teste), espera a janela principal, captura e fecha só esse processo.

Uso: python teste/abrir_exe.py caminho.exe foto.png
"""
import ctypes
import os
import subprocess
import sys
import time

import psutil
import win32gui
import win32process
from PIL import ImageGrab

ctypes.windll.shcore.SetProcessDpiAwareness(1)
exe, foto = os.path.abspath(sys.argv[1]), os.path.abspath(sys.argv[2])
env = dict(os.environ, APPDATA=os.path.abspath("teste/exe_teste/appdata_gui"))
t0 = time.time()
p = subprocess.Popen([exe], env=env)


def principal():
    """Janela Tk principal do app (a tela de abertura do .exe único é outra janela e some sozinha)."""
    try:
        pids = {p.pid} | {c.pid for c in psutil.Process(p.pid).children(recursive=True)}
    except psutil.Error:
        return None
    achadas = []

    def ver(h, _):
        if (win32gui.IsWindowVisible(h) and win32process.GetWindowThreadProcessId(h)[1] in pids
                and win32gui.GetClassName(h) == "TkTopLevel" and win32gui.GetWindowText(h) == "GoDocs"):
            achadas.append(h)
    win32gui.EnumWindows(ver, None)
    return achadas[0] if achadas else None


try:
    h = None
    while time.time() - t0 < 90 and p.poll() is None and not h:
        h = principal()
        time.sleep(0.5)
    print(f"janela: {bool(h)} | abriu em {time.time() - t0:.1f} s | processo terminou sozinho: {p.poll() is not None}")
    if h:
        time.sleep(6)
        try:
            win32gui.ShowWindow(h, 9)
            win32gui.SetForegroundWindow(h)
        except Exception:  # noqa: BLE001
            pass
        time.sleep(1)
        ImageGrab.grab(win32gui.GetWindowRect(h)).save(foto)
finally:
    subprocess.run(["taskkill", "/PID", str(p.pid), "/T", "/F"], capture_output=True)
