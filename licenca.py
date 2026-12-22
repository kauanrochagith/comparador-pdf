"""Licença com período de teste (para vender o GoDocs para empresas). DESLIGADA por padrão: com ATIVA = False o app é
de uso livre e nada muda. Para distribuir com teste, mude ATIVA para True e gere licenças com ferramentas_dev/gerar_licenca.py
(a chave privada fica fora do projeto, em Documentos\\GoDocs-licencas)."""
from __future__ import annotations

import base64
import datetime as dt
import json
import os

import config
from ferramenta_simples import ErroFuncao

ATIVA = False
DIAS_TESTE = 30
CHAVE_PUBLICA = "ab2xyTrKPxMQalzOl8tkUQqR+EkPCs0lgxMlQfwDhwY="
SEMPRE_LIBERADAS = {"area_trabalho", "inicio", "licenca", "leitor_pdf", "atualizar", "reportar", "copia_seguranca", "aparencia"}


def _canonico(d: dict) -> bytes:
    return json.dumps({k: v for k, v in d.items() if k != "assinatura"}, ensure_ascii=False, sort_keys=True,
                      separators=(",", ":")).encode("utf-8")


def assinatura_valida(d: dict, chave_publica: str = CHAVE_PUBLICA) -> bool:
    from cryptography.exceptions import InvalidSignature
    from cryptography.hazmat.primitives.asymmetric.ed25519 import Ed25519PublicKey
    try:
        pk = Ed25519PublicKey.from_public_bytes(base64.b64decode(chave_publica))
        pk.verify(base64.b64decode(d.get("assinatura", "")), _canonico(d))
        return d.get("produto") == "GoDocs"
    except (InvalidSignature, ValueError, TypeError):
        return False


def _marca_teste() -> str:
    base = os.environ.get("LOCALAPPDATA") or config.pasta_config()
    p = os.path.join(base, "GoDocs")
    os.makedirs(p, exist_ok=True)
    return os.path.join(p, ".inicio")


def inicio_teste() -> dt.date:
    """Dia em que o teste começou (guardado em dois lugares, para não recomeçar à toa)."""
    datas = []
    c = config.ler().get("teste_inicio")
    if c:
        datas.append(c)
    try:
        with open(_marca_teste(), encoding="utf-8") as f:
            datas.append(f.read().strip())
    except OSError:
        pass
    validas = []
    for x in datas:
        try:
            validas.append(dt.date.fromisoformat(x))
        except ValueError:
            pass
    d = min(validas) if validas else dt.date.today()
    if c != d.isoformat():
        config.gravar(teste_inicio=d.isoformat())
    try:
        with open(_marca_teste(), "w", encoding="utf-8") as f:
            f.write(d.isoformat())
    except OSError:
        pass
    return d


def licenca_atual() -> dict | None:
    d = config.ler().get("licenca")
    return d if d and assinatura_valida(d) else None


def estado(hoje: dt.date | None = None, ativa: bool | None = None) -> dict:
    hoje = hoje or dt.date.today()
    if not (ATIVA if ativa is None else ativa):
        return {"modo": "livre", "texto": "Uso livre."}
    lic = licenca_atual()
    if lic:
        val = lic.get("validade") or ""
        if not val or dt.date.fromisoformat(val) >= hoje:
            return {"modo": "licenciada", "empresa": lic.get("empresa", ""), "validade": val,
                    "texto": f"Licenciado para {lic.get('empresa', '')}" + (f" até {dt.date.fromisoformat(val):%d/%m/%Y}." if val else
                                                                          " (sem data de término).")}
        return {"modo": "expirada", "texto": f"A licença de {lic.get('empresa', '')} terminou em "
                                             f"{dt.date.fromisoformat(val):%d/%m/%Y}."}
    resta = DIAS_TESTE - (hoje - inicio_teste()).days
    if resta > 0:
        return {"modo": "teste", "dias": resta, "texto": f"Período de teste: faltam {resta} dia(s)."}
    return {"modo": "expirada", "texto": "O período de teste terminou."}


def permitido(chave: str, ativa: bool | None = None) -> bool:
    return chave in SEMPRE_LIBERADAS or estado(ativa=ativa)["modo"] != "expirada"


def ativar(caminho: str) -> dict:
    try:
        with open(caminho, encoding="utf-8") as f:
            d = json.load(f)
    except (OSError, ValueError):
        raise ErroFuncao("Não consegui ler o arquivo de licença.") from None
    if not assinatura_valida(d):
        raise ErroFuncao("Esta licença não é válida (arquivo alterado ou de outro produto).")
    if d.get("validade") and dt.date.fromisoformat(d["validade"]) < dt.date.today():
        raise ErroFuncao("Esta licença já terminou.")
    config.gravar(licenca=d)
    return d


def tela(pai, status):
    import tkinter as tk
    from tkinter import filedialog, messagebox, ttk
    pg = ttk.Frame(pai, padding=18)
    tk.Label(pg, text="Licença", font=("Segoe UI", 13, "bold"), anchor="w").pack(fill="x")
    lbl = tk.Label(pg, font=("Segoe UI", 11), anchor="w", justify="left")
    lbl.pack(fill="x", pady=(6, 12))

    def montar():
        e = estado()
        lbl.config(text=e["texto"], fg={"livre": "#15803d", "licenciada": "#15803d", "teste": "#b45309"}.get(e["modo"], "#b91c1c"))

    def ativar_():
        c = filedialog.askopenfilename(parent=pg, title="Arquivo de licença", filetypes=[("Licença do GoDocs", "*.lic *.json")])
        if not c:
            return
        try:
            d = ativar(c)
        except ErroFuncao as e:
            messagebox.showwarning("GoDocs", str(e), parent=pg)
            return
        status.set(f"Licença ativada: {d.get('empresa', '')}.")
        montar()
    b = ttk.Frame(pg)
    b.pack(fill="x")
    bt = ttk.Button(b, text="Ativar com arquivo de licença…", style="Grande.TButton", command=ativar_)
    bt.pack(side="left")
    ttk.Button(b, text="Atualizar situação", command=lambda: montar()).pack(side="left", padx=8)
    if not ATIVA:
        bt.state(["disabled"])
        tk.Label(pg, text="Este GoDocs é de uso livre: não precisa de licença.", fg="#475569", anchor="w").pack(fill="x", pady=(10, 0))
    pg.montar, pg.ativar = montar, ativar_
    montar()
    return pg


AJUDA = """
@licenca
P: Mostra se o app é de uso livre, se está no período de teste ou para qual empresa está licenciado.
1. Recebeu um arquivo de licença (.lic)? Clique em «Ativar com arquivo de licença…» e escolha o arquivo.
D: Quando o teste termina, ler PDFs, fazer cópia de segurança e atualizar continuam liberados; as outras funções pedem a licença.
D: A licença é conferida por assinatura digital: o arquivo não pode ser alterado.
- Ativar com arquivo de licença…: Escolhe o arquivo .lic recebido.
- Atualizar situação: Lê de novo a licença e os dias de teste que faltam.
"""
