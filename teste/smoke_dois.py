import sys, os
sys.path.insert(0, os.getcwd()); sys.argv = ["app"]
import app
from tkinter import filedialog, messagebox
import shutil
PASTA = os.path.abspath("teste/saida2")
shutil.rmtree(PASTA, ignore_errors=True); os.makedirs(PASTA)
filedialog.askdirectory = lambda **k: PASTA
messagebox.askyesno = lambda *a, **k: False
w = app.App()
etapas = []
def texto():
    w.var_a.set("teste/paginas/referencia.pdf"); w.var_b.set("teste/paginas/incompleto.pdf")
    w.var_formato.set("pdf"); w.var_usar_ref.set(True); w._gerar_dois()
def pedidos():
    p = w.painel_pedidos; p.var_a.set("teste/pedidos/pedido.pdf"); p.var_b.set("teste/pedidos/nota.pdf")
    p._conferir(); w.after(2500, lambda: (p.var_fmt_dif.set("pdf"), p._gerar_dois()))
def pedidos_xlsx():
    p = w.painel_pedidos; p.var_b.set("teste/pedidos/planilha_incompleta.xlsx"); p.var_fmt_dif.set("xlsx")
    p._conferir(); w.after(2500, p._gerar_dois)
def alocacao():
    p = w.painel_alocacao; p.var_1.set("teste/alocacao/modelo_secoes.pdf"); p.var_2.set("teste/alocacao/dados_tabela.pdf")
    p.var_formato.set("docx"); p.var_layout.set("arquivo1"); p._conferir(); w.after(2500, p._gerar_dois)
def fim():
    print("status:", w.var_status.get()); w.destroy()
seq = [texto, pedidos, pedidos_xlsx, alocacao, fim]
def prox(i=0):
    seq[i]()
    if i + 1 < len(seq): w.after(6000, prox, i + 1)
w.after(500, prox); w.mainloop()
print("arquivos:", sorted(os.listdir(PASTA)))
