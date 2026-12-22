"""Cópia de segurança dos dados do app (histórico, cadastros, regras, preços, revisões, e-mails guardados…).

Cada cópia é um .zip com data e hora na pasta escolhida (pendrive, rede ou pasta sincronizada com a nuvem).
Pode ser automática (diária ou semanal, feita ao abrir o app) e guarda só as N mais recentes.
Dados protegidos por senha continuam cifrados dentro da cópia.
"""
from __future__ import annotations

import datetime as dt
import json
import os
import zipfile

import config

MANIFESTO = "godocs_copia.json"
FORA_EXT = (".tmp", ".danificado", ".lock", ".trava")
FREQUENCIAS = {"Diária": 1, "Semanal": 7, "Desligada": 0}


class ErroCopia(ValueError):
    pass


def preferencias() -> dict:
    p = {"pasta": "", "frequencia": "Desligada", "manter": 10, "ultima": ""}
    p.update(config.ler().get("copia_seguranca") or {})
    return p


def gravar_preferencias(**kw) -> dict:
    p = preferencias()
    p.update(kw)
    if p["frequencia"] not in FREQUENCIAS:
        raise ErroCopia("Escolha a frequência: Diária, Semanal ou Desligada.")
    if p["frequencia"] != "Desligada" and not p["pasta"]:
        raise ErroCopia("Escolha a pasta onde as cópias serão guardadas.")
    try:
        p["manter"] = max(1, int(p["manter"]))
    except (TypeError, ValueError):
        raise ErroCopia("«Guardar as últimas» precisa ser um número.") from None
    config.gravar(copia_seguranca=p)
    return p


def _origens() -> list[tuple[str, str]]:
    """[(pasta, prefixo no zip)]: a pasta deste computador e, se for outra, a pasta da equipe."""
    local = config.pasta_config()
    out = [(local, "computador")]
    dados = config.pasta_dados()
    if os.path.normcase(os.path.abspath(dados)) != os.path.normcase(os.path.abspath(local)):
        out.append((dados, "equipe"))
    return out


def fazer(pasta_destino: str, manter: int = 10, motivo: str = "manual") -> str:
    if not pasta_destino:
        raise ErroCopia("Escolha a pasta onde a cópia será guardada.")
    os.makedirs(pasta_destino, exist_ok=True)
    origem_local = os.path.normcase(os.path.abspath(config.pasta_config()))
    if os.path.normcase(os.path.abspath(pasta_destino)).startswith(origem_local):
        raise ErroCopia("A cópia não pode ficar dentro da própria pasta de dados do app. Escolha outra pasta "
                        "(de preferência um pendrive, a rede ou uma pasta sincronizada com a nuvem).")
    base = f"GoDocs-copia-{dt.datetime.now():%Y-%m-%d_%H%M%S}"
    destino, i = os.path.join(pasta_destino, base + ".zip"), 1
    while os.path.exists(destino) or os.path.exists(destino + ".tmp"):
        i += 1
        destino = os.path.join(pasta_destino, f"{base}-{i}.zip")
    tmp = destino + ".tmp"
    arquivos = 0
    with zipfile.ZipFile(tmp, "w", zipfile.ZIP_DEFLATED) as z:
        for pasta, pref in _origens():
            for raiz, dirs, nomes in os.walk(pasta):
                dirs[:] = [d for d in dirs if d not in ("__pycache__",)]
                for n in nomes:
                    if n.endswith(FORA_EXT) or ".tmp" in n:
                        continue
                    c = os.path.join(raiz, n)
                    try:
                        z.write(c, os.path.join(pref, os.path.relpath(c, pasta)))
                        arquivos += 1
                    except OSError:
                        pass          # arquivo em uso por outro programa: segue com o resto
        z.writestr(MANIFESTO, json.dumps({"versao": 1, "quando": dt.datetime.now().isoformat(timespec="seconds"),
                                          "computador": os.environ.get("COMPUTERNAME", ""), "motivo": motivo,
                                          "arquivos": arquivos, "partes": [p for _, p in _origens()]}, ensure_ascii=False))
    os.replace(tmp, destino)
    limpar_antigas(pasta_destino, manter)
    return destino


def copias(pasta: str) -> list[dict]:
    out = []
    if not pasta or not os.path.isdir(pasta):
        return out
    for n in os.listdir(pasta):
        if n.startswith("GoDocs-copia-") and n.endswith(".zip"):
            c = os.path.join(pasta, n)
            try:
                with zipfile.ZipFile(c) as z:
                    m = json.loads(z.read(MANIFESTO))
            except (OSError, KeyError, ValueError, zipfile.BadZipFile):
                m = {"quando": "", "arquivos": "?", "motivo": "danificada"}
            out.append({"arquivo": c, "nome": n, "tamanho": os.path.getsize(c), "_t": os.path.getmtime(c), **m})
    return sorted(out, key=lambda x: (x["_t"], x["nome"]), reverse=True)


def limpar_antigas(pasta: str, manter: int) -> int:
    lst = copias(pasta)
    apagadas = 0
    for c in lst[max(1, manter):]:
        if c.get("motivo") == "antes de restaurar":
            continue
        try:
            os.remove(c["arquivo"])
            apagadas += 1
        except OSError:
            pass
    return apagadas


def restaurar(arquivo_zip: str, equipe: bool = False, pasta_seguranca: str = "") -> dict:
    """Volta os dados de uma cópia. Antes, guarda uma cópia do estado atual («antes de restaurar»).
    equipe=True também devolve a parte da pasta da equipe (afeta todos que usam a pasta)."""
    try:
        z = zipfile.ZipFile(arquivo_zip)
    except (OSError, zipfile.BadZipFile):
        raise ErroCopia("Este arquivo não é uma cópia de segurança do GoDocs (ou está danificado).") from None
    with z:
        if MANIFESTO not in z.namelist():
            raise ErroCopia("Este arquivo não é uma cópia de segurança do GoDocs.")
        ruim = z.testzip()
        if ruim:
            raise ErroCopia(f"A cópia está danificada (problema em {ruim}). Escolha outra.")
        seg = pasta_seguranca or os.path.dirname(os.path.abspath(arquivo_zip))
        antes = fazer(seg, manter=10 ** 6, motivo="antes de restaurar")
        destinos = dict((p, d) for d, p in _origens())
        n = 0
        for info in z.infolist():
            if info.filename == MANIFESTO or info.is_dir():
                continue
            pref, _, rel = info.filename.replace("\\", "/").partition("/")
            if pref == "equipe" and not equipe:
                continue
            base = destinos.get(pref) or (config.pasta_config() if pref == "computador" else None)
            if not base or ".." in rel.split("/"):
                continue
            alvo = os.path.join(base, *rel.split("/"))
            os.makedirs(os.path.dirname(alvo), exist_ok=True)
            tmp = alvo + ".restaurando.tmp"
            with z.open(info) as src, open(tmp, "wb") as dst:
                dst.write(src.read())
            os.replace(tmp, alvo)
            n += 1
    return {"arquivos": n, "antes": antes}


def _verificar() -> list[dict]:
    """Chamado ao abrir o app (sino): faz a cópia automática quando chegou a hora."""
    p = preferencias()
    dias = FREQUENCIAS.get(p["frequencia"], 0)
    if not dias or not p["pasta"]:
        return []
    if p["ultima"]:
        try:
            if dt.datetime.now() - dt.datetime.fromisoformat(p["ultima"]) < dt.timedelta(days=dias):
                return []
        except ValueError:
            pass
    try:
        c = fazer(p["pasta"], p["manter"], "automática")
    except Exception as e:  # noqa: BLE001
        return [{"id_unico": f"copia-erro-{dt.date.today()}", "tipo": "sistema", "titulo": "A cópia de segurança falhou",
                 "texto": f"{e}. Confira se a pasta {p['pasta']} está disponível (pendrive conectado, rede no ar).",
                 "chave": "copia_seguranca", "urgente": True}]
    gravar_preferencias(ultima=dt.datetime.now().isoformat(timespec="seconds"))
    return [{"id_unico": f"copia-ok-{dt.date.today()}", "tipo": "sistema", "titulo": "Cópia de segurança feita",
             "texto": os.path.basename(c), "chave": "copia_seguranca"}]


def _problemas_dados() -> list[dict]:
    """Verificação dos dados ao abrir o app: arquivos danificados voltam da última cópia boa."""
    import cripto
    consertados = cripto.verificar([config.pasta_config(), config.pasta_dados()])
    todos = list(dict.fromkeys(consertados + cripto.problemas))
    cripto.problemas.clear()
    return [{"id_unico": f"dados-{dt.datetime.now():%Y%m%d%H%M}-{i}", "tipo": "sistema", "titulo": "Dados consertados",
             "texto": t, "chave": "copia_seguranca", "urgente": True} for i, t in enumerate(todos)][:10]


import notificacoes  # noqa: E402

notificacoes.registrar_verificador("copia_seguranca", _verificar)
notificacoes.registrar_verificador("dados_consertados", _problemas_dados)
