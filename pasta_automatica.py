"""Pasta automática: vigia uma pasta de Entrada e processa sozinho cada arquivo novo que chegar
(OCR, comprimir, PDF/A, conferir CPF/CNPJ, conferir contas, converter para Word/Excel, NF-e em Excel).
Funciona enquanto o app estiver aberto."""
from __future__ import annotations

import os
import shutil
import threading
import time
from dataclasses import dataclass


def _ocr(e, s):
    import ferramentas_pdf as fp
    return fp.ocr_pdf(e, s)


def _comprimir(e, s):
    import ferramentas_pdf as fp
    return fp.comprimir(e, s, "recomendada")


def _pdfa(e, s):
    import ferramentas_pdf as fp
    return fp.pdf_para_pdfa(e, s)


def _word(e, s):
    import ferramentas_pdf as fp
    return fp.pdf_para_word(e, s)


def _excel(e, s):
    import ferramentas_pdf as fp
    return fp.pdf_para_excel(e, s)


def _cpf(e, s):
    import dados
    return dados.validar_documentos(e, s, relatorio_xlsx=False)


def _somas(e, s):
    import dados
    return dados.conferir_somas(e, s)


def _nfe(e, s):
    import nfe
    nfe.para_xlsx(nfe.ler(e), s)
    return "NF-e convertida em Excel."


def _impostos(e, s):
    import fiscal
    return fiscal.conferir_impostos([e], s)


def _boletos(e, s):
    import fiscal
    return fiscal.conferir_boletos([e], s)


def _lgpd(e, s):
    import dados
    return dados.mapa_lgpd([e], s)


@dataclass
class Acao:
    rotulo: str
    exts: tuple
    sufixo: str
    ext_saida: str
    funcao: object


ACOES = {
    "ocr": Acao("Aplicar OCR (tornar pesquisável)", (".pdf",), "_ocr", ".pdf", _ocr),
    "comprimir": Acao("Comprimir PDF", (".pdf",), "_comprimido", ".pdf", _comprimir),
    "pdfa": Acao("Converter para PDF/A (arquivamento)", (".pdf",), "_pdfa", ".pdf", _pdfa),
    "pdf_word": Acao("Converter PDF em Word", (".pdf",), "", ".docx", _word),
    "pdf_excel": Acao("Converter PDF em Excel", (".pdf",), "", ".xlsx", _excel),
    "cpf": Acao("Conferir CPF/CNPJ (marca os inválidos)", (".pdf", ".docx", ".xlsx"), "_cpf_cnpj", ".pdf", _cpf),
    "somas": Acao("Conferir contas e somas", (".pdf", ".docx"), "_contas", ".pdf", _somas),
    "nfe": Acao("NF-e (XML) para Excel", (".xml",), "", ".xlsx", _nfe),
    "impostos": Acao("Conferir impostos da NF-e (XML)", (".xml",), "_impostos", ".xlsx", _impostos),
    "boletos": Acao("Conferir boletos", (".pdf",), "_boleto", ".xlsx", _boletos),
    "lgpd": Acao("Mapear dados pessoais (LGPD)", (".pdf", ".docx", ".xlsx"), "_lgpd", ".xlsx", _lgpd),
}


class Vigia:
    """Thread que verifica a pasta a cada `intervalo` s. Um arquivo só é processado quando o tamanho
    para de mudar (cópia terminada). Processados vão para Entrada\\Processados (se mover=True)."""

    def __init__(self, entrada: str, saida: str, acao: str, mover: bool = True, intervalo: float = 3.0,
                 aviso=None, outlook: dict | None = None):
        if acao not in ACOES:
            raise ValueError(f"Ação desconhecida: {acao}")
        if not os.path.isdir(entrada):
            raise ValueError("A pasta de entrada não existe.")
        if os.path.abspath(entrada) == os.path.abspath(saida) and not mover:
            raise ValueError("Use uma pasta de saída diferente da entrada (ou marque 'mover os originais').")
        os.makedirs(saida, exist_ok=True)
        self.entrada, self.saida, self.acao, self.mover = entrada, saida, ACOES[acao], mover
        self.chave_acao = acao
        self.intervalo = intervalo
        self.aviso = aviso or (lambda txt: None)
        self._parar = threading.Event()
        self._tamanhos: dict[str, int] = {}
        self.feitos: set[str] = set()
        self.processados = 0
        self.erros = 0
        self.thread: threading.Thread | None = None
        self.outlook = outlook          # {"remetente", "assunto", "minutos"}: busca anexos para a Entrada
        self._ultimo_outlook = 0.0

    @property
    def ativo(self) -> bool:
        return bool(self.thread and self.thread.is_alive())

    def iniciar(self) -> None:
        self._parar.clear()
        self.thread = threading.Thread(target=self._laco, daemon=True)
        self.thread.start()
        self.aviso(f"Vigiando {self.entrada} → {self.acao.rotulo}")

    def parar(self) -> None:
        self._parar.set()
        if self.thread:
            self.thread.join(timeout=10)
        self.aviso("Pasta automática parada.")

    def _buscar_outlook(self) -> None:
        if not self.outlook or time.time() - self._ultimo_outlook < 60 * float(self.outlook.get("minutos", 5)):
            return
        self._ultimo_outlook = time.time()
        import outlook_anexos as oa
        try:
            novos = oa.baixar_anexos(self.entrada, int(self.outlook.get("dias", 3)), self.outlook.get("remetente", ""),
                                     self.outlook.get("assunto", ""), self.acao.exts)
            if novos:
                self.aviso(f"Outlook: {len(novos)} anexo(s) novo(s) baixado(s).")
        except Exception as e:  # noqa: BLE001
            self.aviso(f"Outlook: {e}")

    def _laco(self) -> None:
        while not self._parar.is_set():
            self._buscar_outlook()
            try:
                self.verificar_uma_vez()
            except Exception as e:  # noqa: BLE001
                self.aviso(f"Erro ao ler a pasta: {e}")
            self._parar.wait(self.intervalo)

    def _candidatos(self) -> list[str]:
        out = []
        for n in sorted(os.listdir(self.entrada)):
            c = os.path.join(self.entrada, n)
            if os.path.isfile(c) and n.lower().endswith(self.acao.exts) and not n.startswith(("~$", ".")):
                out.append(c)
        return out

    def verificar_uma_vez(self, esperar_estavel: bool = True) -> int:
        n = 0
        for c in self._candidatos():
            if c in self.feitos or self._parar.is_set():
                continue
            try:
                tam = os.path.getsize(c)
            except OSError:
                continue
            if esperar_estavel and self._tamanhos.get(c) != tam:
                self._tamanhos[c] = tam      # ainda copiando? processa na próxima volta
                continue
            self._processar(c)
            n += 1
        return n

    def _destino(self, c: str) -> str:
        base = os.path.splitext(os.path.basename(c))[0]
        d = os.path.join(self.saida, f"{base}{self.acao.sufixo}{self.acao.ext_saida}")
        k = 2
        while os.path.exists(d):
            d = os.path.join(self.saida, f"{base}{self.acao.sufixo} ({k}){self.acao.ext_saida}")
            k += 1
        return d

    def _processar(self, c: str) -> None:
        import historico
        nome = os.path.basename(c)
        destino = self._destino(c)
        self.aviso(f"Processando {nome}…")
        try:
            msg = self.acao.funcao(c, destino) or "Pronto."
            self.processados += 1
            primeira = str(msg).splitlines()[0]
            self.aviso(f"✔ {nome} → {os.path.basename(destino)}  ({primeira})")
            historico.registrar(f"Pasta automática: {self.acao.rotulo}", [c], primeira, [destino])
            ok = True
        except Exception as e:  # noqa: BLE001
            self.erros += 1
            self.aviso(f"✖ {nome}: {e}")
            ok = False
        self.feitos.add(c)
        if self.mover:
            sub = os.path.join(self.entrada, "Processados" if ok else "Com erro")
            os.makedirs(sub, exist_ok=True)
            alvo = os.path.join(sub, nome)
            if os.path.exists(alvo):
                b, e = os.path.splitext(nome)
                alvo = os.path.join(sub, f"{b} ({time.strftime('%Y%m%d-%H%M%S')}){e}")
            try:
                shutil.move(c, alvo)
            except OSError:
                pass
