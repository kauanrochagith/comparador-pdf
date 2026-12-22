"""Fase 3a: editor de texto."""
import io, os, sys
sys.path.insert(0, os.path.join(os.getcwd(), "teste"))
import kit  # noqa: E402
w = kit.iniciar("smoke_editor")
import documento_texto as D  # noqa: E402

class Ev:
    def __init__(s, keysym, char="", state=0): s.keysym, s.char, s.state = keysym, char, state

def digitar(ed, texto):
    for ch in texto:
        if ch == "\n": ed._tecla(Ev("Return"))
        else: ed._tecla(Ev("x", ch))

def roteiro():
    w.abrir("editor_texto")
    yield from kit.pausa(0.6)
    ed = w.paginas["editor_texto"]
    ed.estilo("titulo")
    digitar(ed, "Relatório de compras\n")
    kit.checar("Enter depois de título volta ao Normal", ed._ptags(2)["est"] == "normal")
    digitar(ed, "Este mês economizamos com a conferência de notas.")
    # seleciona "economizamos" e aplica negrito + cor
    ini = ed.txt.search("economizamos", "1.0")
    ed.txt.tag_add("sel", ini, f"{ini}+12c")
    ed.alternar("b"); ed.definir("cor", "#c00000"); ed.definir("tam", "14")
    ed.txt.tag_remove("sel", "1.0", "end"); ed.txt.mark_set("insert", "end-1c"); ed._cursor_mudou()
    digitar(ed, "\n")
    ed.lista("numero")
    digitar(ed, "Primeiro item\nSegundo item\nTerceiro item\n\n")
    kit.checar("lista numerada 1-2-3", [ed.txt.get(*ed._prefixo(l)) for l in (3, 4, 5)] == ["1.\t", "2.\t", "3.\t"])
    kit.checar("Enter em item vazio sai da lista", ed._ptags(ed._linha())["lista"] is None)
    ed.lista("marcador"); digitar(ed, "Marcador A\n"); ed._tecla(Ev("BackSpace"))
    kit.checar("Backspace após marcador sai da lista", ed._ptags(ed._linha())["lista"] is None)
    digitar(ed, "Texto centralizado"); ed.alinhar("center")
    kit.respostas["texto"] = "3x3"
    tab = ed.inserir_tabela()
    for i, l in enumerate([["Produto", "Qtd", "Valor"], ["Caneta", "10", "15,00"]]):
        for j, v in enumerate(l): tab.cels[i][j].insert(0, v)
    from PIL import Image
    Image.new("RGB", (300, 120), (200, 30, 60)).save(os.path.join(kit.OUT, "fig.png"))
    ed.inserir_imagem(os.path.join(kit.OUT, "fig.png"))
    ed.inserir_quebra()
    digitar(ed, "Página dois com acentuação: ação, café, pão.")
    ed.config_doc.update(cabecalho="ACME — Compras", rodape="Uso interno", numerar=True)
    yield from kit.pausa(0.3)
    yield from kit.foto("1_editor")

    doc = ed.para_doc()
    tipos = [b["tipo"] for b in doc["blocos"]]
    kit.checar("estrutura do documento", "tabela" in tipos and "imagem" in tipos and "quebra" in tipos, str(tipos))
    neg = [r for b in doc["blocos"] if b["tipo"] == "par" for r in b["runs"] if r["b"]]
    kit.checar("negrito + cor + tamanho no trecho", neg and neg[0]["t"] == "economizamos" and neg[0]["cor"] == "#c00000"
               and neg[0]["tam"] == 14.0, str(neg[:1]))

    kit.respostas["salvar"] = os.path.join(kit.OUT, "relatorio.docx")
    kit.checar("salvar .docx", ed.salvar() and os.path.exists(kit.respostas["salvar"]))
    kit.checar("indicador de alteração some ao salvar", not ed.modificado)
    d2 = D.abrir(kit.respostas["salvar"])
    t2 = D.texto_puro(d2)
    kit.checar("reabre com o conteúdo", "economizamos" in t2 and "3. Terceiro item" in t2 and "Caneta" in t2, t2[:80])
    ed.abrir_arquivo(kit.respostas["salvar"])
    yield from kit.pausa(0.4)
    kit.checar("abre no editor (lista e tabela)", ed._embutidos and any(t == "tabela" for t, _ in ed._embutidos.values()))
    kit.respostas["salvar"] = os.path.join(kit.OUT, "relatorio.pdf"); kit.respostas["sim"] = False
    pdf = ed.exportar(".pdf")
    import fitz
    with fitz.open(pdf) as p:
        txt = p[0].get_text().replace("\xa0", " "); n = p.page_count
    kit.checar("exportar PDF (2 páginas, rodapé)", n == 2 and "Página 1 de 2" in txt and "ACME" in txt, f"{n} pág.")

    # localizar e substituir
    j = ed.localizar(True); j.v_busca.set("item"); j.v_troca.set("ponto")
    n = j.trocar_todos(); j.destroy()
    kit.checar("substituir todos", n == 3 and "Primeiro ponto" in ed.txt.get("1.0", "end"), str(n))
    kit.checar("documento marcado como alterado", ed.modificado)
    # fechar com alteração pergunta
    kit.respostas["sim"] = None
    w.fechar("editor_texto")
    kit.checar("fechar com alteração pergunta e cancela", "editor_texto" in w.abertas and kit.msgs[-1][0] == "ask3")
    ed.modificado = False

    # modelo recibo com valor por extenso
    kit.respostas["texto"] = "1.250,00"
    ed.novo("Recibo (com valor por extenso)")
    kit.checar("recibo por extenso", "mil duzentos e cinquenta reais" in ed.txt.get("1.0", "end"))
    yield from kit.foto("2_recibo")
    ed.novo("Ata de reunião")
    kit.checar("modelo ata com tabela", any(t == "tabela" for t, _ in ed._embutidos.values()))
    ed.definir_zoom(1.5)
    yield from kit.pausa(0.3)
    kit.checar("zoom mantém conteúdo", "ATA DE REUNIÃO" in ed.txt.get("1.0", "end"))
    yield from kit.foto("3_ata_zoom")
    ed.modificado = False

kit.rodar(roteiro())
