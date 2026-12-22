"""Atualização do app pelas versões publicadas no GitHub. Nada é instalado sem você clicar.

A consulta é um acesso anônimo à página pública de versões; nenhum dado seu é enviado.
"""
from __future__ import annotations

import hashlib
import json
import os
import re
import sys
import time
import urllib.request

import config
import notificacoes
from versao import REPO, VERSAO

URL = f"https://api.github.com/repos/{REPO}/releases/latest"


class ErroAtualizacao(ValueError):
    pass


def numeros(v: str) -> tuple[int, ...]:
    n = tuple(int(x) for x in re.findall(r"\d+", v or "")[:4])
    return n + (0,) * (4 - len(n))


def consultar(url: str = URL, espera: int = 12) -> dict:
    """{"versao", "nova" (bool), "notas", "pagina", "arquivo", "tamanho", "nome", "sha256"}"""
    try:
        req = urllib.request.Request(url, headers={"User-Agent": "GoDocs", "Accept": "application/vnd.github+json"})
        with urllib.request.urlopen(req, timeout=espera) as r:
            d = json.load(r)
    except Exception as e:  # noqa: BLE001
        raise ErroAtualizacao(f"Não consegui consultar as versões (sem internet ou site bloqueado): {e}") from None
    ass = d.get("assets") or []
    quer = ".exe" if _unico() else ".zip"
    a = next((x for x in ass if x["name"].lower().endswith(quer)), None) or next((x for x in ass if x["name"].lower().endswith(".exe")), {})
    v = d.get("tag_name", "")
    return {"versao": v.lstrip("vV"), "nova": numeros(v) > numeros(VERSAO), "notas": d.get("body") or "", "pagina": d.get("html_url", ""),
            "arquivo": a.get("browser_download_url", ""), "tamanho": a.get("size", 0), "nome": a.get("name", ""),
            "sha256": (a.get("digest") or "").removeprefix("sha256:")}


def _unico() -> bool:
    """Rodando como .exe único (dá para trocar sozinho) e não como pasta ou código-fonte."""
    return bool(getattr(sys, "frozen", False)) and not os.path.isdir(os.path.join(os.path.dirname(sys.executable), "_internal"))


def baixar(info: dict, pasta: str, progresso=None) -> str:
    """Baixa e confere o SHA-256 publicado pelo GitHub. Arquivo incompleto ou diferente é apagado."""
    if not info["arquivo"]:
        raise ErroAtualizacao("Esta versão não tem arquivo para baixar.")
    if not info["arquivo"].startswith(f"https://github.com/{REPO}/") and not info.get("_teste"):
        raise ErroAtualizacao("O endereço do arquivo não é do projeto oficial.")
    nome = re.sub(r"[^\w.\-]+", "_", f"{os.path.splitext(info['nome'])[0]}-{info['versao']}{os.path.splitext(info['nome'])[1]}")
    destino = os.path.join(pasta, nome)
    tmp = destino + ".baixando"
    h, n = hashlib.sha256(), 0
    try:
        req = urllib.request.Request(info["arquivo"], headers={"User-Agent": "GoDocs"})
        with urllib.request.urlopen(req, timeout=30) as r, open(tmp, "wb") as f:
            while b := r.read(1 << 18):
                f.write(b)
                h.update(b)
                n += len(b)
                if progresso:
                    progresso(n, info["tamanho"])
        if info["tamanho"] and n != info["tamanho"]:
            raise ErroAtualizacao("O arquivo chegou incompleto. Tente de novo.")
        if info["sha256"] and h.hexdigest() != info["sha256"].lower():
            raise ErroAtualizacao("O arquivo baixado é diferente do publicado e foi descartado. Tente de novo mais tarde.")
        os.replace(tmp, destino)
    except OSError as e:
        raise ErroAtualizacao(f"Não consegui baixar: {e}") from None
    finally:
        if os.path.exists(tmp):
            os.remove(tmp)
    return destino


def pasta_versoes() -> str:
    p = os.path.join(config.pasta_config(), "versoes")
    os.makedirs(p, exist_ok=True)
    return p


def anterior() -> dict | None:
    """A versão guardada antes da última atualização (para voltar atrás)."""
    meta = os.path.join(pasta_versoes(), "anterior.json")
    try:
        with open(meta, encoding="utf-8") as f:
            m = json.load(f)
        return m if os.path.isfile(m.get("exe", "")) else None
    except (OSError, ValueError):
        return None


def _guardar_anterior(exe: str, versao: str) -> None:
    import shutil
    destino = os.path.join(pasta_versoes(), "GoDocs-anterior.exe")
    shutil.copy2(exe, destino)
    with open(os.path.join(pasta_versoes(), "anterior.json"), "w", encoding="utf-8") as f:
        json.dump({"exe": destino, "versao": versao, "quando": time.strftime("%Y-%m-%d %H:%M")}, f)


def trocar(novo: str, atual: str | None = None, versao_atual: str = VERSAO) -> str:
    """Põe o .exe novo no lugar do atual. A versão atual fica guardada para «Voltar à versão anterior»; se a nova não
    abrir direito três vezes seguidas, o app volta sozinho. Desfaz se a troca der errado."""
    import shutil
    atual = atual or sys.executable
    antigo = atual + ".antigo"
    if os.path.exists(antigo):
        os.remove(antigo)
    _guardar_anterior(atual, versao_atual)
    os.rename(atual, antigo)              # o Windows permite renomear um .exe em uso
    try:
        shutil.copy2(novo, atual)
    except OSError:
        if os.path.exists(atual):
            os.remove(atual)
        os.rename(antigo, atual)
        raise
    config.gravar(atualizacao_pendente={"exe": atual, "tentativas": 0, "de": versao_atual})
    return atual


def voltar_anterior(atual: str | None = None) -> str:
    """Troca o programa pela versão guardada antes da última atualização."""
    import shutil
    a = anterior()
    if not a:
        raise ErroAtualizacao("Não há versão anterior guardada neste computador.")
    atual = atual or sys.executable
    antigo = atual + ".antigo"
    if os.path.exists(antigo):
        os.remove(antigo)
    os.rename(atual, antigo)
    try:
        shutil.copy2(a["exe"], atual)
    except OSError:
        if os.path.exists(atual):
            os.remove(atual)
        os.rename(antigo, atual)
        raise
    config.gravar(atualizacao_pendente=None, versao_pulada=VERSAO)
    return atual


def conferir_inicio() -> str | None:
    """Chamado ao abrir, antes da janela. Conta as tentativas de abrir a versão nova; na 3ª sem sucesso, volta à anterior.
    Devolve o caminho do programa restaurado (para abrir) ou None."""
    p = config.ler().get("atualizacao_pendente")
    if not p:
        return None
    n = int(p.get("tentativas", 0)) + 1
    if n >= 3 and anterior():
        try:
            return voltar_anterior(p.get("exe"))
        except (OSError, ErroAtualizacao):
            config.gravar(atualizacao_pendente=None)
            return None
    config.gravar(atualizacao_pendente=dict(p, tentativas=n))
    return None


def confirmar_ok() -> None:
    """A versão nova abriu e funcionou alguns segundos: a atualização deu certo."""
    if config.ler().get("atualizacao_pendente"):
        config.gravar(atualizacao_pendente=None)


def limpar_antigo() -> None:
    if getattr(sys, "frozen", False):
        try:
            os.remove(sys.executable + ".antigo")
        except OSError:
            pass


def ligada() -> bool:
    return config.ler().get("buscar_atualizacao", True)


def _verificar() -> list[dict]:
    c = config.ler()
    if not ligada() or time.time() - c.get("atualizacao_vista", 0) < 86400:
        return []
    config.gravar(atualizacao_vista=time.time())
    i = consultar()
    if not i["nova"] or i["versao"] == c.get("versao_pulada"):     # versão que deu problema e foi desfeita: não insiste
        return []
    return [{"tipo": "atualizacao", "titulo": f"Versão {i['versao']} disponível", "texto": "Clique para ver o que mudou e atualizar.",
             "chave": "atualizar", "id_unico": f"versao:{i['versao']}"}]


notificacoes.registrar_verificador("atualizacao", _verificar)

AJUDA = """
@atualizar
P: Mostra a versão do app e traz a nova quando houver, sem precisar procurar na internet.
1. Clique em Procurar nova versão.
2. Leia o que mudou e clique em Baixar.
3. Se aparecer «Atualizar agora», o app troca a versão e abre de novo. Seus dados continuam os mesmos.
D: A consulta é feita uma vez por dia na página pública do projeto; nenhum dado seu é enviado. Desmarque a opção se não quiser.
D: O arquivo baixado é conferido com o código publicado; se vier diferente, é descartado.
D: O antivírus da empresa pode bloquear programas novos. Nesse caso, peça ao setor de informática.
- Procurar nova versão: Consulta a última versão publicada.
- Baixar: Salva a nova versão na pasta Downloads.
- Atualizar agora: Troca este programa pela versão baixada e abre de novo.
- Procurar sozinho uma vez por dia: Avisa no sino quando sair versão nova.
- Voltar à versão anterior: Se a versão nova der problema, volta para a que você usava antes da última atualização.
D: Se a versão nova não conseguir abrir três vezes seguidas, o app volta sozinho para a anterior.
"""


def tela(pai, status):
    import threading
    import tkinter as tk
    from tkinter import messagebox, ttk

    import recursos
    from ui_ferramentas import TITULO
    pg = ttk.Frame(pai, padding=24)
    cab = tk.Frame(pg)
    cab.pack(fill="x")
    try:
        pg.ic = recursos.imagem_tk("icone64.png")
        tk.Label(cab, image=pg.ic).pack(side="left", padx=(0, 14))
    except Exception:  # noqa: BLE001
        pass
    t = tk.Frame(cab)
    t.pack(side="left")
    tk.Label(t, text="GoDocs", font=("Segoe UI", 16, "bold")).pack(anchor="w")
    tk.Label(t, text=f"Versão {VERSAO}", fg="#475569", font=("Segoe UI", 11)).pack(anchor="w")
    v = tk.BooleanVar(value=ligada())
    ttk.Checkbutton(pg, text="Procurar sozinho uma vez por dia", variable=v,
                    command=lambda: config.gravar(buscar_atualizacao=v.get())).pack(anchor="w", pady=(16, 6))
    b = ttk.Frame(pg)
    b.pack(anchor="w")
    b1 = ttk.Button(b, text="Procurar nova versão", style="Grande.TButton")
    b1.pack(side="left")
    b2 = ttk.Button(b, text="Baixar", state="disabled")
    b2.pack(side="left", padx=8)
    b3 = ttk.Button(b, text="Atualizar agora", state="disabled")
    b3.pack(side="left")
    ant = anterior()
    b4 = ttk.Button(b, text=f"Voltar à versão anterior ({ant['versao']})" if ant else "Voltar à versão anterior",
                    state="normal" if ant and getattr(sys, "frozen", False) else "disabled")
    b4.pack(side="left", padx=(16, 0))
    barra = ttk.Progressbar(pg, length=420)
    lbl = tk.Label(pg, fg="#1e3a5f", font=("Segoe UI", 11, "bold"), anchor="w", justify="left", wraplength=900)
    lbl.pack(fill="x", pady=(14, 6))
    notas = tk.Text(pg, height=14, wrap="word", font=("Segoe UI", 10), relief="flat", bg="#f8fafc", padx=12, pady=10, state="disabled")
    notas.pack(fill="both", expand=True)
    pg.info, pg.baixado = None, ""

    def fundo(f, fim):
        def alvo():
            try:
                r, e = f(), None
            except Exception as x:  # noqa: BLE001
                r, e = None, x
            try:
                pg.after(0, lambda: fim(r, e))
            except RuntimeError:
                pass
        threading.Thread(target=alvo, daemon=True).start()

    def procurar():
        lbl.configure(text="Procurando…")
        b1.configure(state="disabled")

        def fim(i, e):
            b1.configure(state="normal")
            if e:
                lbl.configure(text=str(e))
                return
            pg.info = i
            lbl.configure(text=f"Nova versão {i['versao']} disponível ({i['tamanho'] / 1e6:.0f} MB)." if i["nova"] else
                          "Você já está com a versão mais nova.")
            notas.configure(state="normal")
            notas.delete("1.0", "end")
            notas.insert("1.0", i["notas"])
            notas.configure(state="disabled")
            b2.configure(state="normal" if i["nova"] and i["arquivo"] else "disabled")
        fundo(consultar, fim)

    def baixar_():
        pasta = os.path.join(os.path.expanduser("~"), "Downloads")
        pasta = pasta if os.path.isdir(pasta) else os.path.expanduser("~")
        b2.configure(state="disabled")
        barra.pack(anchor="w", before=lbl, pady=6)

        def prog(n, tot):
            pg.after(0, lambda: barra.configure(value=n * 100 / tot if tot else 0))

        def fim(c, e):
            barra.pack_forget()
            if e:
                b2.configure(state="normal")
                lbl.configure(text=str(e))
                return
            pg.baixado = c
            lbl.configure(text=f"Baixado e conferido: {c}" + ("" if _unico() else "\nDescompacte e abra a versão nova no lugar da antiga."))
            b3.configure(state="normal" if _unico() and c.lower().endswith(".exe") else "disabled")
        fundo(lambda: baixar(pg.info, pasta, prog), fim)

    def atualizar():
        if not messagebox.askyesno(TITULO, "O app vai fechar e abrir na versão nova. Salve seus trabalhos antes.\n\nContinuar?"):
            return
        try:
            alvo = trocar(pg.baixado)
        except OSError as e:
            messagebox.showwarning(TITULO, f"Não consegui trocar o programa nesta pasta:\n{e}\n\nFeche o app e abra o arquivo baixado.")
            return
        os.startfile(alvo)
        pg.winfo_toplevel().destroy()
    def voltar():
        a = anterior()
        if not a or not messagebox.askyesno(TITULO, f"Voltar para a versão {a['versao']} (guardada em {a['quando']})?\n\n"
                                            "O app vai fechar e abrir na versão anterior. Seus dados continuam os mesmos."):
            return
        try:
            alvo = voltar_anterior()
        except (OSError, ErroAtualizacao) as e:
            messagebox.showwarning(TITULO, f"Não consegui voltar:\n{e}")
            return
        os.startfile(alvo)
        pg.winfo_toplevel().destroy()
    b1.configure(command=procurar)
    b2.configure(command=baixar_)
    b3.configure(command=atualizar)
    b4.configure(command=voltar)
    pg.procurar, pg.lbl = procurar, lbl
    return pg
