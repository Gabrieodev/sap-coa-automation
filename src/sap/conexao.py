"""Conexao com o SAP GUI via scripting (COM).

Antes, QUALQUER falha ao conectar virava "SAP GUI nao esta aberto", mesmo com o SAP aberto. Agora a
mensagem diz a causa real (SAP fechado, scripting desabilitado, acesso negado, sem login) e traz o erro
original do Windows, e falhas passageiras (SAP ocupado, aviso de seguranca pendente) sao repetidas.
"""
import time

from src.sap.exceptions import (SapNaoAbertoError, SapNaoLogadoError,
                                SapScriptingDesabilitadoError)

# Falhas COM que costumam ser passageiras: SAP ocupado, chamada rejeitada, acesso negado enquanto um
# aviso de seguranca de script aguarda resposta.
_PASSAGEIROS = {-2147417846, -2147418111, -2147024891}
_SAP_NAO_EXECUTANDO = -2147221020      # MK_E_SYNTAX: GetObject("SAPGUI") nao achou o SAP GUI em execucao
_ACESSO_NEGADO = -2147024891


def _hresult(exc) -> int | None:
    h = getattr(exc, "hresult", None)
    if isinstance(h, int):
        return h
    return exc.args[0] if exc.args and isinstance(exc.args[0], int) else None


def _explicar(exc) -> str:
    h = _hresult(exc)
    detalhe = f"{type(exc).__name__}: {exc}"
    if h == _SAP_NAO_EXECUTANDO:
        causa = ("O SAP GUI (SAP Logon / sessao SAP) nao foi encontrado em execucao neste usuario do "
                 "Windows. Abra o SAP, faca login e deixe a sessao aberta.")
    elif h == _ACESSO_NEGADO:
        causa = ("O SAP GUI recusou a conexao do script (acesso negado). Causas: aviso de seguranca de "
                 "script ainda pendente, ou Python e SAP GUI rodando com permissoes diferentes (um "
                 "deles 'como administrador').")
    else:
        causa = ("Nao consegui conectar ao SAP GUI. Causas comuns: SAP fechado, Python e SAP GUI com "
                 "permissoes diferentes (um 'como administrador') ou scripting desabilitado.")
    return f"{causa} [erro do Windows: {detalhe}]"


class SapConnection:

    @staticmethod
    def get_application(tentativas: int = 4, espera: float = 1.5, dormir=time.sleep):
        try:
            import win32com.client  # import tardio: permite rodar testes/simulacao sem SAP
        except ImportError as e:
            raise SapNaoAbertoError(
                "O pacote pywin32 nao esta instalado neste ambiente (pip install pywin32)."
            ) from e

        ultimo = None
        for n in range(1, tentativas + 1):
            try:
                sap_gui = win32com.client.GetObject("SAPGUI")
                app = sap_gui.GetScriptingEngine
            except Exception as e:
                ultimo = e
                if n < tentativas and _hresult(e) in _PASSAGEIROS:
                    dormir(espera)
                    continue
                break

            if app is None:
                raise SapScriptingDesabilitadoError(
                    "O SAP GUI esta aberto, mas o SCRIPTING esta DESABILITADO. Ative em: SAP GUI > "
                    "Opcoes (Alt+F12) > Acessibilidade e scripts > Scripting > 'Habilitar scripts' "
                    "(o servidor tambem precisa ter sapgui/user_scripting = TRUE). Para conferir: "
                    "python scripts\\diagnostico_conexao_sap.py")
            return app

        raise SapNaoAbertoError(_explicar(ultimo))

    @staticmethod
    def get_connection(index=0):
        app = SapConnection.get_application()

        if app.Children.Count == 0:
            raise SapNaoLogadoError(
                "SAP GUI aberto, porem nenhum ambiente esta logado."
            )

        return app.Children(index)
