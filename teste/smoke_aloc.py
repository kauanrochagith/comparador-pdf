import sys, os
sys.path.insert(0, os.getcwd()); sys.argv = ["app"]
import app
from tkinter import filedialog, messagebox
filedialog.asksaveasfilename = lambda **k: os.path.abspath("teste/alocacao/gui_organizado.docx")
messagebox.askyesno = lambda *a, **k: False
w = app.App(); p = w.painel_alocacao
p.var_1.set("teste/alocacao/modelo_secoes.pdf"); p.var_2.set("teste/alocacao/dados_matriz.xlsx")
def p1(): p._conferir(); w.after(2500, p2)
def p2():
    print("resumo:", p.lbl_resumo.cget("text")); print("alerta:", repr(p.lbl_alerta.cget("text")))
    print("layouts:", [rb.cget("text") for rb, _ in p.rb_layout.values()])
    p.var_layout.set("arquivo2"); p.var_formato.set("docx"); p._ver_lido(); p._gerar(); w.after(2500, p3)
def p3(): print("status:", w.var_status.get()); w.destroy()
w.after(600, p1); w.mainloop()
