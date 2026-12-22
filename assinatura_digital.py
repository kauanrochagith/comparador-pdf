"""Assinatura digital com certificado A1 (.pfx/.p12), padrão PAdES (aceito para certificados ICP-Brasil),
e verificação das assinaturas existentes num PDF.

A assinatura é gravada como atualização incremental: o conteúdo original não muda e qualquer
alteração posterior invalida a assinatura. A cadeia ICP-Brasil é verificada pelo leitor (ex.:
Adobe, validar.iti.gov.br); aqui conferimos a integridade e quem assinou."""
from __future__ import annotations

import datetime as dt
import os
import tempfile
from dataclasses import dataclass


import logging

for _n in ("pyhanko", "pyhanko_certvalidator"):
    logging.getLogger(_n).setLevel(logging.CRITICAL)


class ErroAssinatura(ValueError):
    pass


def _carregar(pfx: str, senha: str):
    from pyhanko.sign import signers
    if not os.path.isfile(pfx):
        raise ErroAssinatura("Escolha o arquivo do certificado (.pfx ou .p12).")
    try:
        s = signers.SimpleSigner.load_pkcs12(pfx, passphrase=(senha or "").encode("utf-8"))
    except Exception as e:  # noqa: BLE001
        raise ErroAssinatura(f"Não foi possível abrir o certificado. A senha está correta? ({e})") from None
    if s is None or s.signing_cert is None:
        raise ErroAssinatura("Não foi possível abrir o certificado. A senha está correta?")
    return s


# ============================================================================ certificados do Windows (A3 / A1 instalado)

_PS_LISTAR = (
    "Get-ChildItem Cert:\\CurrentUser\\My | Where-Object { $_.HasPrivateKey -and $_.NotAfter -gt (Get-Date) } | "
    "ForEach-Object { [pscustomobject]@{T=$_.Thumbprint; S=$_.GetNameInfo('SimpleName',$false); "
    "I=$_.GetNameInfo('SimpleName',$true); V=$_.NotAfter.ToString('dd/MM/yyyy'); "
    "D=[Convert]::ToBase64String($_.RawData)} } | ConvertTo-Json -Compress")

_PS_ASSINAR = (
    "$ErrorActionPreference='Stop'; $c = Get-Item ('Cert:\\CurrentUser\\My\\' + $env:CPDF_CERT); "
    "$k = [System.Security.Cryptography.X509Certificates.RSACertificateExtensions]::GetRSAPrivateKey($c); "
    "$d = [Convert]::FromBase64String([Console]::In.ReadToEnd().Trim()); "
    "$h = [System.Security.Cryptography.HashAlgorithmName]::$env:CPDF_HASH; "
    "$s = $k.SignData($d, $h, [System.Security.Cryptography.RSASignaturePadding]::Pkcs1); "
    "[Convert]::ToBase64String($s)")


def _powershell(script: str, entrada: str = "", env: dict | None = None, timeout: int = 180) -> str:
    import subprocess
    e = dict(os.environ)
    e.update(env or {})
    r = subprocess.run(["powershell", "-NoProfile", "-NonInteractive", "-Command", script], input=entrada,
                       capture_output=True, text=True, timeout=timeout, env=e,
                       creationflags=getattr(subprocess, "CREATE_NO_WINDOW", 0))
    if r.returncode != 0:
        raise ErroAssinatura("O Windows não conseguiu usar o certificado: "
                             + (r.stderr.strip().splitlines() or ["erro desconhecido"])[-1])
    return r.stdout.strip()


def certificados_windows() -> list[dict]:
    """Certificados com chave privada no Windows (A1 instalado ou A3 em token/cartão com o driver instalado)."""
    import json
    saida = _powershell(_PS_LISTAR, timeout=60)
    if not saida:
        return []
    dados = json.loads(saida)
    dados = dados if isinstance(dados, list) else [dados]
    return [{"thumbprint": d["T"], "titular": d["S"], "emissor": d["I"], "valido_ate": d["V"], "der": d["D"]}
            for d in dados]


def _signer_windows(thumbprint: str):
    import base64

    from asn1crypto import x509 as ax509
    from pyhanko.sign.signers.pdf_cms import Signer
    from pyhanko_certvalidator.registry import SimpleCertificateStore

    cert = next((c for c in certificados_windows() if c["thumbprint"].upper() == thumbprint.upper()), None)
    if cert is None:
        raise ErroAssinatura("Certificado não encontrado no Windows (o token está conectado?).")
    x = ax509.Certificate.load(base64.b64decode(cert["der"]))
    if x.public_key.algorithm != "rsa":
        raise ErroAssinatura("Só certificados RSA são suportados (padrão da ICP-Brasil).")

    class SignerWindows(Signer):
        async def async_sign_raw(self, data: bytes, digest_algorithm: str, dry_run=False) -> bytes:
            if dry_run:
                return bytes(x.public_key.byte_size)
            nome = {"sha256": "SHA256", "sha384": "SHA384", "sha512": "SHA512", "sha1": "SHA1"}[digest_algorithm]
            b64 = _powershell(_PS_ASSINAR, base64.b64encode(data).decode(),
                              {"CPDF_CERT": thumbprint, "CPDF_HASH": nome})
            return base64.b64decode(b64)

    return SignerWindows(signing_cert=x, cert_registry=SimpleCertificateStore.from_certs([x]))


def info_certificado(pfx: str, senha: str, thumbprint: str | None = None) -> dict:
    if thumbprint:
        c = next((c for c in certificados_windows() if c["thumbprint"].upper() == thumbprint.upper()), None)
        if c is None:
            raise ErroAssinatura("Certificado não encontrado no Windows (o token está conectado?).")
        nome, _, doc = c["titular"].partition(":")
        return {"titular": nome, "documento": doc, "emissor": c["emissor"], "valido_ate": c["valido_ate"],
                "vencido": False}
    s = _carregar(pfx, senha)
    c = s.signing_cert
    cn = c.subject.native.get("common_name", "")
    nome, _, doc = cn.partition(":")         # ICP-Brasil: "NOME DO TITULAR:CPF ou CNPJ"
    validade = c["tbs_certificate"]["validity"]["not_after"].native
    return {"titular": nome or cn, "documento": doc, "emissor": c.issuer.native.get("common_name", ""),
            "valido_ate": validade.strftime("%d/%m/%Y"),
            "vencido": validade < dt.datetime.now(dt.timezone.utc)}


def _nome_campo(caminho: str) -> str:
    import pymupdf
    with pymupdf.open(caminho) as d:
        existentes = {w.field_name for p in d for w in (p.widgets() or [])}
    k = 1
    while f"Assinatura{k}" in existentes:
        k += 1
    return f"Assinatura{k}"


def assinar(entrada: str, saida: str, pfx: str, senha: str, visivel: bool = True, pagina: int = -1,
            posicao: str = "inferior direita", motivo: str = "", local: str = "",
            thumbprint: str | None = None) -> str:
    import pymupdf
    from pyhanko import stamp
    from pyhanko.pdf_utils.incremental_writer import IncrementalPdfFileWriter
    from pyhanko.sign import fields, signers

    signer = _signer_windows(thumbprint) if thumbprint else _carregar(pfx, senha)
    info = info_certificado(pfx, senha, thumbprint)
    if info["vencido"]:
        raise ErroAssinatura(f"O certificado venceu em {info['valido_ate']}.")
    with pymupdf.open(entrada) as d:
        if d.needs_pass or d.is_encrypted:
            raise ErroAssinatura("O PDF está protegido por senha. Desbloqueie antes de assinar.")
        n = d.page_count
        pg = pagina if pagina >= 0 else n + pagina
        pg = min(max(pg, 0), n - 1)
        r = d[pg].rect
        rot = d[pg].rotation
    campo = _nome_campo(entrada)
    w_box, h_box, m = 230, 62, 28
    x = {"esquerda": m, "centro": (r.width - w_box) / 2}.get(posicao.split()[-1], r.width - w_box - m)
    y_topo = posicao.startswith("superior")
    # coordenadas PDF (origem embaixo)
    y0 = r.height - m - h_box if y_topo else m
    caixa = (int(x), int(y0), int(x + w_box), int(y0 + h_box))
    meta = signers.PdfSignatureMetadata(field_name=campo, reason=motivo or None, location=local or None,
                                        subfilter=fields.SigSeedSubFilter.PADES, md_algorithm="sha256")
    estilo = stamp.TextStampStyle(
        stamp_text="Assinado digitalmente por:\n%(signer)s\nData: %(ts)s", border_width=1,
        timestamp_format="%d/%m/%Y %H:%M:%S %z")

    def _assinar(origem: str) -> None:
        with open(origem, "rb") as f_in:
            w = IncrementalPdfFileWriter(f_in, strict=False)
            if visivel and not rot:
                fields.append_signature_field(w, fields.SigFieldSpec(campo, on_page=pg, box=caixa))
            ps = signers.PdfSigner(meta, signer=signer, stamp_style=estilo if visivel and not rot else None)
            with open(saida, "wb") as f_out:
                ps.sign_pdf(w, output=f_out)

    try:
        _assinar(entrada)
    except Exception:  # noqa: BLE001  — PDF com estrutura problemática: regrava e tenta de novo
        tmp = os.path.join(tempfile.mkdtemp(prefix="cpdf_ass_"), "base.pdf")
        with pymupdf.open(entrada) as d:
            d.save(tmp, garbage=3, deflate=True)
        try:
            _assinar(tmp)
        except Exception as e:  # noqa: BLE001
            raise ErroAssinatura(f"Não foi possível assinar este PDF: {e}") from None
    msg = f"Assinado por {info['titular']}" + (f" ({info['documento']})" if info["documento"] else "")
    msg += f"\nCertificado emitido por {info['emissor']}, válido até {info['valido_ate']}."
    if visivel and rot:
        msg += "\nA página está girada: a assinatura foi aplicada sem o carimbo visível."
    return msg + ("\nNão altere o PDF depois de assinado: qualquer mudança invalida a assinatura.")


@dataclass
class Situacao:
    campo: str
    assinante: str
    data: str
    integra: bool
    cobre_tudo: bool
    detalhe: str


def verificar(caminho: str) -> list[Situacao]:
    from pyhanko.pdf_utils.reader import PdfFileReader
    from pyhanko.sign.validation import validate_pdf_signature
    from pyhanko_certvalidator import ValidationContext

    out = []
    with open(caminho, "rb") as f:
        r = PdfFileReader(f, strict=False)
        for sig in r.embedded_signatures:
            nome = sig.signer_cert.subject.native.get("common_name", "?") if sig.signer_cert else "?"
            nome = nome.replace(":", " — CPF/CNPJ ", 1) if ":" in nome else nome
            ts = sig.self_reported_timestamp
            try:
                st = validate_pdf_signature(sig, ValidationContext(allow_fetching=False))
                integra = bool(st.intact and st.valid)
                cobre = st.coverage.name == "ENTIRE_FILE"
                modif = getattr(st, "modification_level", None)
                det = "Documento íntegro desde a assinatura." if integra else "ASSINATURA INVÁLIDA: o conteúdo foi alterado."
                if integra and not cobre:
                    nivel = modif.name if modif else ""
                    det = ("Íntegra. Depois dela o PDF recebeu outra assinatura ou preenchimento (permitido)."
                           if nivel in ("LTA_UPDATES", "FORM_FILLING", "NONE") else
                           "Íntegra, mas o PDF recebeu alterações de conteúdo depois desta assinatura.")
                if not st.trusted:
                    det += " Cadeia de confiança não verificada aqui (confira em validar.iti.gov.br)."
            except Exception as e:  # noqa: BLE001
                integra, cobre, det = False, False, f"Não foi possível validar: {e}"
            out.append(Situacao(sig.field_name, nome, ts.strftime("%d/%m/%Y %H:%M") if ts else "", integra, cobre,
                                det))
    return out
