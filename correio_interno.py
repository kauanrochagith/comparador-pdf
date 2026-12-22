"""Correio interno («webmail» da equipe): mensagens entre quem usa o app, sem internet e sem servidor.

Funciona pela pasta da equipe (a mesma do histórico compartilhado):
  correio/usuarios/<login>.json       ficha da pessoa (nome, setor)
  correio/caixas/<login>/<id>.json    uma mensagem por arquivo (entrega por troca de nome: nunca aparece pela metade)
  correio/anexos/<id>/<arquivo>       anexos, guardados uma vez só

A proteção é a permissão da pasta de rede: quem pode abrir a pasta no Windows consegue ler os arquivos.
Por isso a tela avisa para não usar em assunto sigiloso."""
from __future__ import annotations

import datetime as dt
import os
import re
import shutil
import unicodedata
import uuid

import config

DOMINIO = "equipe"


def raiz() -> str:
    return os.path.join(config.pasta_dados(), "correio")


def login_de(nome: str) -> str:
    s = unicodedata.normalize("NFKD", nome).encode("ascii", "ignore").decode().lower()
    return re.sub(r"[^a-z0-9]+", ".", s).strip(".")[:40]


def _ler(c):
    import cripto
    try:
        return cripto.ler_json(c)
    except cripto.PrecisaSenha:
        raise
    except (OSError, ValueError):
        return None


def _gravar(c, d):
    import cripto
    os.makedirs(os.path.dirname(c), exist_ok=True)
    cripto.gravar_json(c, d, indent=None, copia=False)


def usuarios() -> list[dict]:
    p = os.path.join(raiz(), "usuarios")
    try:
        ns = sorted(os.listdir(p))
    except OSError:
        return []
    return [u for u in (_ler(os.path.join(p, n)) for n in ns if n.endswith(".json")) if u]


def criar(nome: str, setor: str = "") -> dict:
    """Cria o endereço interno da pessoa neste computador. Devolve a conta salva."""
    import correio
    login = login_de(nome)
    if len(login) < 2:
        raise correio.ErroCorreio("Digite seu nome.")
    dono = f"{os.environ.get('USERDOMAIN', '')}\\{os.environ.get('USERNAME', '')}"
    arq = os.path.join(raiz(), "usuarios", login + ".json")
    with config.trava("correio_usuarios"):
        ja = _ler(arq)
        if ja and ja.get("dono") != dono:
            raise correio.ErroCorreio(f"O endereço {login}@{DOMINIO} já é de outra pessoa ({ja.get('nome')}). Use também o "
                                      f"sobrenome ou o setor, ex.: «{nome} Compras».")
        _gravar(arq, {"login": login, "nome": nome.strip(), "setor": setor.strip(), "dono": dono})
    os.makedirs(os.path.join(raiz(), "caixas", login), exist_ok=True)
    antiga = next((c for c in correio.contas() if c["tipo"] == "interno" and c["login"] == login), {})
    return correio.salvar_conta({**antiga, "tipo": "interno", "login": login, "email": f"{login}@{DOMINIO}",
                                 "nome": nome.strip()})


class ContaInterna:
    def __init__(self, conta):
        self.c, self.id = conta, conta["id"]
        self._cache: dict[str, tuple[float, dict]] = {}

    @property
    def caixa(self):
        return os.path.join(raiz(), "caixas", self.c["login"])

    def pastas(self):
        return ["entrada", "enviados", "rascunhos", "arquivo", "lixeira"]

    def _todas(self) -> list[dict]:
        out, vistos = [], set()
        try:
            itens = list(os.scandir(self.caixa))
        except OSError:
            return []
        for e in itens:
            if not e.name.endswith(".json"):
                continue
            vistos.add(e.name)
            t = e.stat().st_mtime
            if self._cache.get(e.name, (0,))[0] != t:
                d = _ler(e.path)
                if not d:
                    continue
                self._cache[e.name] = (t, d)
            out.append(self._cache[e.name][1])
        for n in set(self._cache) - vistos:
            del self._cache[n]
        return out

    def sincronizar(self, pasta="entrada", limite=0) -> int:
        antes = len(self._cache)
        if not os.path.isdir(raiz()):
            import correio
            raise correio.ErroCorreio("A pasta da equipe não está acessível agora. Confira a rede.")
        self._todas()
        return max(len(self._cache) - antes, 0)

    def listar(self, pasta, termo="", so_estrela=False, contato=""):
        out = []
        for d in self._todas():
            if pasta and d["pasta"] != pasta or so_estrela and (not d.get("estrela") or d["pasta"] == "lixeira"):
                continue
            if contato and contato != d["de"] and contato not in (d["para"] + d.get("cc", "")).lower():
                continue
            alvo = " ".join((d["assunto"], d["de"], d["de_nome"], d["para"], d["texto"])).lower()
            if any(t not in alvo for t in termo.lower().split()):
                continue
            out.append({"conta": self.id, "pasta": d["pasta"], "uid": d["id"], "msgid": d["id"], "de": d["de"],
                        "de_nome": d["de_nome"], "para": d["para"], "assunto": d["assunto"], "data": d["data"],
                        "lida": d["lida"], "estrela": d.get("estrela", False), "anexo": bool(d["anexos"]), "resumo": ""})
        return sorted(out, key=lambda x: x["data"], reverse=True)

    def buscar_servidor(self, pasta, termo):
        return 0

    def _arq(self, ident):
        return os.path.join(self.caixa, os.path.basename(str(ident)) + ".json")

    def abrir(self, pasta, ident):
        import correio
        d = _ler(self._arq(ident))
        if not d:
            raise correio.ErroCorreio("Mensagem não encontrada. Atualize a lista.")
        anexos = []
        for n in d["anexos"]:
            try:
                with open(os.path.join(raiz(), "anexos", os.path.basename(d["grupo"]), os.path.basename(n)), "rb") as f:
                    anexos.append({"nome": n, "dados": f.read()})
            except OSError:
                anexos.append({"nome": n + " (não encontrado)", "dados": b""})
        de = f"{d['de_nome']} <{d['de']}>"
        return {"texto": d["texto"], "html": "", "anexos": anexos, "de": de, "para": d["para"], "cc": d.get("cc", ""),
                "responder": de, "assunto": d["assunto"], "data": d["data"], "msgid": d["id"], "referencias": ""}

    def _alterar(self, ids, **kw):
        for i in ids:
            d = _ler(self._arq(i))
            if d:
                d.update(kw)
                _gravar(self._arq(i), d)

    def marcar(self, pasta, ids, lida=None, estrela=None):
        kw = {k: v for k, v in (("lida", lida), ("estrela", estrela)) if v is not None}
        self._alterar(ids, **kw)

    def mover(self, pasta, ids, destino):
        self._alterar(ids, pasta=destino)

    def excluir(self, pasta, ids):
        if pasta in ("lixeira", "rascunhos"):
            for i in ids:
                try:
                    os.remove(self._arq(i))
                except OSError:
                    pass
        else:
            self._alterar(ids, pasta="lixeira")

    def _destinos(self, texto):
        """Aceita login, nome@equipe, «Nome <nome@equipe>», setor ou «todos»."""
        us = usuarios()
        ok, falta = [], []
        for p in re.split(r"[;,]", texto or ""):
            p = p.strip()
            if not p:
                continue
            m = re.search(r"<([^>]+)>", p)
            alvo = (m[1] if m else p).lower().removesuffix("@" + DOMINIO)
            if alvo == "todos":
                achou = [u["login"] for u in us if u["login"] != self.c["login"]]
            else:
                achou = [u["login"] for u in us if u["login"] == alvo] or \
                        [u["login"] for u in us if u.get("setor") and u["setor"].lower() == alvo]
            ok += achou
            if not achou:
                falta.append(p)
        return list(dict.fromkeys(ok)), falta

    def _guardar_anexos(self, grupo, anexos):
        import correio
        nomes = []
        for a in anexos:
            nome, dados = (os.path.basename(a), None) if isinstance(a, str) else a
            nome = re.sub(r'[\\/:*?"<>|]', "_", nome)
            base, ext = os.path.splitext(nome)
            k = 2
            while nome in nomes:
                nome, k = f"{base} ({k}){ext}", k + 1
            p = os.path.join(raiz(), "anexos", grupo)
            os.makedirs(p, exist_ok=True)
            try:
                if dados is None:
                    shutil.copyfile(a, os.path.join(p, nome))
                else:
                    with open(os.path.join(p, nome), "wb") as f:
                        f.write(dados)
            except OSError as e:
                raise correio.ErroCorreio(f"Não consegui anexar {nome}: {e}") from None
            nomes.append(nome)
        return nomes

    def enviar(self, para, assunto, texto, cc="", cco="", anexos=(), resposta=None):
        import correio
        dest, falta = self._destinos(f"{para},{cc},{cco}")
        if falta:
            raise correio.ErroCorreio("Não encontrei no correio interno: " + ", ".join(falta) +
                                      ".\nPara endereços da internet, use uma conta de e-mail.")
        if not dest:
            raise correio.ErroCorreio("Informe para quem enviar (nome, setor ou «todos»).")
        ident = dt.datetime.now().strftime("%Y%m%d%H%M%S") + uuid.uuid4().hex[:8]
        nomes = self._guardar_anexos(ident, anexos)
        base = {"id": ident, "grupo": ident, "de": self.c["email"], "de_nome": self.c["nome"], "para": para, "cc": cc,
                "assunto": re.sub(r"[\r\n]+", " ", assunto), "texto": texto, "anexos": nomes, "estrela": False,
                "data": dt.datetime.now().isoformat(timespec="seconds")}
        for l in dest:
            pasta = os.path.join(raiz(), "caixas", l)
            _gravar(os.path.join(pasta, ident + ("-r" if l == self.c["login"] else "") + ".json"),
                    dict(base, id=ident + ("-r" if l == self.c["login"] else ""), pasta="entrada", lida=False))
        _gravar(self._arq(ident), dict(base, pasta="enviados", lida=True, cco=cco))
        nomes_u = {u["login"]: u["nome"] for u in usuarios()}
        correio.contato_usado([f"{l}@{DOMINIO}" for l in dest], {f"{l}@{DOMINIO}": nomes_u[l] for l in dest})
        return ""

    def salvar_rascunho(self, para, assunto, texto, cc="", cco="", anexos=(), resposta=None, anterior=None):
        ident = dt.datetime.now().strftime("%Y%m%d%H%M%S") + uuid.uuid4().hex[:8]
        _gravar(self._arq(ident), {"id": ident, "grupo": ident, "de": self.c["email"], "de_nome": self.c["nome"],
                                   "para": para, "cc": cc, "assunto": assunto, "texto": texto, "lida": True,
                                   "anexos": self._guardar_anexos(ident, anexos), "estrela": False, "pasta": "rascunhos",
                                   "data": dt.datetime.now().isoformat(timespec="seconds")})
        if anterior:
            self.excluir("rascunhos", [anterior])
