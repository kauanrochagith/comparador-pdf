"""Gera um arquivo de licença do GoDocs (uso do dono do app, fora do executável).

Uso:
    python ferramentas_dev/gerar_licenca.py "Empresa Cliente LTDA" 2027-12-31 [saida.lic] [--chave caminho.pem]
    (validade vazia "" = sem data de término)

A chave privada fica em Documentos\\GoDocs-licencas\\chave_privada_licenca.pem. NUNCA a coloque no GitHub:
quem tiver a chave consegue gerar licenças.
"""
import base64
import datetime as dt
import json
import os
import sys

from cryptography.hazmat.primitives import serialization

PADRAO = os.path.join(os.path.expanduser("~"), "Documents", "GoDocs-licencas", "chave_privada_licenca.pem")


def gerar(empresa: str, validade: str, chave_pem: str = PADRAO) -> dict:
    if validade:
        dt.date.fromisoformat(validade)
    with open(chave_pem, "rb") as f:
        k = serialization.load_pem_private_key(f.read(), None)
    d = {"produto": "GoDocs", "empresa": empresa, "validade": validade, "emitida": dt.date.today().isoformat()}
    canon = json.dumps(d, ensure_ascii=False, sort_keys=True, separators=(",", ":")).encode("utf-8")
    d["assinatura"] = base64.b64encode(k.sign(canon)).decode()
    return d


if __name__ == "__main__":
    args = [a for a in sys.argv[1:] if not a.startswith("--chave")]
    chave = next((a.split("=", 1)[1] for a in sys.argv[1:] if a.startswith("--chave=")), PADRAO)
    if len(args) < 2:
        print(__doc__)
        sys.exit(2)
    lic = gerar(args[0], args[1], chave)
    saida = args[2] if len(args) > 2 else f"GoDocs - {args[0]}.lic"
    with open(saida, "w", encoding="utf-8") as f:
        json.dump(lic, f, ensure_ascii=False, indent=1)
    print("Licença gerada:", os.path.abspath(saida))
