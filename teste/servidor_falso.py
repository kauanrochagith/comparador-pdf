"""Servidores de mentira (IMAP, SMTP e autorização do Google) só neste computador, para testar o correio
sem tocar em nenhuma caixa de verdade."""
import base64, http.server, json, re, socketserver, threading, urllib.parse
from email import message_from_bytes

PASTAS = {"INBOX": "", "Enviados": "\\Sent", "Rascunhos": "\\Drafts", "Lixeira": "\\Trash", "Arquivo": "\\Archive", "Spam": "\\Junk"}


class Estado:
    def __init__(s, move=True, rotulos=True):
        s.msgs = {p: {} for p in PASTAS}      # pasta -> uid -> [flags, bytes]
        s.prox = 1; s.enviados = []; s.move = move; s.rotulos = rotulos; s.logins = []; s.validade = 1; s.token = "TOK1"

    def por(s, pasta, bruto, flags=()):
        s.msgs[pasta][s.prox] = [set(flags), bruto]; s.prox += 1; return s.prox - 1


def imap(est):
    class H(socketserver.StreamRequestHandler):
        def diz(s, *l):
            for x in l: s.wfile.write((x if isinstance(x, bytes) else x.encode()) + b"\r\n")

        def uids(s, c):
            out = set()
            for p in c.split(","):
                a, _, b = p.partition(":"); out |= set(range(int(a), int(b or a) + 1))
            return [u for u in sorted(est.msgs[s.p]) if u in out]

        def linha(s):
            l = s.rfile.readline()
            if not l: return None
            while True:
                m = re.search(rb"\{(\d+)\}\r\n$", l)
                if not m: return l.rstrip(b"\r\n")
                s.diz("+ ok"); l = l[:m.start()] + b"\x00" + base64.b64encode(s.rfile.read(int(m[1]))) + b"\x00" + s.rfile.readline()

        def handle(s):
            s.p = None; s.diz("* OK pronto")
            while (l := s.linha()) is not None:
                tag, _, r = l.decode("latin-1").partition(" "); cmd, _, arg = r.partition(" "); cmd = cmd.upper()
                if cmd == "UID": cmd, _, arg = arg.partition(" "); cmd = "UID " + cmd.upper()
                fim = f"{tag} OK feito"
                if cmd == "CAPABILITY": s.diz("* CAPABILITY IMAP4rev1 UIDPLUS" + (" MOVE" if est.move else ""))
                elif cmd == "LOGIN":
                    est.logins.append(arg)
                    if "errada" in arg: fim = f"{tag} NO senha"
                elif cmd == "AUTHENTICATE":
                    s.diz("+ "); x = base64.b64decode(s.rfile.readline()).decode(); est.logins.append(x)
                    if f"Bearer {est.token}\x01" not in x: fim = f"{tag} NO token"
                elif cmd == "LIST":
                    for n, f in PASTAS.items(): s.diz(f'* LIST (\\HasNoChildren{" " + f if f and est.rotulos else ""}) "/" "{n}"')
                elif cmd in ("SELECT", "EXAMINE"):
                    s.p = arg.strip('"'); s.ro = cmd == "EXAMINE"
                    s.diz(f"* {len(est.msgs[s.p])} EXISTS", f"* OK [UIDVALIDITY {est.validade}] ok")
                elif cmd == "UID SEARCH":
                    us = sorted(est.msgs[s.p])
                    if "TEXT" in arg:
                        t = base64.b64decode(arg.split("\x00")[1]).decode().lower()
                        us = [u for u in us if t in b"".join((x.get_payload(decode=True) or b"") for x in message_from_bytes(est.msgs[s.p][u][1]).walk()).decode("utf-8", "replace").lower()]
                    s.diz("* SEARCH " + " ".join(map(str, us)))
                elif cmd == "UID FETCH":
                    c, _, it = arg.partition(" ")
                    for n, u in enumerate(s.uids(c), 1):
                        fl, b = est.msgs[s.p][u]; f = " ".join(sorted(fl))
                        if "BODY.PEEK[]" in it: s.diz(b"* %d FETCH (UID %d BODY[] {%d}" % (n, u, len(b)) + b"\r\n" + b + b")")
                        elif "HEADER" in it:
                            h = b.split(b"\r\n\r\n")[0] + b"\r\n\r\n"; at = '("attachment" NIL)' if b"attachment;" in b else "NIL"
                            s.diz(f"* {n} FETCH (FLAGS ({f}) BODYSTRUCTURE ({at}) BODY[HEADER.FIELDS (FROM)] {{{len(h)}}}".encode() + b"\r\n" + h + f" UID {u})".encode())
                        else: s.diz(f"* {n} FETCH (UID {u} FLAGS ({f}))")
                elif cmd == "UID STORE":
                    c, op, fl = arg.split(" ", 2); fl = set(fl.strip("()").split())
                    if s.ro: fim = f"{tag} NO somente leitura"
                    else:
                        for u in s.uids(c): est.msgs[s.p][u][0] = est.msgs[s.p][u][0] | fl if op[0] == "+" else est.msgs[s.p][u][0] - fl
                elif cmd in ("UID COPY", "UID MOVE"):
                    c, d = arg.split(" ", 1)
                    for u in s.uids(c):
                        est.por(d.strip('"'), est.msgs[s.p][u][1], est.msgs[s.p][u][0])
                        if cmd == "UID MOVE": del est.msgs[s.p][u]
                elif cmd in ("UID EXPUNGE", "EXPUNGE"):
                    for u in (s.uids(arg) if arg else list(est.msgs[s.p])):
                        if "\\Deleted" in est.msgs[s.p][u][0]: del est.msgs[s.p][u]
                elif cmd == "APPEND":
                    m = re.match(r'"([^"]+)" \(([^)]*)\)', arg); est.por(m[1], base64.b64decode(arg.split("\x00")[1]), m[2].split())
                elif cmd == "LOGOUT": s.diz("* BYE", fim); return
                s.diz(fim)
    return _subir(H)


def smtp(est):
    class H(socketserver.StreamRequestHandler):
        def handle(s):
            d = lambda t: s.wfile.write(t.encode() + b"\r\n")
            d("220 oi"); para = []
            while l := s.rfile.readline():
                t = l.decode().strip(); c = t.split(" ")[0].upper()
                if c == "EHLO": d("250-oi"); d("250 AUTH LOGIN PLAIN XOAUTH2")
                elif c == "AUTH":
                    x = base64.b64decode(t.split()[2]).decode(); est.logins.append("smtp " + x)
                    d("535 nao" if "errada" in x or ("Bearer" in x and est.token not in x) else "235 ok")
                elif c == "RCPT": para.append(re.search("<(.*)>", t)[1]); d("550 nao" if "recusa" in t else "250 ok")
                elif c == "DATA":
                    d("354 vai"); b = b""
                    while not b.endswith(b"\r\n.\r\n"): b += s.rfile.readline()
                    est.enviados.append((para, b[:-3])); para = []; d("250 ok")
                elif c == "QUIT": d("221 tchau"); return
                else: d("250 ok")
    return _subir(H)


def google(est):
    """Devolve (porta, função que faz o papel do navegador)."""
    import hashlib, urllib.request
    ped = {}

    class H(http.server.BaseHTTPRequestHandler):
        def do_POST(s):
            q = dict(urllib.parse.parse_qsl(s.rfile.read(int(s.headers["Content-Length"])).decode())); r = {"error": "invalid_grant"}
            if q.get("grant_type") == "authorization_code" and q["code"] == "COD" and base64.urlsafe_b64encode(hashlib.sha256(q["code_verifier"].encode()).digest()).rstrip(b"=").decode() == ped["code_challenge"]:
                p = base64.urlsafe_b64encode(json.dumps({"email": "teste@gmail.com"}).encode()).decode().rstrip("=")
                r = {"access_token": est.token, "refresh_token": "REN", "id_token": f"a.{p}.b", "expires_in": 3600, "scope": "https://mail.google.com/ openid"}
            elif q.get("grant_type") == "refresh_token" and q["refresh_token"] == "REN": r = {"access_token": est.token, "expires_in": 3600}
            b = json.dumps(r).encode(); s.send_response(400 if "error" in r else 200); s.end_headers(); s.wfile.write(b)

        def log_message(s, *a): pass
    srv = http.server.ThreadingHTTPServer(("127.0.0.1", 0), H); threading.Thread(target=srv.serve_forever, daemon=True).start()

    def navegador(url, estado=None, erro=False):
        q = dict(urllib.parse.parse_qsl(urllib.parse.urlsplit(url).query)); ped.update(q)
        vai = {"state": estado or q["state"], **({"error": "access_denied"} if erro else {"code": "COD"})}

        def ir():
            try: urllib.request.urlopen(q["redirect_uri"] + "/?" + urllib.parse.urlencode(vai)).read()
            except Exception: pass
        threading.Thread(target=ir, daemon=True).start()
    return srv.server_port, navegador


def _subir(h):
    class S(socketserver.ThreadingTCPServer): daemon_threads = True; allow_reuse_address = True
    s = S(("127.0.0.1", 0), h); threading.Thread(target=s.serve_forever, daemon=True).start()
    return s.server_address[1]
