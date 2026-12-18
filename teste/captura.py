"""Tira uma captura só da janela do app (para o README)."""
import sys, os
sys.path.insert(0, os.getcwd()); sys.argv = ["app"]
import app
from PIL import ImageGrab
w = app.App()
p = w.painel_pedidos
p.var_a.set(os.path.abspath("teste/pedidos/pedido.pdf")); p.var_b.set(os.path.abspath("teste/word/nota.docx"))
def tirar():
    w.lift(); w.attributes("-topmost", True); w.update()
    import ctypes
    hwnd = ctypes.windll.user32.GetParent(w.winfo_id())
    ImageGrab.grab(window=hwnd).save("teste/gui.png")
    w.destroy()
w.after(500, p._conferir); w.after(4000, tirar); w.mainloop()
