"""Menu do botão direito do Windows ("GoDocs ▸ Aplicar OCR", etc.) para arquivos PDF.

Grava só no registro do usuário atual (HKCU), sem precisar de administrador. No Windows 11 o menu
aparece em "Mostrar mais opções" (ou Shift + botão direito)."""
from __future__ import annotations

import os
import sys
import winreg

RAIZ = r"Software\Classes\SystemFileAssociations\{ext}\shell\ComparadorPDF"
TITULO = "GoDocs"

# chave da ferramenta -> (rótulo no menu, extensões)
ITENS = {
    "pedidos": ("Conferir pedido / nota…", (".pdf", ".xlsx", ".xml")),
    "ocr": ("Aplicar OCR", (".pdf",)),
    "comprimir": ("Comprimir", (".pdf",)),
    "pdf_word": ("Converter em Word", (".pdf",)),
    "pdf_excel": ("Converter em Excel", (".pdf",)),
    "cpf": ("Conferir CPF/CNPJ", (".pdf",)),
    "somas": ("Conferir contas", (".pdf",)),
    "assinar_digital": ("Assinar com certificado digital", (".pdf",)),
    "verificar_assinaturas": ("Verificar assinaturas", (".pdf",)),
    "organizar": ("Organizar páginas", (".pdf",)),
    "proteger": ("Proteger com senha", (".pdf",)),
    "nfe": ("NF-e em Excel", (".xml",)),
    "impostos": ("Conferir impostos da NF-e", (".xml",)),
    "boletos": ("Conferir boleto", (".pdf",)),
    "contratos": ("Comparar contrato…", (".pdf", ".docx")),
    "receita": ("Consultar CNPJs na Receita", (".pdf", ".xml")),
    "conciliacao": ("Conciliar extrato…", (".ofx",)),
}


def comando_base() -> str:
    """Como chamar o app: o .exe (quando empacotado) ou pythonw + app.py."""
    if getattr(sys, "frozen", False):
        return f'"{sys.executable}"'
    py = sys.executable
    pyw = os.path.join(os.path.dirname(py), "pythonw.exe")
    app = os.path.join(os.path.dirname(os.path.abspath(__file__)), "app.py")
    return f'"{pyw if os.path.exists(pyw) else py}" "{app}"'


def _icone() -> str:
    return sys.executable if getattr(sys, "frozen", False) else ""


def _apagar_arvore(raiz, caminho: str) -> None:
    try:
        with winreg.OpenKey(raiz, caminho, 0, winreg.KEY_ALL_ACCESS) as k:
            while True:
                try:
                    sub = winreg.EnumKey(k, 0)
                except OSError:
                    break
                _apagar_arvore(raiz, caminho + "\\" + sub)
        winreg.DeleteKey(raiz, caminho)
    except FileNotFoundError:
        pass


def extensoes(chaves) -> list[str]:
    return sorted({e for c in chaves for e in ITENS[c][1]})


def instalar(chaves: list[str]) -> list[str]:
    """Cria o submenu para as ferramentas escolhidas. Devolve as extensões configuradas."""
    remover()
    cmd = comando_base()
    exts = extensoes(chaves)
    for ext in exts:
        raiz = RAIZ.format(ext=ext)
        with winreg.CreateKey(winreg.HKEY_CURRENT_USER, raiz) as k:
            winreg.SetValueEx(k, "MUIVerb", 0, winreg.REG_SZ, TITULO)
            winreg.SetValueEx(k, "SubCommands", 0, winreg.REG_SZ, "")
            if _icone():
                winreg.SetValueEx(k, "Icon", 0, winreg.REG_SZ, _icone())
        for i, chave in enumerate(c for c in chaves if ext in ITENS[c][1]):
            sub = f"{raiz}\\shell\\{i:02d}{chave}"
            with winreg.CreateKey(winreg.HKEY_CURRENT_USER, sub) as k:
                winreg.SetValueEx(k, "MUIVerb", 0, winreg.REG_SZ, ITENS[chave][0])
            with winreg.CreateKey(winreg.HKEY_CURRENT_USER, sub + "\\command") as k:
                winreg.SetValueEx(k, "", 0, winreg.REG_SZ, f'{cmd} --abrir {chave} "%1"')
    return exts


def remover() -> None:
    for ext in {e for _, (_, es) in ITENS.items() for e in es}:
        _apagar_arvore(winreg.HKEY_CURRENT_USER, RAIZ.format(ext=ext))


def instalados() -> list[str]:
    """Ferramentas atualmente no menu (lidas do registro)."""
    achadas = []
    for ext in {e for _, (_, es) in ITENS.items() for e in es}:
        try:
            with winreg.OpenKey(winreg.HKEY_CURRENT_USER, RAIZ.format(ext=ext) + r"\shell") as k:
                i = 0
                while True:
                    try:
                        nome = winreg.EnumKey(k, i)
                    except OSError:
                        break
                    if nome[2:] in ITENS and nome[2:] not in achadas:
                        achadas.append(nome[2:])
                    i += 1
        except FileNotFoundError:
            continue
    return [c for c in ITENS if c in achadas]


def comando_de(chave: str, ext: str = ".pdf") -> str | None:
    for i in range(len(ITENS)):
        try:
            with winreg.OpenKey(winreg.HKEY_CURRENT_USER,
                                RAIZ.format(ext=ext) + f"\\shell\\{i:02d}{chave}\\command") as k:
                return winreg.QueryValueEx(k, "")[0]
        except FileNotFoundError:
            continue
    return None
