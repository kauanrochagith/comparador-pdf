"""Apresentação: objetos, edição no slide, arrastar, gráfico, tabela, tela cheia e arquivos."""
import os, sys
sys.path.insert(0, os.path.join(os.getcwd(), "teste"))
import kit  # noqa: E402
w = kit.iniciar("smoke_apresentacao")


class Ev:
    def __init__(s, keysym="", char="", state=0, x=0, y=0):
        s.keysym, s.char, s.state, s.x, s.y = keysym, char, state, x, y


def roteiro():
    C = kit.checar
    w.abrir("apresentacao"); yield from kit.pausa(0.6)
    p = w.paginas["apresentacao"]

    def ev(x, y):
        k, ox, oy = p._geo(); return Ev(x=ox + x * k, y=oy + y * k)
    p._duplo(ev(400, 400))
    C("duplo clique edita o texto", p._ed is not None)
    t = p._ed[0]; t.delete("1.0", "end"); t.insert("1.0", "Vendas 2026")
    p._clique(ev(1200, 700))
    C("texto gravado ao clicar fora", any(o.get("texto") == "Vendas 2026" for o in p.slide["objs"]))
    p.novo_slide("Título e tópicos"); C("novo slide", len(p.deck["slides"]) == 2 and p.i == 1)
    from PIL import Image
    f = os.path.join(kit.OUT, "fig.png"); Image.new("RGB", (400, 200), (30, 160, 90)).save(f)
    p.inserir_imagem(f); o = p.obj; x0 = o["x"]
    p._clique(ev(o["x"] + 50, o["y"] + 50)); p._arrastar(ev(o["x"] - 150, o["y"] + 150)); p._soltar(None)
    C("arrastar move", abs(o["x"] - (x0 - 200)) < 12, f"{x0:.0f}→{o['x']:.0f}")
    w0 = o["w"]; p._clique(ev(o["x"] + o["w"], o["y"] + o["h"])); p._arrastar(ev(o["x"] + o["w"] / 2, o["y"] + o["h"])); p._soltar(None)
    C("canto redimensiona sem deformar", abs(o["w"] - w0 / 2) < 4 and abs(o["w"] / o["h"] - 2) < 0.02, f"{o['w']:.0f}x{o['h']:.0f}")
    p.desfazer(); C("desfazer", abs(p.slide["objs"][-1]["w"] - w0) < 1); p.refazer()
    j = p.inserir_grafico(); j.v_tit.set("Vendas"); yield from kit.foto_janela(j, "2_grafico"); j.ok()
    C("gráfico inserido", p.obj.get("grafico", {}).get("titulo") == "Vendas")
    p.novo_slide("Duas colunas"); import apresentacao_modelo as A
    p.inserir(A.tabela([["a", "b"], ["", ""]], 100, 400, 800, 200)); j = p.editar()
    j.txt.delete("1.0", "end"); j.txt.insert("1.0", "Item\tValor\nCaneta\t10\nPapel\t20"); j.ok()
    C("tabela colada do Excel", p.obj["linhas"] == [["Item", "Valor"], ["Caneta", "10"], ["Papel", "20"]], str(p.obj["linhas"]))
    p.definir_tema("Roxo"); p.txt_notas.insert("1.0", "Falar devagar"); p._notas()
    yield from kit.foto("1_editor")
    p.mover_slide(-1); C("mover slide", p.i == 1 and p.slide["notas"] == "Falar devagar")
    p.ir(0); jan = p.apresentar(); yield from kit.pausa(0.6)
    C("tela cheia", jan.winfo_width() >= w.winfo_screenwidth() - 2 and bool(jan.cv.find_all()))
    for _ in range(3): jan.passo(1)
    C("fim da apresentação", jan.est["i"] == 3); jan.sair()
    kit.respostas.update(salvar=os.path.join(kit.OUT, "v.pptx"), sim=False, pasta=kit.OUT)
    C("salvar", p.salvar() and not p.modificado)
    p.abrir_arquivo(kit.respostas["salvar"]); d = p.deck
    C("reabrir", len(d["slides"]) == 3 and d["slides"][1]["notas"] == "Falar devagar" and any(
        o["tipo"] == "tabela" for o in d["slides"][1]["objs"]) and any(o["tipo"] == "imagem" for o in d["slides"][2]["objs"]))
    yield from kit.foto("3_reaberto")
    kit.respostas["salvar"] = os.path.join(kit.OUT, "v.pdf"); p.exportar(".pdf")
    import fitz
    with fitz.open(kit.respostas["salvar"]) as q: C("pdf pesquisável", q.page_count == 3 and bool(q[0].search_for("Vendas 2026")))
    p.exportar(".png"); C("imagens", os.path.exists(os.path.join(kit.OUT, "v_03.png")))
    p.modificado = False
    for n in A.MODELOS: p.novo(n)
    p.novo("Resultados do mês"); p.ir(1); yield from kit.foto("4_modelo"); p.modificado = False


kit.rodar(roteiro())
