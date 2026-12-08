"""Guardiao dos avisos de seguranca do SAP GUI: aceita sozinho, durante TODA a execucao.

Por que existe: o SAP GUI mostra janelas de seguranca que ninguem pode clicar a mao num robo:
  * no inicio, "um script esta tentando acessar o SAP GUI" (ate 3 avisos rapidos);
  * a cada anexo, "Seguranca SAPGUI" (Permitir / Rejeitar / Memorizar minha decisao).
Enquanto uma delas estiver aberta, a chamada de scripting que a provocou fica BLOQUEADA, entao o
clique precisa vir de uma thread propria, que ja esteja rodando antes da conexao com o SAP.

O guardiao so clica em janelas cujo TITULO e de seguranca do SAP GUI. Uma janela de outro programa
com botao "Permitir" nunca e clicada (so aparece um aviso no log).
"""
from __future__ import annotations

import re
import threading
import time
from typing import Any

from src.sap.dialogo_arquivo import (
    BOTAO_PERMITIR_RE,
    CAIXA_MEMORIZAR_RE,
    TITULO_SEGURANCA_RE,
    AdaptadorPywinauto,
    tratar_aviso_seguranca,
)


class GuardiaoSeguranca:
    def __init__(
        self,
        adaptador: Any | None = None,
        titulo_re: str = TITULO_SEGURANCA_RE,
        botao_permitir_re: str = BOTAO_PERMITIR_RE,
        memorizar_re: str = CAIXA_MEMORIZAR_RE,
        memorizar: bool = True,
        intervalo: float = 0.4,
        log: Any | None = None,
    ) -> None:
        self._adaptador = adaptador
        self.titulo_re = titulo_re
        self.botao_permitir_re = botao_permitir_re
        self.memorizar_re = memorizar_re
        self.memorizar = memorizar
        self.intervalo = intervalo
        self.log = log
        self.aceitos = 0                      # quantos avisos foram aceitos
        self.ativo = False                    # False se o pywinauto nao existir
        self._parar = threading.Event()
        self._thread: threading.Thread | None = None

    # ------------------------------------------------------------------ ciclo de vida
    def iniciar(self) -> "GuardiaoSeguranca":
        if self._thread is not None and self._thread.is_alive():
            return self
        self._parar.clear()
        self._thread = threading.Thread(
            target=self._rodar, name="guardiao-seguranca-sap", daemon=True
        )
        self._thread.start()
        return self

    def parar(self, timeout: float = 3.0) -> None:
        self._parar.set()
        if self._thread is not None:
            self._thread.join(timeout)
        if self.log is not None and self.aceitos:
            self.log.info("Guardiao de seguranca: %d aviso(s) do SAP GUI aceito(s) automaticamente",
                          self.aceitos)

    def __enter__(self) -> "GuardiaoSeguranca":
        return self.iniciar()

    def __exit__(self, *exc) -> None:
        self.parar()

    # ------------------------------------------------------------------ varredura
    def _rodar(self) -> None:
        pythoncom = None
        com_inicializado = False

        try:
            try:
                import pythoncom
                pythoncom.CoInitializeEx(pythoncom.COINIT_APARTMENTTHREADED)
                com_inicializado = True
            except Exception:
                pass  # so o backend UIA precisa de COM

            try:
                adaptador = self._adaptador or AdaptadorPywinauto()
            except Exception as exc:
                if self.log is not None:
                    self.log.warning(
                        "Guardiao de seguranca desativado (pywinauto indisponivel: %s). Os avisos "
                        "do SAP GUI precisarao ser aceitos a mao.", exc)
                return

            self.ativo = True
            re_titulo = re.compile(self.titulo_re)
            re_permitir = re.compile(self.botao_permitir_re)
            avisadas: set[int] = set()
            memorizar_re = self.memorizar_re if self.memorizar else None
            leve = getattr(adaptador, "janelas_dialogo", None)
            varrer = (lambda: leve(self.titulo_re)) if leve is not None else adaptador.janelas

            while not self._parar.is_set():
                try:
                    janelas = varrer()
                except Exception:
                    janelas = []

                for janela in janelas:
                    if re_titulo.search(janela.titulo):
                        if tratar_aviso_seguranca(
                            adaptador, janela, self.botao_permitir_re, memorizar_re, self.log
                        ):
                            if janela.handle not in avisadas:
                                avisadas.add(janela.handle)
                                self.aceitos += 1
                                if self.log is not None:
                                    self.log.info("Aviso de seguranca do SAP GUI aceito: %r",
                                                  janela.titulo)
                        elif janela.handle not in avisadas and self.log is not None:
                            avisadas.add(janela.handle)
                            self.log.warning(
                                "Nao consegui clicar em 'Permitir' no aviso %r (botoes=%s)",
                                janela.titulo, list(janela.botoes))
                    elif (any(re_permitir.match(b) for b in janela.botoes)
                          and janela.handle not in avisadas):
                        avisadas.add(janela.handle)
                        if self.log is not None:
                            self.log.warning(
                                "Janela com botao 'Permitir' IGNORADA (titulo nao e do SAP GUI): "
                                "%r botoes=%s", janela.titulo, list(janela.botoes))

                # esquece janelas que fecharam (o Windows pode reaproveitar o numero)
                visiveis = {j.handle for j in janelas}
                avisadas &= visiveis

                self._parar.wait(self.intervalo)
        finally:
            if pythoncom is not None and com_inicializado:
                try:
                    pythoncom.CoUninitialize()
                except Exception:
                    pass
