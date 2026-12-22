"""Recuperação de trabalho: o documento, a planilha e a apresentação são guardados sozinhos a cada minuto enquanto têm
alterações não salvas. Se o app fechar sem salvar (queda de energia, travamento), ao abrir de novo ele oferece recuperar."""
from __future__ import annotations

import datetime as dt
import json
import os

import config

INTERVALO_MS = 60_000


def pasta() -> str:
    p = os.path.join(config.pasta_config(), "recuperacao")
    os.makedirs(p, exist_ok=True)
    return p


def _arqs(chave: str, ext: str) -> tuple[str, str]:
    return os.path.join(pasta(), chave + ext), os.path.join(pasta(), chave + ".json")


def pendentes() -> list[dict]:
    out = []
    for n in os.listdir(pasta()):
        if n.endswith(".json"):
            try:
                with open(os.path.join(pasta(), n), encoding="utf-8") as f:
                    m = json.load(f)
                if os.path.isfile(m.get("copia", "")):
                    out.append(m)
            except (OSError, ValueError):
                pass
    return out


def guardar(chave: str, ext: str, gravar, titulo: str, original: str | None) -> str:
    copia, meta = _arqs(chave, ext)
    tmp = copia + ".tmp" + ext
    gravar(tmp)
    os.replace(tmp, copia)
    with open(meta, "w", encoding="utf-8") as f:
        json.dump({"chave": chave, "copia": copia, "original": original or "", "titulo": titulo,
                   "quando": dt.datetime.now().isoformat(timespec="seconds")}, f, ensure_ascii=False)
    return copia


def limpar(chave: str) -> None:
    for n in os.listdir(pasta()):
        if n.startswith(chave + ".") or n == chave + ".json":
            try:
                os.remove(os.path.join(pasta(), n))
            except OSError:
                pass


class Vigia:
    """Liga a recuperação numa tela de edição (precisa de .modificado, .caminho e .pode_fechar)."""

    def __init__(self, pagina, chave: str, ext: str, gravar, carregar):
        self.p, self.chave, self.ext, self.gravar, self.carregar = pagina, chave, ext, gravar, carregar
        orig = pagina.pode_fechar

        def pode_fechar():
            ok = orig()
            if ok:
                limpar(chave)
            return ok
        pagina.pode_fechar = pode_fechar
        pagina.vigia = self
        pagina.after(800, self.oferecer)
        pagina.after(INTERVALO_MS, self._ciclo)

    def tick(self) -> None:
        p = self.p
        if getattr(p, "modificado", False):
            try:
                titulo = os.path.basename(p.caminho) if getattr(p, "caminho", None) else "sem nome"
                guardar(self.chave, self.ext, lambda d: self.gravar(p, d), titulo, getattr(p, "caminho", None))
            except Exception:  # noqa: BLE001 — a recuperação nunca atrapalha o trabalho
                pass
        else:
            limpar(self.chave)

    def _ciclo(self):
        try:
            if not self.p.winfo_exists():
                return
        except Exception:  # noqa: BLE001
            return
        self.tick()
        self.p.after(INTERVALO_MS, self._ciclo)

    def oferecer(self) -> bool:
        from tkinter import messagebox
        m = next((x for x in pendentes() if x["chave"] == self.chave), None)
        if not m or getattr(self.p, "modificado", False):
            return False
        quando = dt.datetime.fromisoformat(m["quando"]).strftime("%d/%m às %H:%M")
        if messagebox.askyesno("GoDocs", f"O app fechou sem salvar «{m['titulo']}» ({quando}).\n\nRecuperar o trabalho?\n"
                               "(«Não» descarta a cópia de recuperação.)", parent=self.p):
            try:
                self.carregar(self.p, m["copia"], m["original"] or None)
                self.p.modificado = True
                if hasattr(self.p, "_titulo"):
                    self.p._titulo()
                self.p.status.set("Trabalho recuperado. Salve para não perder de novo.")
                return True
            except Exception as e:  # noqa: BLE001
                messagebox.showwarning("GoDocs", f"Não consegui recuperar: {e}", parent=self.p)
        limpar(self.chave)
        return False


# ------------------------------------------------------------------ as três telas de edição
def _texto_gravar(p, d):
    import documento_texto as D
    D.salvar_docx(p.para_doc(), d)


def _texto_carregar(p, c, original):
    import documento_texto as D
    p.carregar(D.abrir(c))
    p.caminho = original


def _planilha_gravar(p, d):
    import planilha_modelo as M
    M.salvar_xlsx(p.pasta, d)


def _planilha_carregar(p, c, original):
    import planilha_modelo as M
    p._carregar(M.abrir(c), original)


def _apres_gravar(p, d):
    import apresentacao_modelo as A
    A.salvar_pptx(p.deck, d)


def _apres_carregar(p, c, original):
    import apresentacao_modelo as A
    p.carregar(A.abrir_pptx(c), original)


EDITORES = {"editor_texto": (".docx", _texto_gravar, _texto_carregar), "planilha": (".xlsx", _planilha_gravar, _planilha_carregar),
            "apresentacao": (".pptx", _apres_gravar, _apres_carregar)}


def ligar(chave: str, pagina) -> Vigia | None:
    if chave not in EDITORES or getattr(pagina, "vigia", None):
        return None
    ext, g, c = EDITORES[chave]
    return Vigia(pagina, chave, ext, g, c)


def _verificar() -> list[dict]:
    from ui_inicio import TITULOS
    return [{"id_unico": f"recuperar-{m['chave']}-{m['quando']}", "tipo": "sistema", "titulo": "Trabalho não salvo para recuperar",
             "texto": f"«{m['titulo']}» ficou sem salvar. Abra «{TITULOS.get(m['chave'], m['chave'])}» para recuperar.",
             "chave": m["chave"], "urgente": True} for m in pendentes()]


import notificacoes  # noqa: E402

notificacoes.registrar_verificador("recuperacao", _verificar)
