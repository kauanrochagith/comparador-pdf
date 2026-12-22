"""Capturas da tela inicial e de algumas ferramentas (teste visual)."""
import sys, os, ctypes
sys.path.insert(0, os.getcwd()); sys.argv = ["app"]
ctypes.windll.shcore.SetProcessDpiAwareness(1)
import app
from PIL import ImageGrab
os.makedirs("teste/telas", exist_ok=True)
w = app.App()
def foto(nome):
    w.update(); h = ctypes.windll.user32.GetParent(w.winfo_id()); ImageGrab.grab(window=h).save(f"teste/telas/{nome}.png")
passos = []
def em(t):
    def dec(f): passos.append((t, f)); return f
    return dec
@em(800)
def _(): foto("1_inicio")
@em(300)
def _(): w.paginas["inicio"].var_busca.set("pdf para")
@em(500)
def _(): foto("2_busca"); w.paginas["inicio"].var_busca.set("")
@em(300)
def _():
    w.abrir("juntar"); p = w.paginas["juntar"]; p.lista.caminhos += ["teste/paginas/referencia.pdf", "teste/pedidos/nota.pdf"]; p.lista._redesenhar()
@em(500)
def _(): foto("3_juntar"); w.abrir("organizar"); w.paginas["organizar"]._carregar("teste/paginas/referencia.pdf"); w.paginas["organizar"].arquivo.var.set("teste/paginas/referencia.pdf")
@em(800)
def _():
    p = w.paginas["organizar"]; p.sel = {1}; p._girar(90); p._branca()
@em(500)
def _(): foto("4_organizar"); w.abrir("editar"); p = w.paginas["editar"]; p.arquivo.var.set("teste/pedidos/nota.pdf"); p._carregar("teste/pedidos/nota.pdf")
@em(800)
def _():
    p = w.paginas["editar"]; p.clicou(0, (60, 400)); p.var_ferr.set("realce"); p.arrastou(0, (40, 100, 300, 115))
@em(500)
def _(): foto("5_editar"); w.abrir("assinar"); p = w.paginas["assinar"]; p.arquivo.var.set("teste/pedidos/nota.pdf"); p._carregar("teste/pedidos/nota.pdf")
@em(800)
def _():
    p = w.paginas["assinar"]; p.abas.select(1); p.var_nome.set("Maria Silva"); p._criar(); p.clicou(0, (450, 700))
@em(500)
def _(): foto("6_assinar"); w.abrir("marca")
@em(500)
def _(): foto("7_marca"); w.abrir("pedidos")
@em(500)
def _(): foto("8_pedidos"); w.destroy()
def prox(i=0):
    t, f = passos[i]
    def rodar():
        f()
        if i + 1 < len(passos): prox(i + 1)
    w.after(t, rodar)
prox(); w.mainloop()
print("ok", sorted(os.listdir("teste/telas")))
