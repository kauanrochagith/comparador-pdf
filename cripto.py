"""Leitura e gravação segura dos arquivos de dados (JSON) do app.

- Cópia da última versão boa (.bak) a cada gravação; arquivo danificado volta sozinho dessa cópia.
- Proteção por senha (opcional) da pasta de dados (local ou da equipe): AES-256-GCM com chave tirada da senha
  (PBKDF2-SHA256, 390 mil voltas). Sem a senha, os arquivos são ilegíveis.
"""
from __future__ import annotations

import base64
import json
import os
import threading

MARCA = b"GODOCS-ENC1:"
ARQ_PROTECAO = "protecao.json"
ITERACOES = 390_000
_chaves: dict[str, bytes] = {}
_tr = threading.RLock()
problemas: list[str] = []          # arquivos restaurados da cópia (o app mostra no sino)


class PrecisaSenha(PermissionError):
    """A pasta de dados está protegida e a senha ainda não foi digitada nesta sessão."""

    def __init__(self, pasta: str):
        super().__init__("Os dados do GoDocs estão protegidos por senha. Digite a senha da equipe para continuar.")
        self.pasta = pasta


class SenhaErrada(ValueError):
    pass


# ------------------------------------------------------------------ chave
def _pasta_de(caminho: str) -> str:
    """Pasta de dados à qual o arquivo pertence (a que tem o protecao.json, subindo até 2 níveis)."""
    p = os.path.dirname(os.path.abspath(caminho))
    for _ in range(3):
        if os.path.isfile(os.path.join(p, ARQ_PROTECAO)):
            return p
        p2 = os.path.dirname(p)
        if p2 == p:
            break
        p = p2
    return ""


def protegida(pasta: str) -> bool:
    return os.path.isfile(os.path.join(pasta, ARQ_PROTECAO))


def _derivar(senha: str, sal: bytes, it: int = ITERACOES) -> bytes:
    import hashlib
    return hashlib.pbkdf2_hmac("sha256", senha.encode("utf-8"), sal, it, 32)


def _aes(chave: bytes):
    from cryptography.hazmat.primitives.ciphers.aead import AESGCM
    return AESGCM(chave)


def _info(pasta: str) -> dict:
    with open(os.path.join(pasta, ARQ_PROTECAO), encoding="utf-8") as f:
        return json.load(f)


def _confere(chave: bytes, info: dict) -> bool:
    try:
        v = base64.b64decode(info["verificador"])
        return _aes(chave).decrypt(v[:12], v[12:], b"GoDocs") == b"GoDocs-ok"
    except Exception:  # noqa: BLE001
        return False


def _id_pasta(pasta: str) -> str:
    return os.path.normcase(os.path.abspath(pasta))


def chave(pasta: str) -> bytes | None:
    """Chave da pasta protegida (None se não for protegida). Sem a senha nesta sessão: PrecisaSenha."""
    if not pasta or not protegida(pasta):
        return None
    k = _chaves.get(_id_pasta(pasta))
    if k:
        return k
    lembrada = _lembrada(pasta)
    if lembrada:
        _chaves[_id_pasta(pasta)] = lembrada
        return lembrada
    raise PrecisaSenha(pasta)


def _lembrada(pasta: str) -> bytes | None:
    try:
        import config
        import cofre
        s = (config.ler().get("chaves_lembradas") or {}).get(_id_pasta(pasta))
        if not s:
            return None
        k = base64.b64decode(cofre.abrir(s))
        return k if _confere(k, _info(pasta)) else None
    except Exception:  # noqa: BLE001
        return None


def _lembrar(pasta: str, k: bytes | None) -> None:
    import config
    import cofre
    lst = dict(config.ler().get("chaves_lembradas") or {})
    if k is None:
        lst.pop(_id_pasta(pasta), None)
    else:
        lst[_id_pasta(pasta)] = cofre.proteger(base64.b64encode(k).decode())   # cifrado pelo Windows, só este usuário
    config.gravar(chaves_lembradas=lst)


def desbloquear(pasta: str, senha: str, lembrar: bool = False) -> None:
    info = _info(pasta)
    k = _derivar(senha, base64.b64decode(info["sal"]), int(info.get("iteracoes", ITERACOES)))
    if not _confere(k, info):
        raise SenhaErrada("Senha incorreta.")
    _chaves[_id_pasta(pasta)] = k
    if lembrar:
        _lembrar(pasta, k)


def esquecer(pasta: str) -> None:
    _chaves.pop(_id_pasta(pasta), None)
    _lembrar(pasta, None)


# ------------------------------------------------------------------ codificar
def cifrar(dados: bytes, k: bytes) -> bytes:
    n = os.urandom(12)
    return MARCA + base64.b64encode(n + _aes(k).encrypt(n, dados, b"GoDocs"))


def decifrar(dados: bytes, k: bytes) -> bytes:
    bruto = base64.b64decode(dados[len(MARCA):])
    return _aes(k).decrypt(bruto[:12], bruto[12:], b"GoDocs")


def _decodificar(bruto: bytes, caminho: str) -> bytes:
    if not bruto.startswith(MARCA):
        return bruto
    pasta = _pasta_de(caminho)
    if not pasta:
        raise PrecisaSenha(os.path.dirname(caminho))
    return decifrar(bruto, chave(pasta))


def ler_json(caminho: str, padrao=None):
    """Conteúdo do arquivo; se danificado, volta da cópia .bak (e anota em `problemas`). FileNotFoundError passa."""
    with _tr:
        try:
            with open(caminho, "rb") as f:
                bruto = f.read()
            return json.loads(_decodificar(bruto, caminho).decode("utf-8"))
        except (PrecisaSenha, FileNotFoundError):
            raise
        except (ValueError, UnicodeDecodeError, Exception) as e:  # noqa: BLE001 — danificado ou chave errada
            from cryptography.exceptions import InvalidTag
            if isinstance(e, OSError) and not isinstance(e, FileNotFoundError):
                raise
            bak = caminho + ".bak"
            if os.path.isfile(bak):
                try:
                    with open(bak, "rb") as f:
                        d = json.loads(_decodificar(f.read(), bak).decode("utf-8"))
                    _guardar_estragado(caminho)
                    _gravar_bruto(caminho, open(bak, "rb").read())
                    problemas.append(f"{os.path.basename(caminho)} estava danificado e voltou da última cópia boa.")
                    return d
                except (ValueError, UnicodeDecodeError, InvalidTag):
                    pass
            _guardar_estragado(caminho)
            problemas.append(f"{os.path.basename(caminho)} estava danificado e não havia cópia boa; uma cópia do arquivo "
                             f"estragado ficou em {os.path.basename(caminho)}.danificado.")
            if padrao is None:
                raise ValueError(f"Arquivo danificado: {caminho}") from None
            return padrao


def _guardar_estragado(caminho: str) -> None:
    copia = caminho + ".danificado"
    try:
        if os.path.exists(copia):
            os.remove(copia)
        os.replace(caminho, copia)
    except OSError:
        pass


def _gravar_bruto(caminho: str, bruto: bytes) -> None:
    tmp = f"{caminho}.{os.getpid()}.{threading.get_ident()}.tmp"
    with open(tmp, "wb") as f:
        f.write(bruto)
        f.flush()
        os.fsync(f.fileno())          # garante no disco (queda de energia no meio não estraga o arquivo)
    os.replace(tmp, caminho)


def gravar_json(caminho: str, dados, indent: int | None = 1, copia: bool = True) -> None:
    """Grava (cifrado se a pasta for protegida) e guarda a versão anterior em .bak (copia=False: sem cópia)."""
    with _tr:
        bruto = json.dumps(dados, ensure_ascii=False, indent=indent).encode("utf-8")
        pasta = _pasta_de(caminho)
        if pasta:
            bruto = cifrar(bruto, chave(pasta))
        if copia and os.path.isfile(caminho):
            try:
                with open(caminho, "rb") as f:
                    atual = f.read()
                json.loads(_decodificar(atual, caminho).decode("utf-8"))        # só guarda cópia se a atual estiver boa
                _gravar_bruto(caminho + ".bak", atual)
            except Exception:  # noqa: BLE001
                pass
        _gravar_bruto(caminho, bruto)


# ------------------------------------------------------------------ ligar / desligar a proteção
def _arquivos(pasta: str) -> list[str]:
    """Arquivos de dados da pasta que o app lê por este módulo."""
    fora = {"config.json", "espaco.json", ARQ_PROTECAO, "notificacoes.json", "correio_contas.json", "correio_contatos.json",
            "outlook_baixados.json", "pasta_automatica.json"}
    out = [os.path.join(pasta, n) for n in os.listdir(pasta) if n.endswith(".json") and n not in fora]
    for sub in ("aprovacoes", "correio"):
        raiz = os.path.join(pasta, sub)
        for r, _, ns in os.walk(raiz):
            out += [os.path.join(r, n) for n in ns if n.endswith(".json")]
    return out


def ligar(pasta: str, senha: str, repetir: str, lembrar: bool = False) -> int:
    if protegida(pasta):
        raise ValueError("Esta pasta já está protegida.")
    if senha != repetir:
        raise ValueError("As senhas digitadas são diferentes.")
    if len(senha) < 8:
        raise ValueError("Use uma senha com pelo menos 8 caracteres (frase curta é ótima).")
    sal = os.urandom(16)
    k = _derivar(senha, sal)
    n = os.urandom(12)
    info = {"versao": 1, "sal": base64.b64encode(sal).decode(), "iteracoes": ITERACOES,
            "verificador": base64.b64encode(n + _aes(k).encrypt(n, b"GoDocs-ok", b"GoDocs")).decode()}
    with _tr:
        arqs = _arquivos(pasta)
        conteudos = {}
        for a in arqs:
            with open(a, "rb") as f:
                b = f.read()
            json.loads(b.decode("utf-8"))      # tudo tem de estar legível antes de começar
            conteudos[a] = b
        with open(os.path.join(pasta, ARQ_PROTECAO), "w", encoding="utf-8") as f:
            json.dump(info, f)
        _chaves[_id_pasta(pasta)] = k
        for a, b in conteudos.items():
            _gravar_bruto(a, cifrar(b, k))
            if os.path.isfile(a + ".bak"):
                os.remove(a + ".bak")       # a cópia antiga estava aberta
        if lembrar:
            _lembrar(pasta, k)
    return len(conteudos)


def desligar(pasta: str, senha: str) -> int:
    desbloquear(pasta, senha)
    k = _chaves[_id_pasta(pasta)]
    with _tr:
        arqs = _arquivos(pasta)
        claros = {}
        for a in arqs:
            with open(a, "rb") as f:
                b = f.read()
            claros[a] = decifrar(b, k) if b.startswith(MARCA) else b
        for a, b in claros.items():
            _gravar_bruto(a, b)
            if os.path.isfile(a + ".bak"):
                os.remove(a + ".bak")
        os.remove(os.path.join(pasta, ARQ_PROTECAO))
        esquecer(pasta)
    return len(claros)


# ------------------------------------------------------------------ verificação ao abrir
def verificar(pastas: list[str]) -> list[str]:
    """Abre todos os arquivos de dados; os danificados voltam da cópia. Devolve o que foi consertado."""
    antes = len(problemas)
    for p in dict.fromkeys(pastas):
        if not os.path.isdir(p):
            continue
        for a in _arquivos(p):
            try:
                ler_json(a, padrao=[])
            except PrecisaSenha:
                return problemas[antes:]
            except (OSError, ValueError):
                pass
    return problemas[antes:]
