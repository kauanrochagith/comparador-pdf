"""Histórico das conferências com trilha de auditoria.

Cada registro guarda quando, quem, o quê, o resultado e o SHA-256 de cada arquivo conferido e gerado.
Os registros são encadeados (cada "selo" inclui o selo anterior): se alguém editar ou apagar um
registro no meio, verificar_cadeia() aponta onde. Fica em <pasta de dados>\\historico.json, que pode
ser uma pasta de rede compartilhada pela equipe (ver config.py)."""
from __future__ import annotations

import datetime as dt
import hashlib
import json
import os
import threading

import config

LIMITE = 20000
_trava = threading.Lock()


def pasta_config() -> str:          # compatibilidade
    return config.pasta_config()


def _arquivo() -> str:
    return os.environ.get("COMPARADOR_HISTORICO") or os.path.join(config.pasta_dados(), "historico.json")


def sha256(caminho: str) -> str | None:
    try:
        h = hashlib.sha256()
        with open(caminho, "rb") as f:
            for bloco in iter(lambda: f.read(1 << 20), b""):
                h.update(bloco)
        return h.hexdigest()
    except OSError:
        return None


def _selo(ent: dict) -> str:
    sem = {k: v for k, v in ent.items() if k != "selo"}
    return hashlib.sha256(json.dumps(sem, ensure_ascii=False, sort_keys=True).encode("utf-8")).hexdigest()


def listar() -> list[dict]:
    import cripto
    try:
        dados = cripto.ler_json(_arquivo(), [])
        return dados if isinstance(dados, list) else []
    except cripto.PrecisaSenha:
        raise
    except (OSError, ValueError):
        return []


def registrar(tipo: str, arquivos: list[str], resultado: str, saidas: list[str] | None = None,
              problemas: int | None = None, detalhes: dict | None = None) -> None:
    """Acrescenta uma entrada. Nunca levanta erro (o histórico não pode atrapalhar o trabalho)."""
    try:
        arqs = [os.path.abspath(a) for a in arquivos if a]
        sais = [os.path.abspath(s) for s in (saidas or []) if s]
        ent = {"quando": dt.datetime.now().isoformat(timespec="seconds"), "tipo": tipo, "arquivos": arqs,
               "resultado": resultado, "problemas": problemas, "saidas": sais,
               "usuario": os.environ.get("USERNAME", ""), "computador": os.environ.get("COMPUTERNAME", ""),
               "hashes": {c: h for c in arqs + sais if os.path.isfile(c) and (h := sha256(c))}}
        if detalhes:
            ent["detalhes"] = detalhes
        try:
            import usuarios
            if setor := usuarios.setor_atual():
                ent["setor"] = setor
        except Exception:  # noqa: BLE001
            pass
        with _trava, config.trava("historico"):
            hist = listar()
            ent["anterior"] = hist[-1].get("selo", "") if hist else ""
            ent["selo"] = _selo(ent)
            hist.append(ent)
            hist = hist[-LIMITE:]
            import cripto
            cripto.gravar_json(_arquivo(), hist)
    except Exception:  # noqa: BLE001
        pass


def importar(entradas: list[dict]) -> int:
    """Acrescenta registros de outro histórico (mantendo datas e dados), re-selados na cadeia atual.
    Ignora os que já existem (mesma data, tipo e computador). Retorna quantos entraram."""
    with _trava, config.trava("historico"):
        hist = listar()
        chaves = {(e.get("quando"), e.get("tipo"), e.get("computador"), e.get("resultado")) for e in hist}
        n = 0
        for e in sorted(entradas, key=lambda x: x.get("quando", "")):
            k = (e.get("quando"), e.get("tipo"), e.get("computador"), e.get("resultado"))
            if k in chaves:
                continue
            novo = {kk: v for kk, v in e.items() if kk not in ("selo", "anterior")}
            novo["importado"] = True
            novo["anterior"] = hist[-1].get("selo", "") if hist else ""
            novo["selo"] = _selo(novo)
            hist.append(novo)
            chaves.add(k)
            n += 1
        import cripto
        cripto.gravar_json(_arquivo(), hist[-LIMITE:])
    return n


def limpar() -> None:
    """Esvazia o histórico. Os registros vão para a Lixeira do app (dá para recuperar por 90 dias)."""
    with _trava:
        hist = listar()
        if hist:
            import cadastros
            cadastros.jogar_na_lixeira("historico", "Histórico das conferências", [{"id": "historico", "registros": hist}])
        try:
            os.remove(_arquivo())
        except OSError:
            pass


def restaurar(item: dict) -> int:
    """Devolve registros que estavam na Lixeira (junta com os atuais, sem repetir, em ordem de data)."""
    with _trava, config.trava("historico"):
        atuais = listar()
        selos = {e.get("selo") for e in atuais}
        voltam = [e for e in item.get("registros", []) if e.get("selo") not in selos]
        todos = sorted(atuais + voltam, key=lambda e: e.get("quando", ""))[-LIMITE:]
        import cripto
        cripto.gravar_json(_arquivo(), todos)
        return len(voltam)


def verificar_cadeia(hist: list[dict] | None = None) -> list[str]:
    """Problemas de integridade (vazio = trilha íntegra)."""
    hist = listar() if hist is None else hist
    probs = []
    anterior = None
    for i, e in enumerate(hist, 1):
        if "selo" not in e:
            anterior = None
            continue               # registro antigo, de antes da auditoria
        if e.get("selo") != _selo(e):
            probs.append(f"Registro {i} ({e.get('quando', '?')}): conteúdo alterado depois de gravado.")
        if anterior is not None and e.get("anterior") not in (anterior, ""):     # "" = recomeço depois de limpar
            probs.append(f"Registro {i} ({e.get('quando', '?')}): falta registro antes dele ou a ordem foi mudada.")
        anterior = e.get("selo")
    return probs


def procurar_arquivo(caminho: str) -> list[dict]:
    """Registros em que um arquivo com EXATAMENTE este conteúdo foi conferido ou gerado (pelo SHA-256)."""
    h = sha256(caminho)
    if not h:
        return []
    return [e for e in listar() if h in (e.get("hashes") or {}).values()]


def filtrar(hist: list[dict], texto: str = "", tipo: str = "") -> list[dict]:
    t = texto.lower().strip()
    out = []
    for e in hist:
        if tipo and e.get("tipo") != tipo:
            continue
        if t and t not in " ".join([e.get("resultado", ""), e.get("tipo", ""), e.get("usuario", ""),
                                    json.dumps(e.get("detalhes", {}), ensure_ascii=False)]
                                   + e.get("arquivos", []) + e.get("saidas", [])).lower():
            continue
        out.append(e)
    return out


def exportar_xlsx(hist: list[dict], destino: str) -> None:
    from openpyxl import Workbook
    from openpyxl.styles import Font
    wb = Workbook()
    ws = wb.active
    ws.title = "Histórico"
    ws.append(["Data e hora", "Tipo", "Arquivos conferidos", "Resultado", "Problemas", "Arquivos gerados",
               "Usuário", "Computador", "SHA-256 dos arquivos", "Selo do registro"])
    for c in ws[1]:
        c.font = Font(bold=True)
    for e in reversed(hist):
        ws.append([e.get("quando", "").replace("T", " "), e.get("tipo", ""),
                   "\n".join(os.path.basename(a) for a in e.get("arquivos", [])), e.get("resultado", ""),
                   e.get("problemas"), "\n".join(e.get("saidas", [])), e.get("usuario", ""), e.get("computador", ""),
                   "\n".join(f"{os.path.basename(k)}: {v}" for k, v in (e.get("hashes") or {}).items()),
                   e.get("selo", "")])
    for col, w in zip("ABCDEFGHIJ", (19, 20, 40, 50, 10, 60, 14, 14, 70, 66)):
        ws.column_dimensions[col].width = w
    probs = verificar_cadeia(hist)
    wa = wb.create_sheet("Auditoria")
    wa.append(["Integridade da trilha", "ÍNTEGRA" if not probs else f"{len(probs)} problema(s)"])
    for p in probs:
        wa.append(["", p])
    wa.column_dimensions["A"].width = 24
    wa.column_dimensions["B"].width = 90
    wb.save(destino)
