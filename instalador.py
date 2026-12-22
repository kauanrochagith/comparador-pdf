"""Instalação por usuário (sem administrador): copia o programa para %LOCALAPPDATA%\\Programs\\GoDocs,
cria atalhos no Menu Iniciar e na Área de Trabalho e registra em "Aplicativos instalados" do Windows
(com desinstalador). Funciona a partir do .exe (arquivo único ou versão rápida em pasta)."""
from __future__ import annotations

import os
import shutil
import subprocess
import sys
import winreg

NOME = "GoDocs"
VERSAO = "1.2"
CHAVE_UNINSTALL = r"Software\Microsoft\Windows\CurrentVersion\Uninstall\GoDocs"


class ErroInstalacao(RuntimeError):
    pass


def pasta_padrao() -> str:
    return os.path.join(os.environ.get("LOCALAPPDATA", os.path.expanduser("~")), "Programs", "GoDocs")


def _menu_iniciar() -> str:
    return os.path.join(os.environ["APPDATA"], "Microsoft", "Windows", "Start Menu", "Programs")


def _area_trabalho() -> str:
    try:
        import win32com.client
        return win32com.client.Dispatch("WScript.Shell").SpecialFolders("Desktop")
    except Exception:  # noqa: BLE001
        return os.path.join(os.path.expanduser("~"), "Desktop")


def instalado_em() -> str | None:
    try:
        with winreg.OpenKey(winreg.HKEY_CURRENT_USER, CHAVE_UNINSTALL) as k:
            return winreg.QueryValueEx(k, "InstallLocation")[0]
    except OSError:
        return None


def _atalho(lnk: str, alvo: str, descricao: str = NOME) -> None:
    import win32com.client
    sh = win32com.client.Dispatch("WScript.Shell")
    a = sh.CreateShortcut(lnk)
    a.TargetPath = alvo
    a.WorkingDirectory = os.path.dirname(alvo)
    a.IconLocation = alvo
    a.Description = descricao
    a.Save()


def origem_atual() -> tuple[str, bool]:
    """(caminho do exe em uso, é versão em pasta?)"""
    if not getattr(sys, "frozen", False):
        raise ErroInstalacao("A instalação é feita a partir do GoDocs.exe (não do código-fonte).")
    exe = sys.executable
    return exe, os.path.isdir(os.path.join(os.path.dirname(exe), "_internal"))


def instalar(exe: str | None = None, em_pasta: bool | None = None, destino: str | None = None,
             menu: str | None = None, area: str | None = None, atalho_area: bool = True,
             registrar: bool = True) -> str:
    if exe is None:
        exe, em_pasta = origem_atual()
    destino = destino or pasta_padrao()
    if os.path.abspath(os.path.dirname(exe)) == os.path.abspath(destino):
        raise ErroInstalacao("O programa já está instalado e rodando desta pasta.")
    os.makedirs(destino, exist_ok=True)
    if em_pasta:
        origem = os.path.dirname(exe)
        for nome in os.listdir(origem):
            s, d = os.path.join(origem, nome), os.path.join(destino, nome)
            if os.path.isdir(s):
                shutil.copytree(s, d, dirs_exist_ok=True)
            else:
                shutil.copy2(s, d)
    else:
        shutil.copy2(exe, os.path.join(destino, "GoDocs.exe"))
    alvo = os.path.join(destino, "GoDocs.exe")
    menu = menu or _menu_iniciar()
    os.makedirs(menu, exist_ok=True)
    _atalho(os.path.join(menu, f"{NOME}.lnk"), alvo)
    if atalho_area:
        _atalho(os.path.join(area or _area_trabalho(), f"{NOME}.lnk"), alvo)
    if registrar:
        tam = sum(os.path.getsize(os.path.join(r, f)) for r, _, fs in os.walk(destino) for f in fs) // 1024
        with winreg.CreateKey(winreg.HKEY_CURRENT_USER, CHAVE_UNINSTALL) as k:
            for nome, val in (("DisplayName", NOME), ("DisplayVersion", VERSAO), ("Publisher", "GoDocs"),
                              ("InstallLocation", destino), ("DisplayIcon", alvo),
                              ("UninstallString", f'"{alvo}" --desinstalar'),
                              ("URLInfoAbout", "https://github.com/kauanrochagith/comparador-pdf")):
                winreg.SetValueEx(k, nome, 0, winreg.REG_SZ, val)
            for nome, val in (("NoModify", 1), ("NoRepair", 1), ("EstimatedSize", tam)):
                winreg.SetValueEx(k, nome, 0, winreg.REG_DWORD, val)
    return alvo


def desinstalar(destino: str | None = None, menu: str | None = None, area: str | None = None,
                apagar_pasta: bool = True) -> None:
    destino = destino or instalado_em() or pasta_padrao()
    for pasta in (menu or _menu_iniciar(), area or _area_trabalho()):
        try:
            os.remove(os.path.join(pasta, f"{NOME}.lnk"))
        except OSError:
            pass
    try:
        import menu_contexto
        menu_contexto.remover()
    except Exception:  # noqa: BLE001
        pass
    try:
        winreg.DeleteKey(winreg.HKEY_CURRENT_USER, CHAVE_UNINSTALL)
    except OSError:
        pass
    if apagar_pasta and os.path.isdir(destino) and os.path.basename(destino.rstrip("\\/")) == "GoDocs":
        # o .exe em uso não pode se apagar: um cmd separado apaga a pasta depois que o programa fechar
        subprocess.Popen(f'cmd /c timeout /t 3 /nobreak >nul & rmdir /s /q "{destino}"', shell=True,
                         creationflags=getattr(subprocess, "CREATE_NO_WINDOW", 0) | 0x00000008)
