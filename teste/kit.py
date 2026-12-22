"""Kit para testes de interface: app de verdade, diálogos simulados, capturas e roteiro dentro do mainloop.

Uso:
    import kit; w = kit.iniciar("smoke_x")
    def roteiro():
        w.abrir("...")
        yield from kit.foto("1_tela")
        kit.checar("nome", condicao)
    kit.rodar(roteiro())
"""
import ctypes
import os
import shutil
import sys
import time

sys.path.insert(0, os.getcwd())
sys.argv = ["app"]
ctypes.windll.shcore.SetProcessDpiAwareness(1)

msgs: list = []
falhas: list = []
respostas = {"salvar": "", "abrir": "", "abrir_varios": (), "pasta": "", "texto": None, "sim": False}
w = None
OUT = ""


def iniciar(nome: str, appdata: str | None = None):
    global w, OUT
    ad = os.path.abspath(appdata or f"teste/appdata_{nome}")
    os.environ["APPDATA"] = ad              # nunca mexe nos dados reais do usuário
    os.environ["GODOCS_SEM_ASSISTENTE"] = "1"
    shutil.rmtree(ad, ignore_errors=True)
    os.makedirs(ad)
    OUT = os.path.abspath(f"teste/{nome}")
    shutil.rmtree(OUT, ignore_errors=True)
    os.makedirs(OUT)
    from tkinter import filedialog, messagebox, simpledialog
    for n in ("showinfo", "showwarning", "showerror"):
        setattr(messagebox, n, lambda *a, n=n, **k: msgs.append((n, a[1] if len(a) > 1 else k.get("message", ""))))
    messagebox.askyesno = lambda *a, **k: (msgs.append(("ask", a[1] if len(a) > 1 else "")), respostas["sim"])[1]
    messagebox.askyesnocancel = lambda *a, **k: (msgs.append(("ask3", a[1] if len(a) > 1 else "")),
                                                 respostas["sim"])[1]
    filedialog.asksaveasfilename = lambda **k: respostas["salvar"]
    filedialog.askopenfilename = lambda **k: respostas["abrir"]
    filedialog.askopenfilenames = lambda **k: respostas["abrir_varios"]
    filedialog.askdirectory = lambda **k: respostas["pasta"]
    simpledialog.askstring = lambda *a, **k: respostas["texto"]
    import app
    w = app.App()
    w.geometry("1280x860+20+20")
    return w


def foto(nome: str):
    yield (lambda: False, 0.5)
    w.update()
    from PIL import ImageGrab
    h = ctypes.windll.user32.GetParent(w.winfo_id())
    ImageGrab.grab(window=h).save(f"{OUT}/{nome}.png")


def foto_janela(jan, nome: str):
    """Captura uma janela separada (Toplevel), ex.: ajuda, diálogos do app."""
    yield (lambda: False, 0.5)
    jan.update()
    from PIL import ImageGrab
    h = ctypes.windll.user32.GetParent(jan.winfo_id())
    ImageGrab.grab(window=h).save(f"{OUT}/{nome}.png")


def esperar(cond, t: float = 120):
    yield (cond, t)


def pausa(t: float = 0.3):
    yield (lambda: False, t)


def checar(nome: str, ok, extra="") -> None:
    print(("OK   " if ok else "FALHA"), nome, extra)
    if not ok:
        falhas.append(nome)


def ultima() -> str:
    return str(msgs[-1][1]).splitlines()[0][:120] if msgs else ""


def rodar(g) -> None:
    def driver():
        try:
            cond, t = next(g)
        except StopIteration:
            print("FALHAS:", falhas or "nenhuma")
            w.destroy()
            return
        except Exception:  # noqa: BLE001
            import traceback
            traceback.print_exc()
            falhas.append("EXCEÇÃO")
            print("FALHAS:", falhas)
            w.destroy()
            return
        t0 = time.time()

        def poll():
            if cond() or time.time() - t0 > t:
                if time.time() - t0 > t and t > 1:
                    print("   (tempo esgotado)")
                w.after(10, driver)
            else:
                w.after(50, poll)
        w.after(50, poll)
    w.after(400, driver)
    w.mainloop()
