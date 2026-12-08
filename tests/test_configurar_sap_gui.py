"""scripts/configurar_sap_gui_scripting.py: liga/desliga os avisos de scripting do SAP GUI (registro)."""
import importlib.util
from pathlib import Path


def carregar_script():
    caminho = Path(__file__).resolve().parents[1] / "scripts" / "configurar_sap_gui_scripting.py"
    spec = importlib.util.spec_from_file_location("configurar_sap_gui_scripting", caminho)
    modulo = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(modulo)
    return modulo


class Chave:
    def __init__(self, dados): self.dados = dados
    def __enter__(self): return self
    def __exit__(self, *a): return False


class RegistroFalso:
    """winreg de mentirinha: {(raiz, subchave): {nome: valor}}."""
    HKEY_CURRENT_USER, HKEY_LOCAL_MACHINE = "HKCU", "HKLM"
    KEY_READ, KEY_SET_VALUE, REG_DWORD = 1, 2, 4

    def __init__(self, dados=None):
        self.dados = dados or {}

    def OpenKey(self, raiz, sub, reservado, acesso):
        if (raiz, sub) not in self.dados:
            raise FileNotFoundError(sub)
        return Chave(self.dados[(raiz, sub)])

    def QueryValueEx(self, chave, nome):
        if nome not in chave.dados:
            raise FileNotFoundError(nome)
        return chave.dados[nome], self.REG_DWORD

    def CreateKeyEx(self, raiz, sub, reservado, acesso):
        return Chave(self.dados.setdefault((raiz, sub), {}))

    def SetValueEx(self, chave, nome, reservado, tipo, valor):
        chave.dados[nome] = valor


def test_sem_argumentos_so_mostra_e_nao_altera():
    mod = carregar_script()
    reg = RegistroFalso({("HKCU", mod.CHAVE): {"WarnOnAttach": 1, "WarnOnConnection": 1}})
    assert mod.main([], reg) == 0
    assert reg.dados[("HKCU", mod.CHAVE)] == {"WarnOnAttach": 1, "WarnOnConnection": 1}


def test_aplicar_desliga_os_dois_avisos_e_garante_o_scripting_ligado():
    mod = carregar_script()
    reg = RegistroFalso()
    assert mod.main(["--aplicar"], reg) == 0
    assert reg.dados[("HKCU", mod.CHAVE)] == {"WarnOnAttach": 0, "WarnOnConnection": 0, "UserScripting": 1}
    assert ("HKLM", mod.CHAVE) not in reg.dados          # nunca mexe na máquina (exigiria administrador)


def test_reverter_volta_a_avisar_sem_desligar_o_scripting():
    mod = carregar_script()
    reg = RegistroFalso({("HKCU", mod.CHAVE): {"WarnOnAttach": 0, "WarnOnConnection": 0, "UserScripting": 1}})
    mod.main(["--reverter"], reg)
    assert reg.dados[("HKCU", mod.CHAVE)] == {"WarnOnAttach": 1, "WarnOnConnection": 1, "UserScripting": 1}


def test_ler_distingue_nao_definido_de_zero():
    mod = carregar_script()
    reg = RegistroFalso({("HKLM", mod.CHAVE): {"WarnOnAttach": 0}})
    assert mod.ler(reg, "HKLM") == {"UserScripting": None, "WarnOnAttach": 0, "WarnOnConnection": None}
    assert mod.ler(reg, "HKCU") == {"UserScripting": None, "WarnOnAttach": None, "WarnOnConnection": None}
