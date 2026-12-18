import sys, os
sys.path.insert(0, os.getcwd())
sys.argv = ["app"]
import app
from tkinter import filedialog, messagebox
saidas = iter([os.path.abspath("teste/pedidos/gui_conf.xlsx"), os.path.abspath("teste/pedidos/gui_nota_corrigida.pdf")])
filedialog.askdirectory = lambda **k: os.path.abspath("teste/pedidos/gui")
os.makedirs("teste/pedidos/gui", exist_ok=True)
messagebox.askyesno = lambda *a, **k: False
w = app.App()
p = w.painel_pedidos
p.var_a.set("teste/pedidos/pedido.pdf"); p.var_b.set("teste/pedidos/nota.pdf")
def p1(): p._conferir(); w.after(3000, p2)
def p2():
    print("resumo:", p.lbl_resumo.cget("text")); print("alerta:", p.lbl_alerta.cget("text"))
    print("linhas:", len(p.tabela.get_children()), "| 1a:", p.tabela.item(p.tabela.get_children()[0])["values"][:2])
    from PIL import ImageGrab
    w.update(); x, y = w.winfo_rootx(), w.winfo_rooty()
    ImageGrab.grab((x, y, x + w.winfo_width(), y + w.winfo_height())).save("teste/gui_pedidos.png")
    p._ver_itens(); w.after(800, p3)
def p3(): p._gerar_dois(); w.after(3500, p5)
def p5():
    print("status:", w.var_status.get()); w.destroy()
w.after(600, p1); w.mainloop()
print(sorted(os.listdir("teste/pedidos/gui")))
