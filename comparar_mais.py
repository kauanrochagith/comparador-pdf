"""Mais formas de comparar: pastas de versões, linha do tempo, tabelas célula a célula, modelo aprovado × vários documentos,
três versões (original, a sua e a da outra parte), verificação do selo e limpeza antes de enviar."""
from __future__ import annotations

import difflib
import os
import re
import shutil
import zipfile

import comparador_core as core
import ferramenta_simples as F
from ferramenta_simples import Aba, C, ErroFuncao, Ferr, Resultado

EXT_DOC = (".pdf", ".docx", ".xlsx", ".xlsm", ".csv", ".txt")


def _pdf(caminho: str) -> str:
    import entradas
    return entradas.como_pdf(caminho)


def _cmp(a: str, b: str, ignorar_maiusc=True) -> core.Resultado:
    r = core.comparar(_pdf(a), _pdf(b), ignorar_maiusculas=ignorar_maiusc)
    core.marcar_movidos(r)
    return r


def _curto(t: str, n: int = 160) -> str:
    t = " ".join(str(t or "").split())
    return t if len(t) <= n else t[:n - 1] + "…"


def _pag(d) -> str:
    p = d.paginas_b or d.paginas_a
    return ", ".join(map(str, sorted(set(p))[:4]))


ROT = {"adicionado": "Incluído", "removido": "Retirado", "alterado": "Alterado", "movido": "Movido"}


# ------------------------------------------------------------------ 3. pastas de versões
_VERSAO = re.compile(r"(?i)[\s_\-.]*(\(\d+\)|v(ers[aã]o)?\s*\d+|rev(is[aã]o)?\s*\d+|final|novo|nova|antigo|antiga|atualizad[oa]|"
                     r"\d{4}[-_.]\d{2}[-_.]\d{2}|\d{2}[-_.]\d{2}[-_.]\d{4}|c[oó]pia)\s*$")


def nome_chave(arquivo: str) -> str:
    """Nome sem extensão e sem marcas de versão (v2, rev3, (1), final, data…)."""
    b = os.path.splitext(os.path.basename(arquivo))[0]
    ant = None
    while ant != b:
        ant, b = b, _VERSAO.sub("", b).strip()
    return re.sub(r"[\s_\-]+", " ", b).casefold().strip()


def _arquivos(pasta: str) -> list[str]:
    if not pasta or not os.path.isdir(pasta):
        raise ErroFuncao("Escolha as duas pastas.")
    return sorted(os.path.join(pasta, n) for n in os.listdir(pasta) if n.lower().endswith(EXT_DOC) and not n.startswith("~$"))


def pastas_versoes(v: dict) -> Resultado:
    va, vb = _arquivos(v["pasta_a"]), _arquivos(v["pasta_b"])
    if os.path.normcase(os.path.abspath(v["pasta_a"])) == os.path.normcase(os.path.abspath(v["pasta_b"])):
        raise ErroFuncao("Escolha duas pastas diferentes (a das versões antigas e a das novas).")
    ma, mb = {}, {}
    for a in va:
        ma.setdefault(nome_chave(a), a)
    for b in vb:
        mb.setdefault(nome_chave(b), b)
    resumo_aba = Aba("Arquivos", ["Documento", "Situação", "Diferenças", "Incluídos", "Retirados", "Alterados", "Arquivo antigo",
                                  "Arquivo novo"], [], inteiros=(2, 3, 4, 5))
    det = Aba("Diferenças", ["Documento", "Tipo", "Antes", "Depois", "Página (nova)"], [])
    iguais = alterados = 0
    for k in sorted(set(ma) | set(mb)):
        a, b = ma.get(k), mb.get(k)
        nome = os.path.basename(b or a)
        if not a or not b:
            resumo_aba.add([nome, "Só na pasta nova" if b else "Só na pasta antiga", None, None, None, None,
                            os.path.basename(a or ""), os.path.basename(b or "")], "aviso")
            continue
        try:
            r = _cmp(a, b, v.get("maiusculas", True))
        except Exception as e:  # noqa: BLE001
            resumo_aba.add([nome, f"Não deu para comparar: {e}", None, None, None, None, os.path.basename(a), os.path.basename(b)], "erro")
            continue
        cont = {t: sum(1 for d in r.diferencas if d.tipo == t) for t in ("adicionado", "removido", "alterado")}
        n = len(r.diferencas)
        if n:
            alterados += 1
        else:
            iguais += 1
        resumo_aba.add([nome, "Alterado" if n else "Igual", n, cont["adicionado"], cont["removido"], cont["alterado"],
                        os.path.basename(a), os.path.basename(b)], "erro" if n else "ok")
        for d in r.diferencas[:300]:
            det.add([nome, ROT.get(d.tipo, d.tipo), _curto(d.texto_a), _curto(d.texto_b), _pag(d)])
    so = len(resumo_aba.linhas) - iguais - alterados
    return Resultado(f"{iguais + alterados} documentos nas duas pastas: {alterados} alterados, {iguais} iguais • "
                     f"{so} só numa das pastas", [resumo_aba, det], problemas=alterados + so)


# ------------------------------------------------------------------ 4. linha do tempo
def _ordem_versao(arquivo: str):
    b = os.path.basename(arquivo)
    m = re.search(r"(?i)(?:v(?:ers[aã]o)?|rev(?:is[aã]o)?)\s*(\d+)", b)
    return (int(m.group(1)) if m else 10 ** 6, os.path.getmtime(arquivo), b)


def linha_tempo(v: dict) -> Resultado:
    arqs = list(v["arquivos"])
    if len(arqs) < 2:
        raise ErroFuncao("Escolha pelo menos duas versões do documento.")
    if v.get("ordem", "Pelo nome (v1, v2, rev3…)") != "Na ordem da lista":
        arqs.sort(key=_ordem_versao)
    import datetime as dt
    vers = Aba("Versões", ["Versão", "Arquivo", "Data do arquivo", "Mudanças desde a anterior", "Incluídos", "Retirados", "Alterados"],
               [], inteiros=(3, 4, 5, 6))
    mud = Aba("Mudanças", ["De", "Para", "Tipo", "Antes", "Depois", "Página"], [])
    serie = []
    vers.add(["v1", os.path.basename(arqs[0]), dt.datetime.fromtimestamp(os.path.getmtime(arqs[0])), None, None, None, None])
    for i in range(1, len(arqs)):
        r = _cmp(arqs[i - 1], arqs[i])
        c = {t: sum(1 for d in r.diferencas if d.tipo == t) for t in ("adicionado", "removido", "alterado")}
        vers.add([f"v{i + 1}", os.path.basename(arqs[i]), dt.datetime.fromtimestamp(os.path.getmtime(arqs[i])), len(r.diferencas),
                  c["adicionado"], c["removido"], c["alterado"]], "erro" if r.diferencas else "ok")
        serie.append(len(r.diferencas))
        for d in r.diferencas[:400]:
            mud.add([f"v{i}", f"v{i + 1}", ROT.get(d.tipo, d.tipo), _curto(d.texto_a), _curto(d.texto_b), _pag(d)])
    total = sum(serie)
    maior = max(range(len(serie)), key=lambda i: serie[i])
    return Resultado(f"{len(arqs)} versões • {total} mudanças no total • a maior mudança foi da v{maior + 1} para a v{maior + 2} "
                     f"({serie[maior]})", [vers, mud],
                     grafico=("barras", [f"v{i + 1}→v{i + 2}" for i in range(len(serie))], [("Mudanças", serie)], "Mudanças por versão"),
                     problemas=total)


# ------------------------------------------------------------------ 12. tabelas célula a célula
def _limpa(c) -> str:
    return " ".join(str(c if c is not None else "").split())


def _tabelas(arquivo: str) -> list[list[list[str]]]:
    import leitura
    out = []
    for _, g in leitura.grades(arquivo):
        g = [[_limpa(c) for c in l] for l in g if any(_limpa(c) for c in l)]
        if len(g) >= 2:
            out.append(g)
    if not out:
        raise ErroFuncao(f"Não achei tabela em «{os.path.basename(arquivo)}».")
    return out


def _num(t: str):
    import leitura
    return leitura.num(t) if re.search(r"\d", t or "") and not re.search(r"[A-Za-z]{2,}", t or "") else None


def _coluna_chave(cab: list[str], linhas: list[list[str]], pedido: str) -> int | None:
    if pedido:
        alvo = pedido.casefold().strip()
        for i, c in enumerate(cab):
            if c.casefold().strip() == alvo:
                return i
        raise ErroFuncao(f"Não achei a coluna «{pedido}» no cabeçalho: {', '.join(cab)}.")
    for i in range(len(cab)):
        vals = [l[i] for l in linhas if i < len(l) and l[i]]
        if vals and len(set(vals)) == len(vals) and len(vals) >= len(linhas) * 0.8 and any(
                k in cab[i].casefold() for k in ("cód", "cod", "item", "sku", "ref", "id", "nº", "num", "produto", "descri", "nome")):
            return i
    for i in range(len(cab)):
        vals = [l[i] for l in linhas if i < len(l) and l[i]]
        if vals and len(set(vals)) == len(vals) and len(vals) == len(linhas):
            return i
    return None


def tabelas_celulas(v: dict) -> Resultado:
    ta, tb = _tabelas(v["arquivo_a"]), _tabelas(v["arquivo_b"])
    tol = float(v.get("tolerancia") or 0)
    cel = Aba("Células diferentes", ["Tabela", "Linha", "Coluna", "Antes", "Depois", "Diferença", "Diferença %"], [], pct=(6,))
    novas = Aba("Linhas novas", ["Tabela", "Linha", "Conteúdo"], [])
    tiradas = Aba("Linhas retiradas", ["Tabela", "Linha", "Conteúdo"], [])
    for n in range(max(len(ta), len(tb))):
        if n >= len(ta) or n >= len(tb):
            for l in (tb if n >= len(ta) else ta)[n][1:]:
                (novas if n >= len(ta) else tiradas).add([n + 1, l[0] if l else "", " | ".join(l)], "aviso")
            continue
        ga, gb = ta[n], tb[n]
        cab_a, cab_b = ga[0], gb[0]
        ka = _coluna_chave(cab_a, ga[1:], v.get("chave", ""))
        kb = _coluna_chave(cab_b, gb[1:], v.get("chave", "")) if ka is not None else None
        if ka is not None and kb is not None:
            da = {l[ka]: l for l in ga[1:] if ka < len(l)}
            db = {l[kb]: l for l in gb[1:] if kb < len(l)}
            pares = [(k, da.get(k), db.get(k)) for k in list(dict.fromkeys(list(da) + list(db)))]
        else:
            pares = [(str(i + 1), ga[i + 1] if i + 1 < len(ga) else None, gb[i + 1] if i + 1 < len(gb) else None)
                     for i in range(max(len(ga), len(gb)) - 1)]
        # colunas casadas pelo nome do cabeçalho (ou posição)
        idx_b = {c.casefold(): j for j, c in enumerate(cab_b)}
        colunas = [(c, i, idx_b.get(c.casefold(), i if i < len(cab_b) else None)) for i, c in enumerate(cab_a)]
        for k, la, lb in pares:
            if la is None:
                novas.add([n + 1, k, " | ".join(lb)], "aviso")
                continue
            if lb is None:
                tiradas.add([n + 1, k, " | ".join(la)], "erro")
                continue
            for nome, i, j in colunas:
                x = la[i] if i < len(la) else ""
                y = lb[j] if j is not None and j < len(lb) else ""
                if x == y:
                    continue
                na, nb = _num(x), _num(y)
                if na is not None and nb is not None:
                    if abs(na - nb) <= tol + 1e-9:
                        continue
                    cel.add([n + 1, k, nome or f"Coluna {i + 1}", x, y, nb - na, (nb - na) / na if na else None], "erro")
                elif v.get("maiusculas", True) and x.casefold() == y.casefold():
                    continue
                else:
                    cel.add([n + 1, k, nome or f"Coluna {i + 1}", x, y, None, None], "aviso")
    tot = len(cel.linhas) + len(novas.linhas) + len(tiradas.linhas)
    return Resultado(f"{len(cel.linhas)} células diferentes • {len(novas.linhas)} linhas novas • {len(tiradas.linhas)} retiradas",
                     [cel, novas, tiradas], problemas=tot)


# ------------------------------------------------------------------ 13. modelo aprovado × vários
_PREENCHIDO = re.compile(r"\d[\d.,/:-]*|R\$")


def _frases(arquivo: str) -> list[str]:
    import pymupdf
    with pymupdf.open(_pdf(arquivo)) as d:
        txt = "\n".join(p.get_text() for p in d)
    txt = re.sub(r"-\n(?=\w)", "", txt)
    txt = re.sub(r"\s*\n\s*", " ", txt)
    partes = re.split(r"(?<=[.;:!?])\s+(?=[A-ZÁÉÍÓÚÂÊÔÃÕÇ0-9\"“(])", txt)
    return [p.strip() for p in partes if len(p.strip()) > 3]


def _sem_preenchido(f: str) -> str:
    return " ".join(_PREENCHIDO.sub("#", f).casefold().split())


def modelo_varios(v: dict) -> Resultado:
    modelo = v["modelo"]
    docs = [d for d in v["arquivos"] if os.path.abspath(d) != os.path.abspath(modelo)]
    if not docs:
        raise ErroFuncao("Escolha os documentos que devem seguir o modelo.")
    ign = v.get("ignorar_preenchidos", True)
    fm = _frases(modelo)
    km = [_sem_preenchido(f) if ign else " ".join(f.casefold().split()) for f in fm]
    res = Aba("Documentos", ["Documento", "Igual ao modelo", "Trechos mudados", "Trechos a mais", "Trechos faltando", "Situação"], [],
              pct=(1,), inteiros=(2, 3, 4))
    det = Aba("O que mudou", ["Documento", "Tipo", "No modelo", "No documento"], [])
    fora = 0
    for d in docs:
        try:
            fd = _frases(d)
        except Exception as e:  # noqa: BLE001
            res.add([os.path.basename(d), None, None, None, None, f"Não deu para ler: {e}"], "erro")
            continue
        kd = [_sem_preenchido(f) if ign else " ".join(f.casefold().split()) for f in fd]
        sm = difflib.SequenceMatcher(None, km, kd, autojunk=False)
        mud = mais = falta = 0
        for op, i1, i2, j1, j2 in sm.get_opcodes():
            if op == "equal":
                continue
            if op == "replace":
                mud += max(i2 - i1, j2 - j1)
                for a, b in zip(range(i1, i2), range(j1, j2)):
                    det.add([os.path.basename(d), "Mudado", _curto(fm[a], 220), _curto(fd[b], 220)], "erro")
                for a in range(i1 + (j2 - j1), i2):
                    det.add([os.path.basename(d), "Faltando", _curto(fm[a], 220), ""], "erro")
                for b in range(j1 + (i2 - i1), j2):
                    det.add([os.path.basename(d), "A mais", "", _curto(fd[b], 220)], "aviso")
            elif op == "delete":
                falta += i2 - i1
                for a in range(i1, i2):
                    det.add([os.path.basename(d), "Faltando", _curto(fm[a], 220), ""], "erro")
            elif op == "insert":
                mais += j2 - j1
                for b in range(j1, j2):
                    det.add([os.path.basename(d), "A mais", "", _curto(fd[b], 220)], "aviso")
        ok = not (mud or mais or falta)
        fora += not ok
        res.add([os.path.basename(d), sm.ratio(), mud, mais, falta, "Segue o modelo" if ok else "Diferente do modelo"],
                "ok" if ok else "erro")
    return Resultado(f"{len(docs)} documentos conferidos contra o modelo «{os.path.basename(modelo)}»: {len(docs) - fora} seguem o "
                     f"modelo, {fora} têm diferenças" + (" (valores, datas e números preenchidos não contam)" if ign else ""),
                     [res, det], problemas=fora)


# ------------------------------------------------------------------ 14. três versões
def tres_versoes(v: dict) -> Resultado:
    fo, fe, fo2 = _frases(v["original"]), _frases(v["minha"]), _frases(v["outra"])
    k = lambda lst: [" ".join(f.casefold().split()) for f in lst]  # noqa: E731
    ko, ke, kx = k(fo), k(fe), k(fo2)

    def mudancas(kb):
        """{índice no original: (op, trecho novo)} e inserções {índice: [trechos]}"""
        out, ins = {}, {}
        for op, i1, i2, j1, j2 in difflib.SequenceMatcher(None, ko, kb, autojunk=False).get_opcodes():
            if op == "equal":
                continue
            if i1 == i2:
                ins.setdefault(i1, []).extend(range(j1, j2))
            for n, i in enumerate(range(i1, i2)):
                j = j1 + n
                out[i] = ("mudou", j) if j < j2 else ("tirou", None)
            if op == "replace" and j2 - j1 > i2 - i1:
                ins.setdefault(i2, []).extend(range(j1 + (i2 - i1), j2))
        return out, ins
    me, ie = mudancas(ke)
    mx, ix = mudancas(kx)
    a = Aba("Comparação das três", ["Situação", "Original", "Sua versão", "Versão da outra parte"], [])
    deles = minhas = conflitos = desfeitas = 0
    for i, f in enumerate(fo):
        for lado, ins, fonte in (("Você incluiu", ie, fe), ("A outra parte incluiu", ix, fo2)):
            for j in ins.get(i, []):
                if lado.startswith("A outra"):
                    deles += 1
                    a.add([lado, "", "", _curto(fonte[j], 200)], "aviso")
                else:
                    minhas += 1
                    a.add([lado, "", _curto(fonte[j], 200), ""], "info")
        e, x = me.get(i), mx.get(i)
        te = fe[e[1]] if e and e[1] is not None else ""
        tx = fo2[x[1]] if x and x[1] is not None else ""
        if e and x:
            if " ".join(te.casefold().split()) == " ".join(tx.casefold().split()):
                a.add(["Os dois mudaram igual", _curto(f, 200), _curto(te, 200), _curto(tx, 200)], "ok")
            else:
                conflitos += 1
                a.add(["CONFLITO: os dois mudaram diferente", _curto(f, 200), _curto(te, 200), _curto(tx, 200)], "erro")
        elif x:
            deles += 1
            a.add(["Só a outra parte mudou" if x[0] == "mudou" else "A outra parte retirou", _curto(f, 200), _curto(f, 200),
                   _curto(tx, 200)], "aviso")
        elif e:
            minhas += 1
            a.add(["Só você mudou" if e[0] == "mudou" else "Você retirou", _curto(f, 200), _curto(te, 200), _curto(f, 200)], "info")
    for lado, ins, fonte in (("Você incluiu", ie, fe), ("A outra parte incluiu", ix, fo2)):
        for j in ins.get(len(fo), []):
            (a.add([lado, "", "", _curto(fonte[j], 200)], "aviso") if lado.startswith("A outra") else
             a.add([lado, "", _curto(fonte[j], 200), ""], "info"))
            if lado.startswith("A outra"):
                deles += 1
            else:
                minhas += 1
    # mudanças suas que sumiram na versão da outra parte (ela partiu do original, não da sua)
    for i, e in me.items():
        if i not in mx and e[0] == "mudou":
            desfeitas += 1
    return Resultado(f"A outra parte fez {deles} mudanças • você fez {minhas} • {conflitos} conflitos (os dois mexeram no mesmo trecho)"
                     + (f"\n⚠ {desfeitas} mudanças suas não estão na versão da outra parte (ela pode ter partido do original)."
                        if desfeitas else ""), [a], problemas=deles + conflitos)


# ------------------------------------------------------------------ 7. verificar selo
def verificar_selo(v: dict) -> Resultado:
    import revisao
    ok, msgs = revisao.verificar_selo(v["relatorio"], list(v.get("arquivos") or []))
    a = Aba("Verificação", ["Resultado"], [])
    for m in msgs:
        a.add([m], "ok" if ok else ("erro" if any(p in m for p in ("ALTERADO", "não", "NÃO", "diferente")) else None))
    return Resultado(("✔ Selo íntegro" if ok else "✖ Atenção: o selo não confere") + "\n" + (msgs[0] if msgs else ""), [a],
                     problemas=0 if ok else 1)


# ------------------------------------------------------------------ 34. limpar antes de enviar
def _limpar_pdf(origem: str, destino: str, anotacoes: bool) -> list[str]:
    import pymupdf
    feito = []
    with pymupdf.open(origem) as d:
        if d.needs_pass:
            raise ErroFuncao(f"«{os.path.basename(origem)}» tem senha. Desbloqueie antes.")
        md = {k: v for k, v in (d.metadata or {}).items() if v and k not in ("format", "encryption")}
        if md:
            feito.append("Propriedades: " + ", ".join(f"{k}={_curto(v, 40)}" for k, v in md.items()))
        n_an = sum(1 for p in d for _ in (p.annots() or []))
        n_anexo = d.embfile_count()
        if anotacoes and n_an:
            for p in d:
                for an in list(p.annots() or []):
                    p.delete_annot(an)
            feito.append(f"{n_an} comentários/anotações")
        if n_anexo:
            feito.append(f"{n_anexo} arquivos anexados")
        ocgs = d.get_ocgs() or {}
        if ocgs:
            feito.append(f"{len(ocgs)} camadas (algumas podem estar ocultas)")
        d.scrub(attached_files=True, clean_pages=True, embedded_files=True, hidden_text=True, javascript=True, metadata=True,
                redactions=True, redact_images=0, remove_links=False, reset_fields=False, reset_responses=True, thumbnails=True,
                xml_metadata=True)
        d.set_metadata({})
        d.save(destino, garbage=4, deflate=True)
    return feito


_OFFICE_FORA = ("docProps/custom.xml", "word/comments.xml", "word/commentsExtended.xml", "word/commentsIds.xml",
                "word/commentsExtensible.xml", "word/people.xml")


def _limpar_office(origem: str, destino: str) -> list[str]:
    feito = []
    with zipfile.ZipFile(origem) as zi, zipfile.ZipFile(destino, "w", zipfile.ZIP_DEFLATED) as zo:
        nomes = zi.namelist()
        for n in nomes:
            dado = zi.read(n)
            if n in _OFFICE_FORA or n.startswith("xl/comments") or n.startswith("xl/threadedComments") or n.startswith("xl/persons"):
                feito.append(f"removido {n}")
                continue
            if n == "docProps/core.xml":
                t = dado.decode("utf-8")
                novo = re.sub(r"(<(dc:creator|cp:lastModifiedBy|dc:title|dc:subject|cp:keywords|dc:description|cp:category)"
                              r"[^>]*>)(.*?)(</\2>)", lambda m: m.group(1) + m.group(4) if m.group(3) else m.group(0), t, flags=re.S)
                if novo != t:
                    feito.append("autor, título e outras propriedades")
                dado = novo.encode("utf-8")
            elif n == "docProps/app.xml":
                t = dado.decode("utf-8")
                novo = re.sub(r"<(Company|Manager)>.*?</\1>", r"<\1></\1>", t, flags=re.S)
                if novo != t:
                    feito.append("empresa e gerente")
                dado = novo.encode("utf-8")
            elif n == "word/document.xml":
                t = dado.decode("utf-8")
                novo = re.sub(r"<w:commentRangeStart[^>]*/>|<w:commentRangeEnd[^>]*/>|<w:r>(?:(?!</w:r>).)*?<w:commentReference[^>]*/>"
                              r"(?:(?!</w:r>).)*?</w:r>", "", t, flags=re.S)
                rev = len(re.findall(r"<w:(ins|del) ", novo))
                if rev:
                    feito.append(f"⚠ {rev} alterações controladas (revisões) continuam no documento: aceite ou rejeite no Word")
                dado = novo.encode("utf-8")
            elif n.endswith(".rels") or n == "[Content_Types].xml":
                t = dado.decode("utf-8")
                novo = re.sub(r"<(Relationship|Override)[^>]*(comments|people|persons|threadedComment|custom-properties)[^>]*/>", "",
                              t, flags=re.I)
                dado = novo.encode("utf-8")
            zo.writestr(zi.getinfo(n), dado)
    return list(dict.fromkeys(feito))


def limpar_envio(v: dict) -> Resultado:
    pasta = v["pasta"]
    if not pasta:
        raise ErroFuncao("Escolha a pasta onde salvar as cópias limpas.")
    os.makedirs(pasta, exist_ok=True)
    a = Aba("Arquivos", ["Arquivo", "O que foi removido", "Cópia limpa"], [])
    saidas = []
    for arq in v["arquivos"]:
        base, ext = os.path.splitext(os.path.basename(arq))
        destino = os.path.join(pasta, f"{base} (limpo){ext}")
        if os.path.abspath(destino) == os.path.abspath(arq):
            raise ErroFuncao("Escolha uma pasta diferente da dos originais.")
        try:
            if ext.lower() == ".pdf":
                feito = _limpar_pdf(arq, destino, v.get("anotacoes", True))
            elif ext.lower() in (".docx", ".xlsx", ".pptx", ".xlsm"):
                feito = _limpar_office(arq, destino)
            else:
                shutil.copy2(arq, destino)
                feito = ["(tipo sem metadados conhecidos: apenas copiado)"]
        except ErroFuncao:
            raise
        except Exception as e:  # noqa: BLE001
            a.add([os.path.basename(arq), f"Não deu para limpar: {e}", ""], "erro")
            continue
        saidas.append(destino)
        a.add([os.path.basename(arq), "; ".join(feito) or "nada escondido encontrado", os.path.basename(destino)],
              "aviso" if any(f.startswith("⚠") for f in feito) else "ok")
    return Resultado(f"{len(saidas)} cópias limpas salvas em {pasta}. Os originais não foram mexidos.", [a], arquivos=saidas,
                     problemas=sum(1 for c in a.cores if c == "erro"))


# ------------------------------------------------------------------ fichas das telas
F_PASTAS = Ferr("pastas_versoes", "Compara uma pasta com as versões antigas e outra com as novas: acha cada par pelo nome (mesmo com "
                "v2, rev3, «final», data no nome) e mostra o que mudou em cada documento.",
                ["Escolha a pasta antiga e a pasta nova.", "Clique em «Comparar pastas».",
                 "Na aba «Arquivos», veja quais mudaram; em «Diferenças», o que mudou em cada um."], "Comparar pastas", [
                    C("pasta", "pasta_a", "Pasta antiga:", "Onde estão as versões anteriores.", obrigatorio=True),
                    C("pasta", "pasta_b", "Pasta nova:", "Onde estão as versões novas.", obrigatorio=True),
                    C("marcar", "maiusculas", "Ignorar maiúsculas e minúsculas", "«Valor» e «VALOR» contam como iguais.", True)],
                pastas_versoes, ["Aceita PDF, Word, Excel e CSV. Escaneados passam por OCR.",
                                 "Documentos que só existem numa das pastas aparecem em amarelo."], "pastas_versoes", "Pastas de versões")
F_LINHA = Ferr("linha_tempo", "Mostra a história de um documento: o que mudou da v1 para a v2, da v2 para a v3 e assim por diante.",
               ["Adicione todas as versões do documento.", "Escolha a ordem (pelo nome ou como estão na lista).",
                "Clique em «Montar linha do tempo»."], "Montar linha do tempo", [
                   C("arquivos", "arquivos", "Versões do documento:", "Duas ou mais versões (PDF, Word ou Excel).", obrigatorio=True,
                     tipos=[("Documentos", "*.pdf *.docx *.xlsx *.csv")]),
                   C("escolha", "ordem", "Ordem:", "Pelo nome usa v1, v2, rev3 e a data do arquivo.", "Pelo nome (v1, v2, rev3…)",
                     opcoes=["Pelo nome (v1, v2, rev3…)", "Na ordem da lista"])],
               linha_tempo, ["O gráfico mostra em qual versão houve mais mudança."], "linha_do_tempo", "Linha do tempo")
F_TABELAS = Ferr("tabelas_celulas", "Compara duas tabelas célula a célula (preços, quantidades, cadastros), mesmo que as linhas "
                 "tenham mudado de lugar.",
                 ["Escolha a tabela antiga e a nova (Excel, CSV, PDF ou Word).",
                  "Se quiser, diga qual coluna identifica cada linha (código, SKU…).", "Clique em «Comparar tabelas»."],
                 "Comparar tabelas", [
                     C("arquivo", "arquivo_a", "Tabela antiga:", "Excel, CSV, PDF ou Word.", obrigatorio=True),
                     C("arquivo", "arquivo_b", "Tabela nova:", "Excel, CSV, PDF ou Word.", obrigatorio=True),
                     C("texto", "chave", "Coluna que identifica a linha:", "Ex.: Código. Em branco: o app tenta descobrir.", "", largura=20),
                     C("numero", "tolerancia", "Ignorar diferenças de até:", "Para arredondamentos (ex.: 0,01).", 0, maximo=1000000,
                       passo=0.01),
                     C("marcar", "maiusculas", "Ignorar maiúsculas e minúsculas", "", True)],
                 tabelas_celulas, ["Números são comparados como números: 1.000,00 e 1000 são iguais.",
                                   "Linhas novas e retiradas ficam em abas próprias."], "tabelas_diferencas", "Tabelas célula a célula")
F_MODELO = Ferr("modelo_varios", "Confere vários documentos (contratos, propostas, termos) contra o modelo aprovado e mostra quem "
                "mexeu no texto padrão.",
                ["Escolha o modelo aprovado.", "Adicione os documentos que deveriam seguir o modelo.", "Clique em «Conferir contra o modelo»."],
                "Conferir contra o modelo", [
                    C("arquivo", "modelo", "Modelo aprovado:", "O texto padrão (PDF ou Word).", obrigatorio=True),
                    C("arquivos", "arquivos", "Documentos:", "Os documentos preenchidos.", obrigatorio=True,
                      tipos=[("Documentos", "*.pdf *.docx")]),
                    C("marcar", "ignorar_preenchidos", "Ignorar números, valores e datas preenchidos", "Assim, só conta quem mexeu no texto.",
                      True)],
                modelo_varios, ["Nomes preenchidos aparecem como «Mudado»: confira se é só preenchimento."], "modelo_x_documentos",
                "Modelo × documentos")
F_TRES = Ferr("tres_versoes", "Negociação com três versões: o original, a sua e a da outra parte. Mostra o que só a outra parte mudou, "
              "o que só você mudou e onde os dois mexeram no mesmo trecho.",
              ["Escolha o original, a sua versão e a versão que a outra parte devolveu.", "Clique em «Comparar as três».",
               "Comece pelos «CONFLITOS» e por «Só a outra parte mudou»."], "Comparar as três", [
                  C("arquivo", "original", "Original:", "A versão de partida.", obrigatorio=True),
                  C("arquivo", "minha", "Sua versão:", "O que você enviou.", obrigatorio=True),
                  C("arquivo", "outra", "Versão da outra parte:", "O que voltou.", obrigatorio=True)],
              tres_versoes, ["Se a outra parte partiu do original (e não da sua versão), suas mudanças «somem» — o resumo avisa."],
              "tres_versoes", "Três versões")
F_SELO = Ferr("verificar_selo", "Confere se um relatório de revisão do GoDocs é autêntico e se os arquivos são exatamente os que foram "
              "comparados (nenhum byte mudou).",
              ["Escolha o relatório em PDF.", "Adicione os dois arquivos comparados.", "Clique em «Verificar selo»."], "Verificar selo", [
                  C("arquivo", "relatorio", "Relatório (PDF):", "Gerado em «Revisar diferenças».", obrigatorio=True,
                    tipos=[("PDF", "*.pdf")]),
                  C("arquivos", "arquivos", "Arquivos comparados:", "Os dois documentos.", tipos=[("Documentos", "*.*")])],
              verificar_selo, ["O selo usa impressão digital SHA-256: qualquer mudança no arquivo é detectada."], "verificacao_selo",
              agendar=False)
F_LIMPAR = Ferr("limpar_envio", "Tira do arquivo o que não aparece na tela mas vai junto no e-mail: autor, empresa, comentários, "
                "anotações, anexos escondidos, texto oculto e dados de edição. Salva uma cópia limpa.",
                ["Adicione os arquivos (PDF, Word, Excel, PowerPoint).", "Escolha a pasta das cópias limpas.", "Clique em «Limpar»."],
                "Limpar", [
                    C("arquivos", "arquivos", "Arquivos:", "PDF, Word, Excel ou PowerPoint.", obrigatorio=True,
                      tipos=[("Documentos", "*.pdf *.docx *.xlsx *.pptx")]),
                    C("pasta", "pasta", "Salvar cópias limpas em:", "Os originais não são mexidos.", obrigatorio=True),
                    C("marcar", "anotacoes", "Remover comentários e anotações do PDF", "Notas, realces, carimbos e desenhos.", True)],
                limpar_envio, ["No Word, alterações controladas (revisões) não são removidas sozinhas: o app avisa para aceitar ou "
                               "rejeitar antes.", "Para apagar dados VISÍVEIS (CPF, valores), use «Ocultar informações»."],
                "limpeza_envio", agendar=False)

FERRS = [F_PASTAS, F_LINHA, F_TABELAS, F_MODELO, F_TRES, F_SELO, F_LIMPAR]
(tela_pastas, tela_linha, tela_tabelas, tela_modelo, tela_tres, tela_selo, tela_limpar) = map(F.tela, FERRS)
AJUDA = F.ajuda(FERRS)
