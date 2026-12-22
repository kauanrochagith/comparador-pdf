"""Consulta de CNPJ (situação cadastral na Receita Federal) pela BrasilAPI — serviço público e gratuito.

Precisa de internet. Só o número do CNPJ consultado é enviado (nenhum outro dado do documento)."""
from __future__ import annotations

import json
import re
import time
import urllib.error
import urllib.request

URL = "https://brasilapi.com.br/api/cnpj/v1/{}"
_cache: dict[str, dict] = {}


class ErroConsulta(ValueError):
    pass


def consultar(cnpj: str, tentativas: int = 2) -> dict:
    import dados
    c = re.sub(r"[^0-9A-Za-z]", "", cnpj).upper()
    if not dados.cnpj_valido(c):
        raise ErroConsulta(f"CNPJ inválido: {cnpj}")
    if c in _cache:
        return _cache[c]
    req = urllib.request.Request(URL.format(c), headers={"User-Agent": "GoDocs/2.0", "Accept": "application/json"})
    for t in range(tentativas):
        try:
            with urllib.request.urlopen(req, timeout=15) as r:
                d = json.loads(r.read().decode("utf-8"))
            break
        except urllib.error.HTTPError as e:
            if e.code == 404:
                raise ErroConsulta(f"CNPJ {dados.formatar_cnpj(c)} não encontrado na Receita.") from None
            if e.code == 429 and t + 1 < tentativas:
                time.sleep(2)
                continue
            raise ErroConsulta(f"Serviço de consulta respondeu com erro {e.code}. Tente mais tarde.") from None
        except (urllib.error.URLError, TimeoutError, OSError):
            raise ErroConsulta("Sem conexão com a internet (ou o serviço de consulta está fora do ar).") from None
    end = ", ".join(x for x in (f"{d.get('descricao_tipo_de_logradouro', '')} {d.get('logradouro', '')}".strip(),
                                d.get("numero", ""), d.get("bairro", ""),
                                f"{d.get('municipio', '')}/{d.get('uf', '')}") if x and x != "/")
    out = {"cnpj": dados.formatar_cnpj(c), "razao_social": d.get("razao_social", ""),
           "nome_fantasia": d.get("nome_fantasia", ""), "situacao": d.get("descricao_situacao_cadastral", ""),
           "data_situacao": d.get("data_situacao_cadastral", ""), "abertura": d.get("data_inicio_atividade", ""),
           "atividade": f"{d.get('cnae_fiscal', '')} - {d.get('cnae_fiscal_descricao', '')}".strip(" -"),
           "porte": d.get("porte", "") or d.get("descricao_porte", ""), "endereco": end,
           "simples": "Sim" if d.get("opcao_pelo_simples") else ("Não" if d.get("opcao_pelo_simples") is False else "")}
    _cache[c] = out
    return out


def ativa(info: dict) -> bool:
    return (info.get("situacao") or "").upper() == "ATIVA"


def consultar_documento(caminho_ou_cnpjs, destino: str | None = None, progresso=None) -> tuple[str, list[dict]]:
    """Consulta os CNPJs de um documento (ou lista/texto de CNPJs). Retorna (resumo, resultados)."""
    import os

    import dados
    if isinstance(caminho_ou_cnpjs, str) and os.path.isfile(caminho_ou_cnpjs):
        import pymupdf
        with pymupdf.open(dados.texto_pdf(caminho_ou_cnpjs)) as d:
            texto = "\n".join(p.get_text() for p in d)
        if caminho_ou_cnpjs.lower().endswith(".xml"):
            texto += "\n" + open(caminho_ou_cnpjs, encoding="utf-8", errors="ignore").read()
        brutos = [m.group(1) for m in dados._RE_CNPJ.finditer(texto)] + re.findall(r"<CNPJ>(\d{14})</CNPJ>", texto)
    else:
        txt = caminho_ou_cnpjs if isinstance(caminho_ou_cnpjs, str) else "\n".join(caminho_ou_cnpjs)
        brutos = re.findall(r"[0-9A-Za-z]{2}\.?[0-9A-Za-z]{3}\.?[0-9A-Za-z]{3}/?[0-9A-Za-z]{4}-?\d{2}", txt)
    vistos, cnpjs = set(), []
    for b in brutos:
        c = re.sub(r"[^0-9A-Za-z]", "", b).upper()
        if c not in vistos and dados.cnpj_valido(c):
            vistos.add(c)
            cnpjs.append(c)
    if not cnpjs:
        raise ErroConsulta("Nenhum CNPJ válido encontrado.")
    res = []
    for i, c in enumerate(cnpjs):
        if progresso:
            progresso(i, len(cnpjs), c)
        try:
            res.append(consultar(c))
        except ErroConsulta as e:
            res.append({"cnpj": dados.formatar_cnpj(c), "erro": str(e)})
            if "internet" in str(e):
                break
        time.sleep(0.3)
    if destino:
        from openpyxl import Workbook
        from openpyxl.styles import Font, PatternFill
        wb = Workbook()
        ws = wb.active
        ws.title = "CNPJs"
        cab = ["CNPJ", "Razão social", "Nome fantasia", "Situação", "Desde", "Abertura", "Atividade principal",
               "Porte", "Simples", "Endereço", "Observação"]
        ws.append(cab)
        for c in ws[1]:
            c.font, c.fill = Font(bold=True), PatternFill("solid", fgColor="DDEBF7")
        for r in res:
            ws.append([r.get("cnpj"), r.get("razao_social"), r.get("nome_fantasia"), r.get("situacao"),
                       r.get("data_situacao"), r.get("abertura"), r.get("atividade"), r.get("porte"), r.get("simples"),
                       r.get("endereco"), r.get("erro", "")])
            if r.get("situacao"):
                ws.cell(ws.max_row, 4).fill = PatternFill("solid", fgColor="D6F5DC" if ativa(r) else "FAD4D4")
        for col, w in zip("ABCDEFGHIJK", (20, 40, 26, 12, 11, 11, 50, 14, 8, 60, 40)):
            ws.column_dimensions[col].width = w
        wb.save(destino)
    inativos = [r for r in res if r.get("situacao") and not ativa(r)]
    falhas = [r for r in res if r.get("erro")]
    txt = (f"{len(res)} CNPJ(s) consultado(s): {len(res) - len(inativos) - len(falhas)} ativo(s)"
           + (f", {len(inativos)} NÃO ATIVO(S)" if inativos else "") + (f", {len(falhas)} sem resposta" if falhas else "")
           + ".\n" + "\n".join(f"• {r['cnpj']} {r.get('razao_social', '')}: {r.get('situacao') or r.get('erro')}"
                               for r in res[:10]))
    return txt, res
