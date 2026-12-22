"""Usa cada ferramenta pela interface (diálogos simulados) e confere se o arquivo foi gerado."""
import sys, os, shutil
sys.path.insert(0, os.getcwd()); sys.argv = ["app"]
import app, ui_ferramentas as uf
from tkinter import filedialog, messagebox
S = os.path.abspath("teste/smoke_ferr"); shutil.rmtree(S, ignore_errors=True); os.makedirs(S)
REF = os.path.abspath("teste/paginas/referencia.pdf"); NOTA = os.path.abspath("teste/pedidos/nota.pdf")
IMG = os.path.abspath("teste/ferramentas/img0.png"); ESC = os.path.abspath("teste/ocr/nota_escaneada.pdf")
destino = {}
filedialog.asksaveasfilename = lambda **k: os.path.join(S, destino["nome"] + k.get("defaultextension", ""))
filedialog.askdirectory = lambda **k: os.path.join(S, destino["nome"])
msgs = []
messagebox.askyesno = lambda t, m, **k: (msgs.append(("ok", m)), False)[1]
messagebox.showwarning = lambda t, m, **k: msgs.append(("aviso", m))
messagebox.showerror = lambda t, m, **k: msgs.append(("ERRO", m))
messagebox.showinfo = lambda t, m, **k: msgs.append(("info", m))
w = app.App()
resultados = []

def preparar(chave, p):
    if chave in ("juntar",):
        p.lista.caminhos = [REF, NOTA, IMG]
    elif chave in ("jpg_pdf", "digitalizar"):
        p.lista.caminhos = [IMG, IMG]
    elif chave == "html_pdf":
        p.var_html.set(os.path.abspath("teste/ferramentas/pagina.html"))
    elif chave == "word_pdf":
        p.arquivo.var.set(os.path.abspath("teste/word/nota.docx"))
    elif chave == "excel_pdf":
        p.arquivo.var.set(os.path.abspath("teste/pedidos/planilha.xlsx"))
    elif chave == "ppt_pdf":
        p.arquivo.var.set(os.path.abspath("teste/ferramentas/apres.pptx"))
    elif chave == "ocr":
        p.arquivo.var.set(ESC)
    elif chave == "nfe":
        p.arquivo.var.set(os.path.abspath("teste/pedidos/nota.xml"))
    elif chave == "juntar_tabelas":
        p.lista.caminhos = [os.path.abspath("teste/pedidos/pedido.pdf"), os.path.abspath("teste/pedidos/nota.xml")]
    elif chave == "assinar_digital":
        p.arquivo.var.set(REF); p.opcoes.vars["pfx"][1].set(os.path.abspath("teste/assinatura/teste.pfx"))
        p.opcoes.vars["senha"][1].set("1234")
    elif chave == "impostos":
        p.lista.caminhos = [os.path.abspath("teste/fiscal/xmls/nfe_1001.xml")]
    elif chave == "fiscais_excel":
        p.lista.caminhos = [os.path.abspath("teste/fiscal/xmls/cte_500.xml"), os.path.abspath("teste/fiscal/xmls/nfe_1002.xml")]
    elif chave == "boletos":
        p.lista.caminhos = [os.path.abspath("teste/fiscal/boleto_1001.pdf")]
    elif chave == "lgpd":
        p.var_pasta.set(os.path.abspath("teste/lgpd"))
    elif chave == "verificar_assinaturas":
        p.arquivo.var.set(os.path.abspath("teste/assinatura/pedido_2ass.pdf"))
    elif chave == "desbloquear":
        p.arquivo.var.set(os.path.abspath("teste/ferramentas/protegido.pdf")); p.opcoes.vars["senha"][1].set("abc123")
    elif chave in uf.PAGINAS_VISUAIS:
        p.arquivo.var.set(NOTA); (p._carregar(NOTA))
        if chave == "editar": p.clicou(0, (60, 400)); p.var_ferr.set("cobrir"); p.arrastou(0, (40, 100, 300, 115))
        elif chave == "assinar": p.abas.select(1); p.var_nome.set("Maria Silva"); p._criar(); p.clicou(0, (450, 700))
        elif chave == "recortar": p.arrastou(0, (20, 20, 560, 400))
        elif chave == "ocultar": p.txt.insert("1.0", "Furadeira\nAlicate")
        elif chave == "organizar": p.sel = {0}; p._girar(90); p._branca()
    else:
        p.arquivo.var.set(REF)
    if chave == "remover": p.opcoes.vars["paginas"][1].set("2")
    if chave == "extrair": p.opcoes.vars["paginas"][1].set("1, 3")
    if chave == "proteger":
        p.opcoes.vars["senha"][1].set("segredo1"); p.opcoes.vars["confirmar"][1].set("segredo1")

chaves = list(uf.CONFIG) + list(uf.PAGINAS_VISUAIS)
def rodar(i=0):
    if i >= len(chaves):
        w.destroy(); return
    chave = chaves[i]
    destino["nome"] = f"{i:02d}_{chave}"
    if uf.CONFIG.get(chave, {}).get("saida", ("",))[0] == "pasta":
        os.makedirs(os.path.join(S, destino["nome"]), exist_ok=True)
    w.abrir(chave); p = w.paginas[chave]
    n0 = len(msgs)
    try:
        preparar(chave, p); p._acionar()
    except Exception as e:
        msgs.append(("ERRO", f"{type(e).__name__}: {e}"))
    def esperar(t=0):
        if str(p.btn.cget("state")) == "disabled" and t < 600:
            w.after(100, esperar, t + 1); return
        novos = msgs[n0:]
        gerados = [f for f in os.listdir(S) if f.startswith(destino["nome"])]
        if gerados and os.path.isdir(os.path.join(S, gerados[0])):
            gerados = os.listdir(os.path.join(S, gerados[0]))
        tipo = novos[-1][0] if novos else "?"
        resultados.append((chave, tipo, len(gerados), (novos[-1][1] if novos else "").replace("\n", " ")[:110]))
        w.after(50, rodar, i + 1)
    w.after(200, esperar)
w.after(500, rodar); w.mainloop()
falhas = 0
for chave, tipo, n, m in resultados:
    sem_arquivo = uf.CONFIG.get(chave, {}).get("saida", ("",))[0] == "nenhuma"
    ok = (tipo == "info" and "✔" in m) if sem_arquivo else (tipo == "ok" and n > 0)
    falhas += not ok
    print(("OK   " if ok else "FALHA"), f"{chave:12} arquivos={n:<3} {m}")
print(f"\n{len(resultados)} ferramentas, {falhas} falha(s)")
