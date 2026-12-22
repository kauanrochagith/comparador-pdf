"""Certificado A1 de TESTE (autoassinado, sem valor legal) em teste/assinatura/teste.pfx, senha 1234."""
import datetime as dt
from cryptography import x509
from cryptography.hazmat.primitives import hashes, serialization
from cryptography.hazmat.primitives.asymmetric import rsa
from cryptography.hazmat.primitives.serialization import pkcs12
from cryptography.x509.oid import NameOID
k = rsa.generate_private_key(public_exponent=65537, key_size=2048)
nome = x509.Name([x509.NameAttribute(NameOID.COUNTRY_NAME, "BR"), x509.NameAttribute(NameOID.ORGANIZATION_NAME, "ICP-Brasil (TESTE)"),
                  x509.NameAttribute(NameOID.COMMON_NAME, "FULANO DE TESTE:52998224725")])
emissor = x509.Name([x509.NameAttribute(NameOID.COMMON_NAME, "AC TESTE (sem valor legal)")])
agora = dt.datetime.now(dt.timezone.utc)
cert = (x509.CertificateBuilder().subject_name(nome).issuer_name(emissor).public_key(k.public_key())
        .serial_number(x509.random_serial_number()).not_valid_before(agora - dt.timedelta(days=1))
        .not_valid_after(agora + dt.timedelta(days=365))
        .add_extension(x509.KeyUsage(True, True, False, False, False, False, False, False, False), critical=True)
        .sign(k, hashes.SHA256()))
open("teste/assinatura/teste.pfx", "wb").write(pkcs12.serialize_key_and_certificates(
    b"teste", k, cert, None, serialization.BestAvailableEncryption(b"1234")))
print("ok")
