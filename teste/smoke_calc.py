"""Fase 2: calculadora (comum, financeira, porcentagem, datas)."""
import os
import sys

sys.path.insert(0, os.path.join(os.getcwd(), "teste"))
import kit  # noqa: E402

w = kit.iniciar("smoke_calc")


def roteiro():
    w.abrir("calculadora")
    yield from kit.pausa(0.5)
    p = w.paginas["calculadora"]
    p.var_expr.set("1.250,00 * 3 + 10%")
    yield from kit.pausa(0.1)
    p.igual()
    kit.checar("conta com milhar e % (como calculadora de mesa)", p.var_expr.get() == "4125", p.var_expr.get())
    p.var_expr.set("200 - 10%")
    p.igual()
    kit.checar("200 - 10% = 180", p.var_expr.get() == "180", p.var_expr.get())
    for t in ("C", "7", "+", "5", "×", "2", "="):
        p.tecla(t)
    kit.checar("botões 7+5×2", p.var_expr.get() == "17", p.var_expr.get())
    p.tecla("M+")
    p.tecla("C")
    p.tecla("MR")
    kit.checar("memória", p.var_expr.get() == "17", p.var_expr.get())
    p.tecla("√")
    kit.checar("raiz", p.var_expr.get().startswith("4,123"), p.var_expr.get())
    p.var_expr.set("10/0")
    p.igual()
    kit.checar("divisão por zero avisada", "zero" in p.lbl_res.cget("text"), p.lbl_res.cget("text"))
    p.var_expr.set("SOMA(10;20;30)")
    p.igual()
    kit.checar("função SOMA na calculadora", p.var_expr.get() == "60")
    kit.checar("histórico", p.hist.size() >= 4, str(p.hist.size()))
    yield from kit.foto("1_comum")

    p.nb.select(1)
    yield from kit.pausa(0.3)
    kit.checar("parcelas Price", "916,80" in p.p_res.cget("text"), p.p_res.cget("text").splitlines()[0])
    p.p_sis.set("SAC")
    p._calc_parcelas()
    kit.checar("parcelas SAC", "845,83" in p.p_res.cget("text"))
    kit.respostas["salvar"] = os.path.join(kit.OUT, "parcelas.xlsx")
    p._exportar_parcelas()
    kit.checar("exportar parcelas", os.path.getsize(kit.respostas["salvar"]) > 3000)
    from openpyxl import load_workbook
    ws = load_workbook(kit.respostas["salvar"]).active
    kit.checar("Excel com 12 parcelas + total", ws.max_row == 14 and ws["B14"].value.startswith("=SUM"))
    yield from kit.foto("2_financeira")
    forms = p.forms_financeira.winfo_children()
    margem = next(f for f in forms if f.cget("text") == "Margem e markup")
    kit.checar("margem/markup", "66,67%" in margem.resultado.cget("text"))
    margem.vars["Custo"].set("abc")
    kit.checar("campo inválido orienta", "Preencha" in margem.resultado.cget("text"))

    p.nb.select(2)
    yield from kit.foto("3_porcentagem")
    var = next(f for f in p.forms_porcentagem.winfo_children() if "Variação" in f.cget("text"))
    kit.checar("variação 100→120", "+20,00%" in var.resultado.cget("text"))
    p.nb.select(3)
    datas = p.forms_datas.winfo_children()[1]
    datas.vars["Data (dd/mm/aaaa)"].set("18/12/2026")
    datas.vars["Somar quantos dias (negativo subtrai)"].set("5")
    kit.checar("dias úteis pulando o Natal", "28/12/2026" in datas.resultado.cget("text"))
    yield from kit.foto("4_datas")

    # ajuda da calculadora explica as partes
    w.mostrar_ajuda("calculadora")
    yield from kit.pausa(0.6)
    jan = [t for t in w.winfo_children() if t.winfo_class() == "Toplevel" and hasattr(t, "partes")][-1]
    nomes = [n for n, _, _ in jan.partes]
    kit.checar("ajuda calculadora", len(jan.partes) >= 10, ", ".join(nomes[:12]))
    jan.destroy()


kit.rodar(roteiro())
