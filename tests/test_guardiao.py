"""Guardião: aceita sozinho os avisos de segurança do SAP GUI durante toda a execução."""
import sys
import threading
import time

import pytest

from src.sap import dialogo_arquivo, guardiao as modulo_guardiao
from src.sap.dialogo_arquivo import DialogoArquivo, JanelaInfo
from src.sap.guardiao import GuardiaoSeguranca


def aviso(handle, titulo="Segurança SAPGUI"):
    return JanelaInfo(handle, titulo, "#32770", ("&Memorizar minha decisão", "&Permitir", "&Rejeitar"))


class WinFalso:
    def __init__(self, visiveis=(), clique_funciona=True):
        self.visiveis, self.clique_funciona = list(visiveis), clique_funciona
        self.eventos, self._lock = [], threading.Lock()

    def janelas_dialogo(self, titulo_re=None):
        with self._lock:
            return list(self.visiveis)

    def janelas(self):
        return self.janelas_dialogo()

    def marcar_caixa(self, handle, caixa_re):
        self.eventos.append(("caixa", handle))
        return True

    def clicar_botao(self, handle, botao_re):
        with self._lock:
            self.eventos.append(("clique", handle))
            if not self.clique_funciona:
                return False
            self.visiveis = [j for j in self.visiveis if j.handle != handle]
        return True


class LogFalso:
    def __init__(self):
        self.infos, self.avisos = [], []

    def info(self, msg, *a):
        self.infos.append(msg % a if a else msg)

    def warning(self, msg, *a):
        self.avisos.append(msg % a if a else msg)


@pytest.fixture(autouse=True)
def _limpo(monkeypatch):
    dialogo_arquivo._ACEITOS.clear()


def esperar(condicao, limite=3.0):
    fim = time.monotonic() + limite
    while time.monotonic() < fim:
        if condicao():
            return True
        time.sleep(0.01)
    return False


def test_aceita_os_tres_avisos_do_inicio_marcando_memorizar():
    win, log = WinFalso([aviso(1), aviso(2), aviso(3)]), LogFalso()
    g = GuardiaoSeguranca(adaptador=win, intervalo=0.01, log=log).iniciar()
    assert esperar(lambda: g.aceitos == 3)
    g.parar()
    assert sorted(h for e, h in win.eventos if e == "clique") == [1, 2, 3]
    assert [e for e, h in win.eventos if h == 1] == ["caixa", "clique"]        # memoriza ANTES
    assert any("3 aviso(s)" in i for i in log.infos)


def test_aviso_que_chega_depois_tambem_e_aceito():
    win = WinFalso([])
    g = GuardiaoSeguranca(adaptador=win, intervalo=0.01).iniciar()
    time.sleep(0.1)
    win.visiveis.append(aviso(9))
    assert esperar(lambda: g.aceitos == 1)
    g.parar()


def test_sem_memorizar_so_clica_em_permitir():
    win = WinFalso([aviso(5)])
    g = GuardiaoSeguranca(adaptador=win, memorizar=False, intervalo=0.01).iniciar()
    assert esperar(lambda: g.aceitos == 1)
    g.parar()
    assert win.eventos == [("clique", 5)]


def test_janela_de_outro_programa_com_botao_permitir_nunca_e_clicada():
    outra = JanelaInfo(8, "Firewall do Windows", "#32770", ("Permitir", "Bloquear"))
    win, log = WinFalso([outra]), LogFalso()
    g = GuardiaoSeguranca(adaptador=win, intervalo=0.01, log=log).iniciar()
    assert esperar(lambda: any("IGNORADA" in a for a in log.avisos))
    g.parar()
    assert win.eventos == [] and g.aceitos == 0


def test_clique_que_falha_e_registrado_uma_vez_so():
    win, log = WinFalso([aviso(4)], clique_funciona=False), LogFalso()
    g = GuardiaoSeguranca(adaptador=win, intervalo=0.01, log=log).iniciar()
    assert esperar(lambda: any("Nao consegui clicar" in a for a in log.avisos))
    time.sleep(0.1)
    g.parar()
    assert len([a for a in log.avisos if "Nao consegui clicar" in a]) == 1
    assert g.aceitos == 0


def test_parar_encerra_a_thread():
    g = GuardiaoSeguranca(adaptador=WinFalso(), intervalo=0.01).iniciar()
    g.parar()
    assert not g._thread.is_alive()


def test_sem_pywinauto_fica_inativo_e_avisa(monkeypatch):
    def sem_pywinauto():
        raise ImportError("sem pywinauto")
    monkeypatch.setattr(modulo_guardiao, "AdaptadorPywinauto", sem_pywinauto)
    log = LogFalso()
    g = GuardiaoSeguranca(intervalo=0.01, log=log).iniciar()
    g._thread.join(2)
    assert not g.ativo and any("desativado" in a for a in log.avisos)


def test_janela_que_fecha_e_reaproveita_o_numero_e_tratada_de_novo():
    win = WinFalso([aviso(6)])
    g = GuardiaoSeguranca(adaptador=win, intervalo=0.01).iniciar()
    assert esperar(lambda: g.aceitos == 1)
    time.sleep(0.1)
    dialogo_arquivo._ACEITOS.clear()           # (o registro expira sozinho em 30 s)
    win.visiveis.append(aviso(6))              # outro aviso, mesmo número de janela
    assert esperar(lambda: g.aceitos == 2)
    g.parar()


def test_guardiao_e_vigia_do_anexo_clicam_uma_vez_so(tmp_path, monkeypatch):
    """Os dois enxergam a mesma janela ao mesmo tempo: o clique tem que acontecer uma única vez."""
    class PythoncomFalso:
        COINIT_APARTMENTTHREADED = 2
        def CoInitializeEx(self, m): pass
        def CoUninitialize(self): pass
    monkeypatch.setitem(sys.modules, "pythoncom", PythoncomFalso())

    liberado = threading.Event()

    class SapQueBloqueia:
        def tratar_importar_file(self, caminho):
            assert liberado.wait(5), "ninguém clicou em Permitir"
            return True

    class Win(WinFalso):
        def clicar_botao(self, handle, botao_re):
            ok = super().clicar_botao(handle, botao_re)
            liberado.set()
            return ok

    win = Win([aviso(11)])
    arq = tmp_path / "COA.pdf"
    arq.write_bytes(b"%PDF")
    g = GuardiaoSeguranca(adaptador=win, intervalo=0.01).iniciar()
    d = DialogoArquivo(timeout=4, espera_seguranca=0.2, adaptador=win, adaptador_sap=SapQueBloqueia(),
                       intervalo=0.01)
    t = d.iniciar(arq)
    t.aguardar(6)
    g.parar()
    assert t.erro is None and t.concluida
    assert [e for e, h in win.eventos if e == "clique"] == ["clique"]          # um clique só


# ------------------------------------------------------------------ ligação no main
def _ambiente_main(tmp_path, monkeypatch, simulado=False):
    from openpyxl import Workbook
    import main as main_mod
    from tests.conftest import criar_pdf
    wb = Workbook(); wb.active.append(["PROCESSO", "PEDIDO SAP"]); wb.active.append(["0226/25", 4501039840])
    wb.save(tmp_path / "base.xlsx")
    criar_pdf(tmp_path / "sp" / "0226-25", "coa.pdf")
    for k, v in {"COA_PLANILHA": tmp_path / "base.xlsx", "COA_RAIZ_ARQUIVOS": tmp_path / "sp",
                 "COA_LOGS_DIR": tmp_path / "logs", "COA_ARQUIVO_ESTADO": tmp_path / "e.csv"}.items():
        monkeypatch.setenv(k, str(v))
    monkeypatch.setattr(sys, "argv", ["main.py"] + (["--simulado"] if simulado else []))
    return main_mod


def test_main_real_liga_o_guardiao_antes_de_conectar_ao_sap_e_desliga_no_fim(tmp_path, monkeypatch):
    from src.sap.simulado import SapSimulado
    main_mod = _ambiente_main(tmp_path, monkeypatch)
    ordem = []

    class GuardiaoFalso:
        def parar(self): ordem.append("parar")

    monkeypatch.setattr(main_mod, "_iniciar_guardiao", lambda cfg, log: (ordem.append("guardiao"), GuardiaoFalso())[1])
    monkeypatch.setattr(main_mod, "_sap_real", lambda cfg, log: (ordem.append("sap"), SapSimulado())[1])
    assert main_mod.main() == 0
    assert ordem == ["guardiao", "sap", "parar"]


def test_main_simulado_nao_liga_o_guardiao(tmp_path, monkeypatch):
    main_mod = _ambiente_main(tmp_path, monkeypatch, simulado=True)
    monkeypatch.setattr(main_mod, "_iniciar_guardiao", lambda cfg, log: (_ for _ in ()).throw(AssertionError("ligou")))
    assert main_mod.main() == 0


def test_guardiao_pode_ser_desligado_pela_config(tmp_path, monkeypatch):
    from src.sap.simulado import SapSimulado
    main_mod = _ambiente_main(tmp_path, monkeypatch)
    monkeypatch.setenv("COA_GUARDIAO_SEGURANCA", "nao")
    monkeypatch.setattr(main_mod, "_iniciar_guardiao", lambda cfg, log: (_ for _ in ()).throw(AssertionError("ligou")))
    monkeypatch.setattr(main_mod, "_sap_real", lambda cfg, log: SapSimulado())
    assert main_mod.main() == 0


def test_guardiao_e_desligado_mesmo_quando_a_execucao_aborta(tmp_path, monkeypatch):
    from src.erros import ErroFatal
    main_mod = _ambiente_main(tmp_path, monkeypatch)
    ordem = []

    class GuardiaoFalso:
        def parar(self): ordem.append("parar")

    def sap_que_explode(cfg, log):
        raise ErroFatal("SAP fora do ar")

    monkeypatch.setattr(main_mod, "_iniciar_guardiao", lambda cfg, log: GuardiaoFalso())
    monkeypatch.setattr(main_mod, "_sap_real", sap_que_explode)
    assert main_mod.main() == 2 and ordem == ["parar"]


def test_teste_conexao_tambem_usa_o_guardiao(tmp_path, monkeypatch):
    main_mod = _ambiente_main(tmp_path, monkeypatch)
    monkeypatch.setattr(sys, "argv", ["main.py", "--teste-conexao"])
    ordem = []

    class GuardiaoFalso:
        def parar(self): ordem.append("parar")

    class NavFalsa:
        def abrir_transacao(self, cod): ordem.append("abriu " + cod)

    monkeypatch.setattr(main_mod, "_iniciar_guardiao", lambda cfg, log: (ordem.append("guardiao"), GuardiaoFalso())[1])
    monkeypatch.setattr("src.sap.navegacao.SapNavigation", NavFalsa)
    assert main_mod.main() == 0
    assert ordem == ["guardiao", "abriu ME22N", "parar"]
