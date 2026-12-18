"""GUI com entradas Word/Excel nas 3 abas (gera os 2 arquivos em cada)."""
import sys, os, shutil
sys.path.insert(0, os.getcwd()); sys.argv = ["app"]
import app
from tkinter import filedialog, messagebox
PASTA = os.path.abspath("teste/word/gui")
shutil.rmtree(PASTA, ignore_errors=True); os.makedirs(PASTA)
filedialog.askdirectory = lambda **k: PASTA
msgs = []
messagebox.askyesno = lambda t, m, **k: (msgs.append(m), False)[1]
messagebox.showwarning = messagebox.showerror = lambda t, m, **k: msgs.append("ERRO/AVISO: " + m)
w = app.App()
def texto():
    w.var_a.set("teste/word/texto_a.docx"); w.var_b.set("teste/word/texto_b.docx")
    w.var_formato.set("pdf"); w.var_usar_ref.set(True); w._comparar()
    w.after(2500, lambda: (print("cabeçalhos:", [w.tabela.heading(c)["text"] for c in w.tabela["columns"]]),
                           print("linhas:", [w.tabela.item(i)["values"][4:] for i in w.tabela.get_children()]),
                           w._gerar_dois()))
def pedidos():
    p = w.painel_pedidos; p.var_a.set("teste/pedidos/pedido.pdf"); p.var_b.set("teste/word/nota.docx")
    p.var_remover.set(True); p._conferir(); w.after(2500, lambda: (p.var_fmt_dif.set("docx"), p._gerar_dois()))
def alocacao():
    p = w.painel_alocacao; p.var_1.set("teste/word/modelo_secoes.docx"); p.var_2.set("teste/word/dados_tabela.docx")
    p.var_formato.set("xlsx"); p.var_layout.set("arquivo1"); p._conferir(); w.after(2500, p._gerar_dois)
def fim():
    print("status:", w.var_status.get()); w.destroy()
seq = [texto, pedidos, alocacao, fim]
def prox(i=0):
    seq[i]()
    if i + 1 < len(seq): w.after(7000, prox, i + 1)
w.after(500, prox); w.mainloop()
print("arquivos:", sorted(os.listdir(PASTA)))
for m in msgs: print("MSG:", m.replace("\n", " | ")[:300])
