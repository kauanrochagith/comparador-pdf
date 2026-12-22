"""Busca anexos (PDF, XML de NF-e, Excel…) nos e-mails do Outlook instalado neste computador e salva numa
pasta — que pode ser a Entrada da Pasta automática. Só lê: não apaga, não move e não marca e-mails.

Usa o Outlook clássico (COM). Os e-mails já baixados são lembrados para não baixar de novo."""
from __future__ import annotations

import datetime as dt
import json
import os
import re

EXTS_PADRAO = (".pdf", ".xml", ".xlsx", ".docx", ".ofx")


class ErroOutlook(RuntimeError):
    pass


def _memoria_arq() -> str:
    import config
    return os.path.join(config.pasta_config(), "outlook_baixados.json")


def _memoria() -> set:
    try:
        with open(_memoria_arq(), encoding="utf-8") as f:
            return set(json.load(f))
    except (OSError, ValueError):
        return set()


def _lembrar(ids: set) -> None:
    lst = list(ids)[-20000:]
    with open(_memoria_arq(), "w", encoding="utf-8") as f:
        json.dump(lst, f)


def _namespace():
    try:
        import pythoncom
        import win32com.client
        pythoncom.CoInitialize()
        app = win32com.client.Dispatch("Outlook.Application")
        return app.GetNamespace("MAPI")
    except Exception as e:  # noqa: BLE001
        raise ErroOutlook("Não foi possível abrir o Outlook neste computador (é preciso o Outlook clássico "
                          f"instalado e configurado). Detalhe: {e}") from None


def pastas(ns=None) -> list[str]:
    """Nomes das pastas de e-mail (para o usuário escolher)."""
    ns = ns or _namespace()
    out = []

    def anda(f, prefixo=""):
        nome = f"{prefixo}{f.Name}"
        out.append(nome)
        for sub in f.Folders:
            anda(sub, nome + "/")
    for loja in ns.Folders:
        anda(loja)
    return out


def _achar_pasta(ns, caminho: str | None):
    if not caminho:
        return ns.GetDefaultFolder(6)       # 6 = Caixa de Entrada
    partes = caminho.split("/")
    atual = next((f for f in ns.Folders if f.Name == partes[0]), None)
    for p in partes[1:]:
        if atual is None:
            break
        atual = next((f for f in atual.Folders if f.Name == p), None)
    if atual is None:
        raise ErroOutlook(f"Pasta do Outlook não encontrada: {caminho}")
    return atual


def _nome_livre(pasta: str, nome: str) -> str:
    nome = re.sub(r'[<>:"/\\|?*]', "_", nome).strip() or "anexo"
    base, ext = os.path.splitext(nome)
    d, k = os.path.join(pasta, nome), 2
    while os.path.exists(d):
        d = os.path.join(pasta, f"{base} ({k}){ext}")
        k += 1
    return d


def baixar_anexos(destino: str, dias: int = 7, remetente: str = "", assunto: str = "",
                  exts=EXTS_PADRAO, pasta_outlook: str | None = None, ns=None, lembrar: bool = True) -> list[str]:
    """Salva os anexos dos e-mails recebidos nos últimos `dias`. Retorna os arquivos salvos."""
    os.makedirs(destino, exist_ok=True)
    ns = ns or _namespace()
    pasta = _achar_pasta(ns, pasta_outlook)
    itens = pasta.Items
    try:
        itens.Sort("[ReceivedTime]", True)
    except Exception:  # noqa: BLE001
        pass
    limite = dt.datetime.now() - dt.timedelta(days=dias)
    vistos = _memoria() if lembrar else set()
    salvos = []
    rem, ass = remetente.lower().strip(), assunto.lower().strip()
    for msg in itens:
        try:
            quando = msg.ReceivedTime
            quando = dt.datetime(quando.year, quando.month, quando.day, quando.hour, quando.minute)
        except Exception:  # noqa: BLE001
            continue
        if quando < limite:
            break
        if getattr(msg, "Class", 43) != 43:          # 43 = e-mail
            continue
        de = f"{getattr(msg, 'SenderName', '')} {getattr(msg, 'SenderEmailAddress', '')}".lower()
        if rem and rem not in de:
            continue
        if ass and ass not in (getattr(msg, "Subject", "") or "").lower():
            continue
        for i in range(1, msg.Attachments.Count + 1):
            an = msg.Attachments.Item(i)
            nome = an.FileName or ""
            if not nome.lower().endswith(tuple(exts)):
                continue
            chave = f"{msg.EntryID}|{nome}"
            if chave in vistos:
                continue
            d = _nome_livre(destino, nome)
            an.SaveAsFile(d)
            salvos.append(d)
            vistos.add(chave)
    if lembrar:
        _lembrar(vistos)
    return salvos
