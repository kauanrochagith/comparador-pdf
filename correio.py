"""Motor do correio: contas (Gmail com autorização do Google, qualquer IMAP/SMTP e correio interno), cópia local das
mensagens (sqlite), envio, contatos e aviso de mensagem nova. A tela fica em ui_correio.py.

Pastas com nome igual em todas as contas: entrada, enviados, rascunhos, arquivo, spam, lixeira."""
from __future__ import annotations

import base64
import contextlib
import datetime as dt
import email
import email.policy
import email.utils
import hashlib
import html
import imaplib
import json
import mimetypes
import os
import re
import secrets
import smtplib
import sqlite3
import ssl
import threading
import time
import urllib.error
import urllib.parse
import urllib.request
from email.header import decode_header
from email.message import EmailMessage
from html.parser import HTMLParser

import cofre
import config

PASTAS = {"entrada": "Entrada", "enviados": "Enviados", "rascunhos": "Rascunhos", "arquivo": "Arquivo", "spam": "Spam",
          "lixeira": "Lixeira"}
PROVEDORES = {
    "Gmail (senha de app)": ("imap.gmail.com", 993, "smtp.gmail.com", 465),
    "Yahoo (senha de app)": ("imap.mail.yahoo.com", 993, "smtp.mail.yahoo.com", 465),
    "iCloud (senha de app)": ("imap.mail.me.com", 993, "smtp.mail.me.com", 587),
    "E-mail da empresa / outro": ("", 993, "", 465),
}
GOOGLE = {"auth": "https://accounts.google.com/o/oauth2/v2/auth", "token": "https://oauth2.googleapis.com/token",
          "revogar": "https://oauth2.googleapis.com/revoke", "escopo": "https://mail.google.com/"}
LIMITE_ANEXOS = 20 * 1024 * 1024


class ErroCorreio(RuntimeError):
    pass


# ====================================================================== contas
def _arq_contas():
    return os.path.join(config.pasta_config(), "correio_contas.json")


def contas() -> list[dict]:
    try:
        with open(_arq_contas(), encoding="utf-8") as f:
            return json.load(f)
    except (OSError, ValueError):
        return []


def _gravar_contas(lst):
    tmp = _arq_contas() + ".tmp"
    with open(tmp, "w", encoding="utf-8") as f:
        json.dump(lst, f, ensure_ascii=False, indent=1)
    os.replace(tmp, _arq_contas())


def salvar_conta(c: dict) -> dict:
    """Grava (nova ou existente). Segredos chegam em texto nas chaves "senha"/"renovar" e saem cifrados."""
    c = dict(c)
    c.setdefault("id", secrets.token_hex(4))
    for k in ("senha", "renovar", "cliente_segredo"):
        if k in c:
            c[k + "_cifrada"] = cofre.proteger(c.pop(k))
    lst = [x for x in contas() if x["id"] != c["id"]]
    lst.append(c)
    _gravar_contas(lst)
    return c


def remover_conta(ident: str) -> None:
    """Esquece a conta e apaga a cópia local das mensagens (não apaga nada no servidor)."""
    c = next((x for x in contas() if x["id"] == ident), None)
    if c and c["tipo"] == "google":
        try:
            _post(GOOGLE["revogar"], {"token": cofre.abrir(c.get("renovar_cifrada", ""))})
        except Exception:  # noqa: BLE001 — sem internet: a pessoa ainda pode retirar o acesso na conta Google
            pass
    _gravar_contas([x for x in contas() if x["id"] != ident])
    _motores.pop(ident, None)
    with _banco() as b:
        b.execute("DELETE FROM msg WHERE conta=?", (ident,))
        b.execute("DELETE FROM validade WHERE conta=?", (ident,))


# ====================================================================== cópia local
@contextlib.contextmanager
def _banco():
    b = sqlite3.connect(os.path.join(config.pasta_config(), "correio.db"), timeout=15)
    b.row_factory = sqlite3.Row
    b.executescript("""
      CREATE TABLE IF NOT EXISTS msg(conta TEXT, pasta TEXT, uid INTEGER, msgid TEXT, de TEXT, de_nome TEXT, para TEXT,
        assunto TEXT, data TEXT, resumo TEXT, lida INTEGER, estrela INTEGER, anexo INTEGER, bruto BLOB,
        PRIMARY KEY(conta, pasta, uid));
      CREATE INDEX IF NOT EXISTS i_data ON msg(conta, pasta, data);
      CREATE TABLE IF NOT EXISTS validade(conta TEXT, pasta TEXT, v TEXT, PRIMARY KEY(conta, pasta));""")
    try:
        with b:
            yield b
    finally:
        b.close()


# ====================================================================== leitura de mensagens
def texto_cab(v) -> str:
    """Cabeçalho codificado (=?utf-8?...?=) -> texto. Aceita cabeçalhos malformados."""
    if not v:
        return ""
    out = []
    try:
        for parte, enc in decode_header(str(v)):
            if isinstance(parte, bytes):
                try:
                    out.append(parte.decode(enc or "utf-8"))
                except (LookupError, UnicodeDecodeError):
                    out.append(parte.decode("latin-1", "replace"))
            else:
                out.append(parte)
    except Exception:  # noqa: BLE001
        return str(v)
    return re.sub(r"\s+", " ", "".join(out)).strip()


def enderecos(v: str) -> list[tuple[str, str]]:
    """'Ana <ana@x.com>, b@y.com' -> [(nome, endereço)]."""
    return [(n, e.lower()) for n, e in _partes(v) if re.fullmatch(r"[^@\s]+@[^@\s]+", e)]


def _partes(v: str) -> list[tuple[str, str]]:
    v = re.sub(r"(\s*[,;])+\s*", ", ", v or "").strip(", ")        # «a;;b,» -> «a, b»
    if not v:
        return []
    out = [(n.strip(), e.strip()) for n, e in email.utils.getaddresses([v])]
    if out == [("", "")]:                 # um pedaço malfeito anula a lista inteira: lê um por um
        out = []
        for x in v.split(", "):
            n, e = email.utils.parseaddr(x)
            out.append((n, e or x))
    return out


def invalidos(v: str) -> list[str]:
    """O que a pessoa digitou e não é um endereço completo (nunca ignorar em silêncio)."""
    return [e or n for n, e in _partes(v) if not re.fullmatch(r"[^@\s]+@[^@\s]+", e)]


def data_iso(v) -> str:
    try:
        d = email.utils.parsedate_to_datetime(str(v))
        return (d.astimezone().replace(tzinfo=None) if d.tzinfo else d).isoformat(timespec="seconds")
    except (TypeError, ValueError, IndexError):
        return dt.datetime.now().isoformat(timespec="seconds")


class _ParaTexto(HTMLParser):
    BLOCOS = {"p", "div", "br", "tr", "li", "h1", "h2", "h3", "h4", "table", "blockquote", "hr"}

    def __init__(self):
        super().__init__(convert_charrefs=True)
        self.out, self.pular, self.href = [], 0, None

    def handle_starttag(self, tag, attrs):
        if tag in ("script", "style", "head", "title"):
            self.pular += 1
        elif tag in self.BLOCOS:
            self.out.append("\n" + ("• " if tag == "li" else ""))
        elif tag in ("td", "th"):
            self.out.append("  ")
        elif tag == "a":
            self.href = (dict(attrs).get("href") or "", len(self.out))

    def handle_endtag(self, tag):
        if tag in ("script", "style", "head", "title"):
            self.pular = max(self.pular - 1, 0)
        elif tag in ("p", "div", "table", "h1", "h2", "h3"):
            self.out.append("\n")
        elif tag == "a" and self.href:
            url, pos = self.href
            visivel = "".join(self.out[pos:]).strip()
            if url.lower().startswith(("http", "mailto:")) and visivel and visivel != url:
                self.out.append(f" <{url}>")         # mostra o endereço verdadeiro do link (evita golpe)
            self.href = None

    def handle_data(self, d):
        if not self.pular:
            self.out.append(re.sub(r"\s+", " ", d))


def html_para_texto(h: str) -> str:
    p = _ParaTexto()
    try:
        p.feed(h)
        p.close()
    except Exception:  # noqa: BLE001
        return re.sub(r"<[^>]+>", " ", h)
    t = "".join(p.out).replace("\xa0", " ").replace("\u200c", "").replace("\u200b", "")
    return re.sub(r"\n{3,}", "\n\n", "\n".join(l.strip() for l in t.split("\n"))).strip()


def html_seguro(h: str) -> str:
    """Página para ver no navegador sem rodar scripts nem buscar imagens de fora (que avisam quem enviou)."""
    h = re.sub(r"(?is)<(script|iframe|object)\b.*?</\1\s*>", "", h)
    h = re.sub(r"(?i)</?(script|iframe|object|embed|base|meta|form|link)\b[^>]*>", "", h)
    h = re.sub(r"(?i)\son\w+\s*=\s*(\"[^\"]*\"|'[^']*'|[^\s>]+)", "", h)
    return ('<!doctype html><meta charset="utf-8"><meta http-equiv="Content-Security-Policy" content="default-src '
            "'none'; img-src data:; style-src 'unsafe-inline'\">" + h)


def interpretar(bruto: bytes) -> dict:
    m = email.message_from_bytes(bruto, policy=email.policy.compat32)
    txt, htm, anexos = "", "", []
    for p in m.walk():
        if p.is_multipart():
            continue
        tipo, disp = p.get_content_type(), (p.get("Content-Disposition") or "").lower()
        nome = texto_cab(p.get_filename() or "")
        dados = p.get_payload(decode=True) or b""
        if tipo in ("text/plain", "text/html") and not disp.startswith("attachment") and not nome:
            try:
                t = dados.decode(p.get_content_charset() or "utf-8")
            except (LookupError, UnicodeDecodeError):
                t = dados.decode("latin-1", "replace")
            if tipo == "text/plain":
                txt += t
            else:
                htm += t
        elif dados:
            nome = nome or ("mensagem.eml" if tipo.startswith("message/") else "anexo" + (mimetypes.guess_extension(tipo) or ""))
            anexos.append({"nome": re.sub(r'[\\/:*?"<>|\r\n\t]', "_", nome)[:150], "dados": dados})
    return {"texto": txt.replace("\r\n", "\n").strip() or html_para_texto(htm), "html": htm, "anexos": anexos,
            "de": texto_cab(m.get("From")), "para": texto_cab(m.get("To")), "cc": texto_cab(m.get("Cc")),
            "responder": texto_cab(m.get("Reply-To")) or texto_cab(m.get("From")), "assunto": texto_cab(m.get("Subject")),
            "data": data_iso(m.get("Date")), "msgid": (m.get("Message-ID") or "").strip(),
            "referencias": (m.get("References") or "").strip()}


def montar(de: str, nome: str, para: str, assunto: str, texto: str, cc: str = "", cco: str = "", anexos=(),
           resposta: dict | None = None) -> EmailMessage:
    """anexos: caminhos de arquivo ou (nome, bytes). Cco vai só no envio, nunca dentro da mensagem."""
    ruins = invalidos(para) + invalidos(cc) + invalidos(cco)
    if ruins:
        raise ErroCorreio("Endereço incompleto: " + ", ".join(ruins) + ". Use o formato nome@empresa.com.br.")
    if not enderecos(para) and not enderecos(cc) and not enderecos(cco):
        raise ErroCorreio("Informe para quem enviar (ex.: nome@empresa.com.br).")
    m = EmailMessage(policy=email.policy.SMTP)
    m["From"] = email.utils.formataddr((nome, de)) if nome else de
    for campo, v in (("To", para), ("Cc", cc)):
        if enderecos(v):
            m[campo] = ", ".join(email.utils.formataddr(x) if x[0] else x[1] for x in enderecos(v))
    m["Subject"] = re.sub(r"[\r\n]+", " ", assunto or "")
    m["Date"] = email.utils.localtime()
    m["Message-ID"] = email.utils.make_msgid(domain=de.split("@")[-1] or "local")
    if resposta and resposta.get("msgid"):
        ids = [x for x in re.findall(r"<[^<>\s]+>", (resposta.get("referencias") or "") + " " + resposta["msgid"])]
        m["In-Reply-To"] = ids[-1] if ids else resposta["msgid"]
        m["References"] = " ".join(dict.fromkeys(ids))
    m.set_content(texto or "")
    total = 0
    for a in anexos:
        if isinstance(a, str):
            with open(a, "rb") as f:
                a = (os.path.basename(a), f.read())
        total += len(a[1])
        tipo = (mimetypes.guess_type(a[0])[0] or "application/octet-stream").split("/")
        m.add_attachment(a[1], maintype=tipo[0], subtype=tipo[1], filename=a[0])
    if total > LIMITE_ANEXOS:
        raise ErroCorreio(f"Os anexos somam {total / 1048576:.0f} MB; o limite é 20 MB. Comprima o PDF ou envie um link.")
    return m


# ====================================================================== Google (autorização no navegador)
def _post(url, dados):
    req = urllib.request.Request(url, urllib.parse.urlencode(dados).encode(), {"User-Agent": "comparador-desktop"})
    try:
        with urllib.request.urlopen(req, timeout=30) as r:
            t = r.read()
            return json.loads(t) if t.strip() else {}
    except urllib.error.HTTPError as e:
        try:
            d = json.loads(e.read())
        except ValueError:
            d = {}
        raise ErroCorreio({"invalid_grant": "A autorização do Google venceu ou foi retirada. Conecte a conta de novo."}.get(
            d.get("error"), f"O Google recusou: {d.get('error_description') or d.get('error') or e}")) from None
    except urllib.error.URLError as e:
        raise ErroCorreio(f"Sem conexão com o Google: {e.reason}") from None


def ler_credencial_google(caminho: str) -> dict:
    """Arquivo client_secret_….json baixado do Google Cloud (tipo «App para computador»)."""
    try:
        with open(caminho, encoding="utf-8") as f:
            d = json.load(f)
        d = d["installed"]
        return {"cliente_id": d["client_id"], "cliente_segredo": d.get("client_secret", "")}
    except (OSError, ValueError, KeyError, TypeError):
        raise ErroCorreio("Esse arquivo não é uma credencial do tipo «App para computador» do Google Cloud.") from None


def conectar_google(credencial: dict, abrir_navegador=None, espera: float = 300, cancelar: threading.Event | None = None) -> dict:
    """Abre o navegador para a pessoa entrar e autorizar; devolve a conta já salva.
    A senha do Google nunca passa pelo app: só recebemos a autorização, que pode ser retirada a qualquer hora."""
    import http.server
    import webbrowser
    estado, verif = secrets.token_urlsafe(24), secrets.token_urlsafe(64)
    desafio = base64.urlsafe_b64encode(hashlib.sha256(verif.encode()).digest()).rstrip(b"=").decode()
    res = {}

    class Receptor(http.server.BaseHTTPRequestHandler):
        def do_GET(self):  # noqa: N802
            q = dict(urllib.parse.parse_qsl(urllib.parse.urlsplit(self.path).query))
            valido = secrets.compare_digest(q.get("state", ""), estado)
            if valido:
                res.update(q)
            self.send_response(200 if valido else 400)
            self.send_header("Content-Type", "text/html; charset=utf-8")
            self.end_headers()
            msg = "Pronto! Pode fechar esta aba e voltar ao aplicativo." if q.get("code") and valido else \
                "Não foi autorizado. Volte ao aplicativo e tente de novo."
            self.wfile.write(f"<meta charset=utf-8><h2 style='font-family:sans-serif;margin:3em'>{msg}</h2>".encode())

        def log_message(self, *a):
            pass
    srv = http.server.HTTPServer(("127.0.0.1", 0), Receptor)
    srv.timeout = 0.5
    volta = f"http://127.0.0.1:{srv.server_port}"
    url = GOOGLE["auth"] + "?" + urllib.parse.urlencode({
        "client_id": credencial["cliente_id"], "redirect_uri": volta, "response_type": "code",
        "scope": GOOGLE["escopo"] + " openid email", "code_challenge": desafio, "code_challenge_method": "S256",
        "state": estado, "access_type": "offline", "prompt": "consent select_account"})
    (abrir_navegador or webbrowser.open)(url)
    fim = time.time() + espera
    try:
        while not res and time.time() < fim and not (cancelar and cancelar.is_set()):
            srv.handle_request()
    finally:
        srv.server_close()
    if "code" not in res:
        raise ErroCorreio("A autorização não foi concluída no navegador." if not res.get("error") else
                          f"Acesso não autorizado: {res['error']}")
    t = _post(GOOGLE["token"], {"client_id": credencial["cliente_id"], "client_secret": credencial["cliente_segredo"],
                                "code": res["code"], "code_verifier": verif, "grant_type": "authorization_code",
                                "redirect_uri": volta})
    if not t.get("refresh_token") or not t.get("id_token"):
        raise ErroCorreio("O Google não devolveu a autorização completa. Tente conectar de novo.")
    if GOOGLE["escopo"] not in t.get("scope", GOOGLE["escopo"]):
        raise ErroCorreio("Faltou marcar a permissão do Gmail na tela do Google. Conecte de novo e marque a caixinha.")
    corpo = t["id_token"].split(".")[1]
    end = json.loads(base64.urlsafe_b64decode(corpo + "=" * (-len(corpo) % 4)))["email"]
    antiga = next((c for c in contas() if c["tipo"] == "google" and c["email"] == end), {})
    return salvar_conta({**antiga, "tipo": "google", "email": end, "nome": antiga.get("nome", ""), "imap": "imap.gmail.com",
                         "imap_porta": 993, "smtp": "smtp.gmail.com", "smtp_porta": 465,
                         "cliente_id": credencial["cliente_id"], "cliente_segredo": credencial["cliente_segredo"],
                         "renovar": t["refresh_token"]})


# ====================================================================== conta IMAP/SMTP
_LIST = re.compile(rb'\((?P<flags>[^)]*)\) (?P<sep>"(?:\\.|[^"\\])"|NIL) (?P<nome>.+)')
_USO = {b"\\sent": "enviados", b"\\drafts": "rascunhos", b"\\trash": "lixeira", b"\\junk": "spam",
        b"\\archive": "arquivo", b"\\all": "arquivo"}
_NOMES = {"enviados": ("sent", "sent items", "sent messages", "enviados", "itens enviados", "enviadas"),
          "rascunhos": ("drafts", "rascunhos", "draft"), "lixeira": ("trash", "lixeira", "deleted items", "deleted messages",
                                                                    "itens excluidos", "itens excluídos"),
          "spam": ("junk", "spam", "junk e-mail", "lixo eletronico", "lixo eletrônico", "bulk mail"),
          "arquivo": ("archive", "arquivo", "arquivadas")}


def _local(conta) -> bool:
    return conta.get("imap") in ("127.0.0.1", "localhost")


def utf7(nome: str) -> str:
    """Nome de pasta com acento -> formato do IMAP (UTF-7 modificado)."""
    def cod(m):
        return "&" + base64.b64encode(m.group().encode("utf-16-be")).rstrip(b"=").decode().replace("/", ",") + "-"
    return re.sub(r"[^\x20-\x7e]+", cod, nome.replace("&", "&-"))


def de_utf7(nome: str) -> str:
    def dec(m):
        b = m.group(1)
        return "&" if not b else base64.b64decode(b.replace(",", "/") + "=" * (-len(b) % 4)).decode("utf-16-be", "replace")
    return re.sub(r"&([^-]*)-", dec, nome)


class ContaImap:
    """Uma conta ligada a um servidor. Toda a rede passa por uma trava: um pedido de cada vez."""

    def __init__(self, conta: dict):
        self.c = conta
        self.id = conta["id"]
        self.trava = threading.RLock()
        self.con = None
        self.mapa: dict[str, str] = {}
        self.sel = None
        self._token = ("", 0.0)

    # ---------------------------------------------------------- conexão
    def _acesso(self) -> str:
        if self._token[1] < time.time() + 60:
            t = _post(GOOGLE["token"], {"client_id": self.c["cliente_id"], "grant_type": "refresh_token",
                                        "client_secret": cofre.abrir(self.c.get("cliente_segredo_cifrada", "")),
                                        "refresh_token": cofre.abrir(self.c.get("renovar_cifrada", ""))})
            self._token = (t["access_token"], time.time() + float(t.get("expires_in", 3000)))
        return self._token[0]

    def _xoauth(self) -> str:
        return f"user={self.c['email']}\x01auth=Bearer {self._acesso()}\x01\x01"

    def _senha(self) -> str:
        s = cofre.abrir(self.c.get("senha_cifrada", ""))
        if not s:
            raise ErroCorreio("A senha guardada não pode ser lida neste computador. Digite-a de novo em «Contas».")
        return s

    def conectar(self):
        if self.con:
            try:
                self.con.noop()
                return self.con
            except (imaplib.IMAP4.error, OSError):
                self.desconectar()
        try:
            if _local(self.c):
                con = imaplib.IMAP4(self.c["imap"], self.c["imap_porta"], timeout=30)      # só testes neste computador
            else:
                ctx = ssl.create_default_context()
                if int(self.c["imap_porta"]) == 143:
                    con = imaplib.IMAP4(self.c["imap"], 143, timeout=30)
                    con.starttls(ctx)
                else:
                    con = imaplib.IMAP4_SSL(self.c["imap"], int(self.c["imap_porta"]), ssl_context=ctx, timeout=30)
            if self.c["tipo"] == "google":
                con.authenticate("XOAUTH2", lambda _: self._xoauth().encode())
            else:
                con._encoding = "utf-8"                    # senha com acento
                con.login(self.c.get("usuario") or self.c["email"], self._senha())
        except imaplib.IMAP4.error as e:
            raise ErroCorreio(f"O servidor recusou a entrada. Confira e-mail e senha (Gmail e Yahoo exigem «senha de app»).\n{e}"
                              ) from None
        except ssl.SSLError as e:
            raise ErroCorreio(f"Conexão segura recusada (certificado do servidor inválido): {e}") from None
        except OSError as e:
            raise ErroCorreio(f"Não foi possível conectar a {self.c['imap']}: {e}") from None
        self.con, self.sel = con, None
        self._mapear()
        return con

    def desconectar(self):
        con, self.con, self.sel = self.con, None, None
        if con:
            try:
                con.logout()
            except (imaplib.IMAP4.error, OSError):
                pass

    def _mapear(self):
        self.mapa = {"entrada": "INBOX"}
        nomes = []
        for lin in self.con.list()[1] or []:
            if isinstance(lin, tuple):
                lin = lin[0] + b" " + lin[1]
            m = _LIST.match(lin or b"")
            if not m:
                continue
            n = m["nome"].strip()
            n = (n[1:-1].replace(b'\\"', b'"').replace(b"\\\\", b"\\") if n.startswith(b'"') else n).decode("ascii", "replace")
            flags = m["flags"].lower().split()
            sep = m["sep"].strip(b'"').decode()
            if b"\\noselect" not in flags:
                nomes.append((n, sep))
            for f in flags:
                if f in _USO:
                    self.mapa.setdefault(_USO[f], n)
        for n, sep in nomes:
            fim = de_utf7(n).split(sep)[-1].lower() if sep else de_utf7(n).lower()
            for k, op in _NOMES.items():
                if fim in op:
                    self.mapa.setdefault(k, n)

    @staticmethod
    def _asp(n):
        return '"' + n.replace("\\", "\\\\").replace('"', '\\"') + '"'

    def _abrir(self, pasta: str, escrita=False):
        con = self.conectar()
        nome = self.mapa.get(pasta)
        if not nome:
            return None
        if self.sel != (pasta, escrita):
            ok, r = con.select(self._asp(nome), readonly=not escrita)
            if ok != "OK":
                raise ErroCorreio(f"Não consegui abrir a pasta {PASTAS[pasta]}: {r}")
            self.sel = (pasta, escrita)
            v = (con.response("UIDVALIDITY")[1] or [b""])[0]
            v = v.decode() if v else ""
            with _banco() as b:
                a = b.execute("SELECT v FROM validade WHERE conta=? AND pasta=?", (self.id, pasta)).fetchone()
                if a and v and a["v"] != v:            # o servidor renumerou a pasta: a cópia local não vale mais
                    b.execute("DELETE FROM msg WHERE conta=? AND pasta=?", (self.id, pasta))
                b.execute("REPLACE INTO validade VALUES(?,?,?)", (self.id, pasta, v))
        return con

    def _com(self, f):
        """Executa com a trava; se a conexão caiu, reconecta uma vez."""
        with self.trava:
            for t in (0, 1):
                try:
                    return f()
                except (imaplib.IMAP4.abort, OSError) as e:
                    self.desconectar()
                    if t:
                        raise ErroCorreio(f"A conexão com o servidor caiu: {e}") from None
                except imaplib.IMAP4.error as e:
                    raise ErroCorreio(f"O servidor respondeu com erro: {e}") from None

    # ---------------------------------------------------------- leitura
    def pastas(self) -> list[str]:
        with self.trava:
            return [p for p in PASTAS if not self.mapa or p in self.mapa]

    def sincronizar(self, pasta: str, limite: int = 150) -> int:
        """Traz os cabeçalhos das mais recentes. Devolve quantas são novas. Não marca nada como lido."""
        def f():
            con = self._abrir(pasta)
            if con is None:
                return 0
            con.noop()
            uids = [int(x) for x in (con.uid("SEARCH", "ALL")[1][0] or b"").split()]
            uids = uids[-limite:]
            with _banco() as b:
                tenho = {r["uid"] for r in b.execute("SELECT uid FROM msg WHERE conta=? AND pasta=?", (self.id, pasta))}
                b.executemany("DELETE FROM msg WHERE conta=? AND pasta=? AND uid=?",
                              [(self.id, pasta, u) for u in tenho - set(uids)])
            novos = [u for u in uids if u not in tenho]
            velhos = [u for u in uids if u in tenho]
            for i in range(0, len(novos), 50):
                self._baixar_cab(con, pasta, novos[i:i + 50])
            if velhos:
                with _banco() as b:
                    for r in con.uid("FETCH", self._conj(velhos), "(FLAGS)")[1] or []:
                        s = r if isinstance(r, bytes) else r[0] if r else b""
                        m = re.search(rb"UID (\d+)", s)
                        if m:
                            fl = s.lower()
                            b.execute("UPDATE msg SET lida=?, estrela=? WHERE conta=? AND pasta=? AND uid=?",
                                      (b"\\seen" in fl, b"\\flagged" in fl, self.id, pasta, int(m[1])))
            return len(novos)
        return self._com(f)

    @staticmethod
    def _conj(uids):
        uids, out, i = sorted(uids), [], 0
        while i < len(uids):
            j = i
            while j + 1 < len(uids) and uids[j + 1] == uids[j] + 1:
                j += 1
            out.append(f"{uids[i]}:{uids[j]}" if j > i else str(uids[i]))
            i = j + 1
        return ",".join(out)

    def _baixar_cab(self, con, pasta, uids):
        r = con.uid("FETCH", self._conj(uids), "(UID FLAGS BODYSTRUCTURE BODY.PEEK[HEADER.FIELDS (FROM TO SUBJECT DATE "
                                               "MESSAGE-ID)])")[1] or []
        linhas = []
        for i, x in enumerate(r):
            if not isinstance(x, tuple):
                continue
            depois = r[i + 1] if i + 1 < len(r) and isinstance(r[i + 1], bytes) else b""
            meta = x[0] + b" " + depois                       # alguns servidores mandam o UID depois do texto
            m = re.search(rb"UID (\d+)", meta)
            if not m:
                continue
            h, fl = email.message_from_bytes(x[1]), meta.lower()
            de = enderecos(texto_cab(h.get("From"))) or [("", texto_cab(h.get("From")))]
            linhas.append((self.id, pasta, int(m[1]), h.get("Message-ID") or "", de[0][1], de[0][0], texto_cab(h.get("To")),
                           texto_cab(h.get("Subject")), data_iso(h.get("Date")), "", b"\\seen" in fl, b"\\flagged" in fl,
                           b'"attachment"' in fl))
        with _banco() as b:
            b.executemany("INSERT OR REPLACE INTO msg(conta,pasta,uid,msgid,de,de_nome,para,assunto,data,resumo,lida,"
                          "estrela,anexo) VALUES(?,?,?,?,?,?,?,?,?,?,?,?,?)", linhas)

    def listar(self, pasta: str, termo: str = "", so_estrela=False, contato="") -> list[dict]:
        """Da cópia local (rápido, funciona sem internet). pasta "" = todas."""
        q, a = "conta=?", [self.id]
        if pasta:
            q, a = q + " AND pasta=?", a + [pasta]
        if so_estrela:
            q += " AND estrela=1 AND pasta NOT IN ('lixeira','spam')"
        if contato:
            q += " AND (de=? OR para LIKE ?)"
            a += [contato, f"%{contato}%"]
        for t in termo.split():
            q += " AND (assunto LIKE ? OR de LIKE ? OR de_nome LIKE ? OR para LIKE ? OR resumo LIKE ?)"
            a += [f"%{t}%"] * 5
        with _banco() as b:
            return [dict(r) for r in b.execute(f"SELECT conta,pasta,uid,msgid,de,de_nome,para,assunto,data,resumo,lida,"  # noqa: S608
                                               f"estrela,anexo FROM msg WHERE {q} ORDER BY data DESC LIMIT 2000", a)]

    def buscar_servidor(self, pasta: str, termo: str) -> int:
        """Procura no texto completo das mensagens, no servidor, e traz as que faltam."""
        def f():
            con = self._abrir(pasta)
            if con is None:
                return 0
            con.literal = termo.encode("utf-8")
            uids = [int(x) for x in (con.uid("SEARCH", "CHARSET", "UTF-8", "TEXT")[1][0] or b"").split()][-100:]
            with _banco() as b:
                tenho = {r["uid"] for r in b.execute("SELECT uid FROM msg WHERE conta=? AND pasta=?", (self.id, pasta))}
            falta = [u for u in uids if u not in tenho]
            if falta:
                self._baixar_cab(con, pasta, falta)
            with _banco() as b:                   # guarda o termo para a busca local também encontrar
                b.executemany("UPDATE msg SET resumo=resumo||' '||? WHERE conta=? AND pasta=? AND uid=?",
                              [(termo, self.id, pasta, u) for u in uids])
            return len(uids)
        return self._com(f)

    def abrir(self, pasta: str, uid: int) -> dict:
        with _banco() as b:
            r = b.execute("SELECT bruto FROM msg WHERE conta=? AND pasta=? AND uid=?", (self.id, pasta, uid)).fetchone()
        bruto = r["bruto"] if r else None
        if not bruto:
            def f():
                con = self._abrir(pasta)
                for x in con.uid("FETCH", str(uid), "(BODY.PEEK[])")[1] or []:
                    if isinstance(x, tuple):
                        return x[1]
                raise ErroCorreio("Esta mensagem não está mais no servidor. Atualize a lista.")
            bruto = self._com(f)
        d = interpretar(bruto)
        with _banco() as b:
            b.execute("UPDATE msg SET bruto=?, resumo=?, anexo=? WHERE conta=? AND pasta=? AND uid=?",
                      (bruto if len(bruto) < 8_000_000 else None, d["texto"][:2000], bool(d["anexos"]), self.id, pasta, uid))
        return d

    # ---------------------------------------------------------- ações
    def marcar(self, pasta: str, uids: list[int], lida: bool | None = None, estrela: bool | None = None):
        def f():
            con = self._abrir(pasta, True)
            for valor, flag, col in ((lida, "\\Seen", "lida"), (estrela, "\\Flagged", "estrela")):
                if valor is None:
                    continue
                ok, r = con.uid("STORE", self._conj(uids), "+FLAGS.SILENT" if valor else "-FLAGS.SILENT", f"({flag})")
                if ok != "OK":
                    raise ErroCorreio(f"O servidor não aceitou a mudança: {r}")
                with _banco() as b:
                    b.executemany(f"UPDATE msg SET {col}=? WHERE conta=? AND pasta=? AND uid=?",  # noqa: S608
                                  [(valor, self.id, pasta, u) for u in uids])
        self._com(f)

    def mover(self, pasta: str, uids: list[int], destino: str):
        def f():
            con = self._abrir(pasta, True)
            nome = self.mapa.get(destino)
            if not nome:
                raise ErroCorreio(f"Esta conta não tem a pasta «{PASTAS[destino]}».")
            conj = self._conj(uids)
            if "MOVE" in con.capabilities:
                ok, r = con.uid("MOVE", conj, self._asp(nome))
                if ok != "OK":
                    raise ErroCorreio(f"Não foi possível mover: {r}")
            else:
                ok, r = con.uid("COPY", conj, self._asp(nome))
                if ok != "OK":                       # sem a cópia garantida, nada é apagado da origem
                    raise ErroCorreio(f"Não foi possível mover: {r}")
                self._apagar_uids(con, conj)
            self._esquecer(pasta, uids)
        self._com(f)

    def excluir(self, pasta: str, uids: list[int]):
        """Da lixeira/rascunhos: apaga de vez. Das outras: vai para a lixeira."""
        if pasta not in ("lixeira", "rascunhos") and ("lixeira" in self.mapa or not self.con):
            self.mover(pasta, uids, "lixeira")
            return

        def f():
            con = self._abrir(pasta, True)
            self._apagar_uids(con, self._conj(uids))
            self._esquecer(pasta, uids)
        self._com(f)

    @staticmethod
    def _apagar_uids(con, conj):
        con.uid("STORE", conj, "+FLAGS.SILENT", "(\\Deleted)")
        if "UIDPLUS" in con.capabilities:
            con.uid("EXPUNGE", conj)                 # apaga só estas, não o que outros programas marcaram
        else:
            con.expunge()

    def _esquecer(self, pasta, uids):
        with _banco() as b:
            b.executemany("DELETE FROM msg WHERE conta=? AND pasta=? AND uid=?", [(self.id, pasta, u) for u in uids])

    # ---------------------------------------------------------- envio
    def enviar(self, para, assunto, texto, cc="", cco="", anexos=(), resposta=None):
        m = montar(self.c["email"], self.c.get("nome", ""), para, assunto, texto, cc, cco, anexos, resposta)
        destinos = [e for _, e in enderecos(f"{para},{cc},{cco}")]
        host, porta = self.c["smtp"], int(self.c["smtp_porta"])
        try:
            if _local(self.c):
                s = smtplib.SMTP(host, porta, timeout=60)
            elif porta == 465:
                s = smtplib.SMTP_SSL(host, porta, timeout=60, context=ssl.create_default_context())
            else:
                s = smtplib.SMTP(host, porta, timeout=60)
                s.starttls(context=ssl.create_default_context())
            with s:
                if self.c["tipo"] == "google":
                    s.ehlo()
                    s.auth("XOAUTH2", lambda _=None: self._xoauth(), initial_response_ok=True)
                else:
                    self._entrar_smtp(s, self.c.get("usuario") or self.c["email"], self._senha())
                recusados = s.send_message(m, self.c["email"], destinos)
        except smtplib.SMTPAuthenticationError:
            raise ErroCorreio("O servidor de envio recusou a senha. Confira em «Contas».") from None
        except smtplib.SMTPRecipientsRefused as e:
            raise ErroCorreio("Endereço recusado pelo servidor: " + ", ".join(e.recipients)) from None
        except (smtplib.SMTPException, OSError) as e:
            raise ErroCorreio(f"Não foi possível enviar: {e}") from None
        contato_usado(destinos, dict((e, n) for n, e in enderecos(f"{para},{cc},{cco}")))
        aviso = ""
        if recusados:
            aviso = "Não entregue para: " + ", ".join(recusados)
        if self.c["tipo"] != "google" and "gmail" not in host:       # o Gmail já guarda em Enviados sozinho
            try:
                self._anexar("enviados", m, "\\Seen")
            except ErroCorreio:
                aviso += " A mensagem foi enviada, mas não consegui guardar a cópia em Enviados."
        return aviso.strip()

    @staticmethod
    def _entrar_smtp(s, usuario, senha):
        if (usuario + senha).isascii():
            s.login(usuario, senha)
            return
        s.ehlo_or_helo_if_needed()                     # o smtplib não aceita senha com acento
        cod, r = s.docmd("AUTH", "PLAIN " + base64.b64encode(f"\0{usuario}\0{senha}".encode()).decode())
        if cod != 235:
            raise smtplib.SMTPAuthenticationError(cod, r)

    def _anexar(self, pasta, m, flag):
        def f():
            con = self.conectar()
            nome = self.mapa.get(pasta)
            if not nome:
                raise ErroCorreio(f"Esta conta não tem a pasta «{PASTAS[pasta]}».")
            ok, r = con.append(self._asp(nome), f"({flag})", imaplib.Time2Internaldate(time.time()), m.as_bytes())
            if ok != "OK":
                raise ErroCorreio(f"O servidor não guardou a mensagem: {r}")
        self._com(f)

    def salvar_rascunho(self, para, assunto, texto, cc="", cco="", anexos=(), resposta=None, anterior=None):
        para, cc = (", ".join(email.utils.formataddr(x) for x in enderecos(v)) for v in (para, cc))   # só os completos
        m = montar(self.c["email"], self.c.get("nome", ""), para if enderecos(para) else self.c["email"], assunto, texto, cc,
                   "", anexos, resposta)
        if not enderecos(para):
            del m["To"]
        self._anexar("rascunhos", m, "\\Draft")
        if anterior:
            self.excluir("rascunhos", [anterior])


# ====================================================================== motores por conta
_motores: dict[str, object] = {}


def motor(conta: dict):
    if conta["id"] not in _motores:
        if conta["tipo"] == "interno":
            import correio_interno
            _motores[conta["id"]] = correio_interno.ContaInterna(conta)
        else:
            _motores[conta["id"]] = ContaImap(conta)
    return _motores[conta["id"]]


def esquecer_motor(ident: str) -> None:
    _motores.pop(ident, None)


def enviar_por(conta_id: str | None, para: str, assunto: str, texto: str, anexos=()) -> str:
    """Envio por outras partes do app (relatório mensal, linha de comando). Usa a conta pedida ou a primeira."""
    cs = contas()
    c = next((x for x in cs if x["id"] == conta_id), cs[0] if cs and not conta_id else None)
    if not c:
        raise ErroCorreio("Nenhuma conta de e-mail configurada. Abra «Correio» e conecte uma conta.")
    return motor(c).enviar(para, assunto, texto, anexos=anexos)


# ====================================================================== contatos
_tc = threading.Lock()


def _arq_contatos():
    return os.path.join(config.pasta_config(), "correio_contatos.json")


def _ler_contatos() -> dict:
    try:
        with open(_arq_contatos(), encoding="utf-8") as f:
            return json.load(f)
    except (OSError, ValueError):
        return {}


def _gravar_contatos(d):
    tmp = _arq_contatos() + ".tmp"
    with open(tmp, "w", encoding="utf-8") as f:
        json.dump(d, f, ensure_ascii=False, indent=1)
    os.replace(tmp, _arq_contatos())


def contato_usado(ends, nomes=None) -> None:
    with _tc:
        d = _ler_contatos()
        for e in ends:
            c = d.setdefault(e.lower(), {"nome": "", "vezes": 0, "favorito": False})
            c["vezes"] += 1
            c["ultima"] = dt.datetime.now().isoformat(timespec="seconds")
            c["nome"] = c["nome"] or (nomes or {}).get(e, "")
        _gravar_contatos(d)


def alterar_contato(end: str, **kw) -> None:
    with _tc:
        d = _ler_contatos()
        d.setdefault(end.lower(), {"nome": "", "vezes": 0, "favorito": False}).update(kw)
        _gravar_contatos(d)


def remover_contato(end: str) -> None:
    with _tc:
        d = _ler_contatos()
        d.pop(end.lower(), None)
        _gravar_contatos(d)


def contatos() -> list[dict]:
    """Favoritos primeiro, depois os mais frequentes."""
    return sorted(({"email": e, **c} for e, c in _ler_contatos().items()),
                  key=lambda c: (not c.get("favorito"), -c.get("vezes", 0), c["email"]))


def citar(d: dict, encaminhar=False) -> str:
    q = dt.datetime.fromisoformat(d["data"]).strftime("%d/%m/%Y às %H:%M")
    if encaminhar:
        return f"\n\n---------- Mensagem encaminhada ----------\nDe: {d['de']}\nData: {q}\nAssunto: {d['assunto']}\n" \
               f"Para: {d['para']}\n\n{d['texto']}"
    return f"\n\nEm {q}, {d['de']} escreveu:\n" + "\n".join("> " + l for l in d["texto"].split("\n"))


def pagina_html(d: dict) -> str:
    return html_seguro(d["html"] or f"<pre style='white-space:pre-wrap'>{html.escape(d['texto'])}</pre>")


# ====================================================================== avisos (sino)
def _verificar() -> list[dict]:
    out = []
    for c in contas():
        if not c.get("avisar", True):
            continue
        try:
            m = motor(c)
            m.sincronizar("entrada")
            primeira = not c.get("avisado")
            ref = c.get("avisado", "")
            novas = [x for x in m.listar("entrada") if not x["lida"] and x["data"] > ref]
            if not primeira:
                for x in novas[:10]:
                    out.append({"tipo": "correio", "titulo": f"Mensagem de {x['de_nome'] or x['de']}",
                                "texto": x["assunto"] or "(sem assunto)", "chave": "correio",
                                "id_unico": f"correio:{c['id']}:{x['msgid'] or x['uid']}"})
            agora = max([x["data"] for x in novas] + [ref or dt.datetime.now().isoformat(timespec="seconds")])
            atual = next((x for x in contas() if x["id"] == c["id"]), None)
            if atual and atual.get("avisado") != agora:
                salvar_conta({**atual, "avisado": agora})
        except Exception:  # noqa: BLE001 — sem internet agora; tenta na próxima
            continue
    return out


import notificacoes  # noqa: E402

notificacoes.registrar_verificador("correio", _verificar)
