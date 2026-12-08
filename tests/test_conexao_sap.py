"""Conexão com o SAP GUI: causa real do erro, retentativa e diagnóstico (win32com falso)."""
import importlib.util
import sys
import types
from pathlib import Path

import pytest

from src.sap.conexao import SapConnection
from src.sap.exceptions import SapNaoAbertoError, SapNaoLogadoError, SapScriptingDesabilitadoError
from src.sap.sessao import SapSession


class com_error(Exception):          # o nome da classe é o que o código procura
    def __init__(self, hresult, texto=""):
        super().__init__(hresult, texto)
        self.hresult = hresult


SAP_FECHADO = -2147221020
ACESSO_NEGADO = -2147024891


class Colecao(list):
    """Como as coleções COM do SAP: tem .Count e também aceita Children(indice)."""

    @property
    def Count(self):
        return len(self)

    def __call__(self, indice):
        return self[indice]


class Sessao:
    class Info:
        SystemName, Client, User, Transaction = "PRD", "300", "THAIS", "SESSION_MANAGER"

    def __init__(self):
        self.iniciadas = []

    def StartTransaction(self, cod):
        self.iniciadas.append(cod)
        self.Info = type("I", (), {"SystemName": "PRD", "Client": "300", "User": "THAIS", "Transaction": cod})


class Conexao:
    Description = "PRD - Produção"

    def __init__(self, sessoes):
        self.Children = Colecao(sessoes)


class App:
    def __init__(self, conexoes):
        self.Children = Colecao(conexoes)


def instalar_win32com(monkeypatch, comportamento):
    """`comportamento()` é chamado a cada GetObject: devolve um objeto SapGui ou levanta."""
    cliente = types.ModuleType("win32com.client")
    cliente.chamadas = 0

    def GetObject(nome):
        cliente.chamadas += 1
        return comportamento(cliente.chamadas)

    cliente.GetObject = GetObject
    pacote = types.ModuleType("win32com")
    pacote.client = cliente
    monkeypatch.setitem(sys.modules, "win32com", pacote)
    monkeypatch.setitem(sys.modules, "win32com.client", cliente)
    return cliente


def sapgui(app):
    return type("SapGui", (), {"GetScriptingEngine": app})()


def sem_espera():
    esperas = []
    return esperas, esperas.append


def test_sap_fechado_diz_que_nao_encontrou_e_nao_fica_tentando(monkeypatch):
    def nao_acha(n):
        raise com_error(SAP_FECHADO, "Sintaxe inválida")
    cliente = instalar_win32com(monkeypatch, nao_acha)
    esperas, dormir = sem_espera()
    with pytest.raises(SapNaoAbertoError) as e:
        SapConnection.get_application(dormir=dormir)
    assert "nao foi encontrado em execucao" in str(e.value) and "Sintaxe inválida" in str(e.value)
    assert cliente.chamadas == 1 and esperas == []                # falha definitiva: sem retentativa


def test_scripting_desabilitado_tem_mensagem_propria(monkeypatch):
    instalar_win32com(monkeypatch, lambda n: sapgui(None))        # GetScriptingEngine devolve Nothing
    with pytest.raises(SapScriptingDesabilitadoError, match="SCRIPTING esta DESABILITADO"):
        SapConnection.get_application()


def test_acesso_negado_passageiro_e_repetido_ate_funcionar(monkeypatch):
    app = App([])

    def comportamento(n):
        if n < 3:
            raise com_error(ACESSO_NEGADO, "Acesso negado")
        return sapgui(app)
    cliente = instalar_win32com(monkeypatch, comportamento)
    esperas, dormir = sem_espera()
    assert SapConnection.get_application(dormir=dormir) is app
    assert cliente.chamadas == 3 and len(esperas) == 2


def test_acesso_negado_o_tempo_todo_explica_a_causa(monkeypatch):
    def sempre_nega(n):
        raise com_error(ACESSO_NEGADO, "Acesso negado")
    cliente = instalar_win32com(monkeypatch, sempre_nega)
    esperas, dormir = sem_espera()
    with pytest.raises(SapNaoAbertoError) as e:
        SapConnection.get_application(tentativas=4, dormir=dormir)
    assert "recusou a conexao do script" in str(e.value) and "administrador" in str(e.value)
    assert cliente.chamadas == 4


def test_pywin32_ausente_diz_para_instalar(monkeypatch):
    monkeypatch.setitem(sys.modules, "win32com", None)            # import falha com ImportError
    monkeypatch.setitem(sys.modules, "win32com.client", None)
    with pytest.raises(SapNaoAbertoError, match="pywin32"):
        SapConnection.get_application()


def test_sem_login_e_sem_sessao_sao_erros_distintos(monkeypatch):
    instalar_win32com(monkeypatch, lambda n: sapgui(App([])))
    with pytest.raises(SapNaoLogadoError, match="nenhum ambiente"):
        SapConnection.get_connection()
    instalar_win32com(monkeypatch, lambda n: sapgui(App([Conexao([])])))
    with pytest.raises(SapNaoLogadoError, match="sem nenhuma sessao"):
        SapSession.get()


def test_conexao_normal_devolve_a_sessao(monkeypatch):
    sessao = Sessao()
    instalar_win32com(monkeypatch, lambda n: sapgui(App([Conexao([sessao])])))
    assert SapSession.get() is sessao


# ------------------------------------------------------------------ scripts/diagnostico_conexao_sap.py
def carregar_diagnostico():
    caminho = Path(__file__).resolve().parents[1] / "scripts" / "diagnostico_conexao_sap.py"
    spec = importlib.util.spec_from_file_location("diagnostico_conexao_sap", caminho)
    modulo = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(modulo)
    return modulo


class ClienteFalso:
    def __init__(self, comportamento):
        self._c = comportamento

    def GetObject(self, nome):
        return self._c()


def niveis(etapas):
    return [n for n, _, _ in etapas]


def test_diagnostico_para_no_sap_fechado_e_explica():
    diag = carregar_diagnostico()
    def nao_acha():
        raise com_error(SAP_FECHADO, "Sintaxe inválida")
    etapas = diag.diagnosticar(client=ClienteFalso(nao_acha), admin=None)
    assert etapas[-1][0] == "FALHOU" and "nao foi encontrado em execucao" in etapas[-1][2]


def test_diagnostico_aponta_scripting_desabilitado():
    diag = carregar_diagnostico()
    etapas = diag.diagnosticar(client=ClienteFalso(lambda: sapgui(None)), admin=None)
    assert etapas[-1][0] == "FALHOU" and "DESABILITADO" in etapas[-1][2]


def test_diagnostico_aponta_sem_login():
    diag = carregar_diagnostico()
    etapas = diag.diagnosticar(client=ClienteFalso(lambda: sapgui(App([]))), admin=None)
    assert etapas[-1][0] == "FALHOU" and "nenhum login ativo" in etapas[-1][2]


def test_diagnostico_tudo_certo_mostra_sistema_usuario_e_abre_a_transacao():
    diag = carregar_diagnostico()
    sessao = Sessao()
    etapas = diag.diagnosticar(client=ClienteFalso(lambda: sapgui(App([Conexao([sessao])]))),
                               admin=False, abrir="ME22N")
    assert "FALHOU" not in niveis(etapas)
    texto = " | ".join(d for _, _, d in etapas)
    assert "usuário=THAIS" in texto and "transação agora: ME22N" in texto
    assert sessao.iniciadas == ["ME22N"]


def test_diagnostico_sem_abrir_nao_mexe_no_sap():
    diag = carregar_diagnostico()
    sessao = Sessao()
    diag.diagnosticar(client=ClienteFalso(lambda: sapgui(App([Conexao([sessao])]))), admin=None)
    assert sessao.iniciadas == []


def test_diagnostico_alerta_quando_o_registro_diz_scripting_desligado():
    from tests.test_configurar_sap_gui import RegistroFalso
    diag = carregar_diagnostico()
    from src.utils.registro_sap import CHAVE
    reg = RegistroFalso({("HKCU", CHAVE): {"UserScripting": 0}})
    etapas = diag.diagnosticar(client=ClienteFalso(lambda: sapgui(None)), reg=reg, admin=None)
    assert any(n == "ATENÇÃO" and "UserScripting=0" in e for n, e, _ in etapas)


def test_diagnostico_avisa_quando_python_e_administrador():
    diag = carregar_diagnostico()
    etapas = diag.diagnosticar(client=ClienteFalso(lambda: sapgui(None)), admin=True)
    assert any("MESMO nível" in d for _, _, d in etapas)
