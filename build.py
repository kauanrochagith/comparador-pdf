"""Gera as duas versões para distribuição:

  GoDocs.exe                 arquivo único (mais simples de enviar; abre em ~10 s porque se
                                    descompacta a cada uso)
  dist/GoDocs-rapido.zip     versão em pasta (abre em ~2 s): descompactar e abrir GoDocs.exe

Assinatura de código (opcional): defina CPDF_CODESIGN_PFX e CPDF_CODESIGN_SENHA (ver assinar_codigo).

Uso:  python build.py            (as duas)
      python build.py unico      (só o .exe único)
      python build.py rapido     (só a versão em pasta)
"""
from __future__ import annotations

import os
import shutil
import subprocess
import sys

AQUI = os.path.dirname(os.path.abspath(__file__))
COMUNS = ["--noconfirm", "--windowed", "--name", "GoDocs", "--workpath", "build", "--specpath", "build",
          "--collect-all", "winrt", "--collect-data", "pptx", "--collect-data", "docx",
          "--collect-all", "pyhanko", "--collect-all", "pyhanko_certvalidator",
          "--hidden-import", "win32com.client", "--hidden-import", "pythoncom",
          "--exclude-module", "matplotlib", "--exclude-module", "IPython",
          "--add-data", os.path.join(AQUI, "assets") + os.pathsep + "assets",
          "--icon", os.path.join(AQUI, "assets", "icone.ico")]
_FORA = {"app.py", "build.py"}


def _modulos() -> list[str]:
    """Todos os módulos do app: muitas telas são carregadas só quando abertas, e o PyInstaller não as enxerga."""
    out = []
    for n in sorted(os.listdir(AQUI)):
        if n.endswith(".py") and n not in _FORA:
            out += ["--hidden-import", n[:-3]]
    return out


def assinar_codigo(arquivo: str) -> bool:
    """Assina o .exe (Authenticode) se houver certificado de assinatura de código:
       CPDF_CODESIGN_PFX=caminho.pfx  CPDF_CODESIGN_SENHA=senha  [CPDF_TIMESTAMP=url | "nenhum"]
    Usa o Set-AuthenticodeSignature do Windows PowerShell (não precisa do Windows SDK)."""
    pfx = os.environ.get("CPDF_CODESIGN_PFX")
    if not pfx:
        print("(sem CPDF_CODESIGN_PFX: executável NÃO assinado)")
        return False
    ts = os.environ.get("CPDF_TIMESTAMP", "http://timestamp.digicert.com")
    arg_ts = "" if ts.lower() == "nenhum" else f"-TimestampServer '{ts}'"
    script = ("$ErrorActionPreference='Stop'; "
              "$c = New-Object System.Security.Cryptography.X509Certificates.X509Certificate2("
              "$env:CPDF_CODESIGN_PFX, $env:CPDF_CODESIGN_SENHA); "
              f"$r = Set-AuthenticodeSignature -FilePath $env:CPDF_ALVO -Certificate $c -HashAlgorithm SHA256 {arg_ts}; "
              "if (-not $r.SignerCertificate) { throw $r.StatusMessage }; $r.Status")
    env = dict(os.environ, CPDF_ALVO=arquivo)
    r = subprocess.run(["powershell", "-NoProfile", "-Command", script], env=env, capture_output=True, text=True)
    print("assinatura de código:", (r.stdout or r.stderr).strip()[-200:])
    return r.returncode == 0


def _pyinstaller(*extra: str) -> None:
    cmd = [sys.executable, "-m", "PyInstaller", *COMUNS, *_modulos(), *extra, "app.py"]
    print(">", " ".join(cmd))
    subprocess.run(cmd, cwd=AQUI, check=True)


def unico() -> str:
    _pyinstaller("--onefile", "--distpath", ".", "--splash", os.path.join(AQUI, "assets", "splash.png"))
    exe = os.path.join(AQUI, "GoDocs.exe")
    assinar_codigo(exe)
    return exe


def rapido() -> str:
    _pyinstaller("--onedir", "--distpath", "dist")
    pasta = os.path.join(AQUI, "dist", "GoDocs")
    assinar_codigo(os.path.join(pasta, "GoDocs.exe"))
    with open(os.path.join(pasta, "LEIA-ME.txt"), "w", encoding="utf-8") as f:
        f.write("GoDocs - versão rápida\n\n"
                "Abra o arquivo GoDocs.exe desta pasta.\n"
                "Não separe o .exe da pasta _internal: ele precisa dela para funcionar.\n"
                "Dica: clique com o botão direito no GoDocs.exe > Enviar para > Área de trabalho "
                "(criar atalho).\n")
    zipbase = os.path.join(AQUI, "dist", "GoDocs-rapido")
    if os.path.exists(zipbase + ".zip"):
        os.remove(zipbase + ".zip")
    shutil.make_archive(zipbase, "zip", os.path.join(AQUI, "dist"), "GoDocs")
    return zipbase + ".zip"


if __name__ == "__main__":
    alvo = sys.argv[1] if len(sys.argv) > 1 else "ambos"
    feitos = []
    if alvo in ("ambos", "unico"):
        feitos.append(unico())
    if alvo in ("ambos", "rapido"):
        feitos.append(rapido())
    for f in feitos:
        print(f"{f}  ({os.path.getsize(f) / 1e6:.0f} MB)")
