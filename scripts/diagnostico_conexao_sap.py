r"""Descobre POR QUE o robô não conecta/abre a transação no SAP, passo a passo.

Uso (PowerShell, SAP GUI aberto e logado):
  python scripts\diagnostico_conexao_sap.py                # só olha, não altera nada
  python scripts\diagnostico_conexao_sap.py --abrir        # também abre a transação (ME22N)
O robô antes dizia "SAP GUI não está aberto" para qualquer falha; aqui cada etapa mostra o que
realmente aconteceu (SAP fechado, scripting desabilitado, acesso negado, sem login...).
"""
import sys
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent.parent))

from src.sap.conexao import _explicar  # noqa: E402
from src.utils.console import usar_utf8  # noqa: E402
from src.utils.registro_sap import ler  # noqa: E402

OK, FALHOU, INFO, ATENCAO = "OK", "FALHOU", "INFO", "ATENÇÃO"


def _admin() -> bool | None:
    try:
        import ctypes
        return bool(ctypes.windll.shell32.IsUserAnAdmin())
    except Exception:
        return None


def diagnosticar(client=None, reg=None, admin=_admin, abrir: str | None = None) -> list[tuple[str, str, str]]:
    """Devolve [(nivel, etapa, detalhe)]. Para na primeira falha que impede de continuar."""
    etapas: list[tuple[str, str, str]] = []

    def add(nivel, etapa, detalhe=""):
        etapas.append((nivel, etapa, detalhe))

    # --- registro do SAP GUI (informativo; vem primeiro porque explica falhas de scripting)
    if reg is not None:
        for rotulo, raiz in (("usuário", reg.HKEY_CURRENT_USER), ("máquina", reg.HKEY_LOCAL_MACHINE)):
            v = ler(reg, raiz)
            texto = ", ".join(f"{k}={'(não definido)' if x is None else x}" for k, x in v.items())
            add(INFO, f"Registro do SAP GUI ({rotulo})", texto)
            if v.get("UserScripting") == 0:
                add(ATENCAO, f"UserScripting=0 no registro ({rotulo})",
                    "o scripting está desligado: rode scripts\\configurar_sap_gui_scripting.py --aplicar "
                    "(ou ative em Alt+F12 > Opções > Acessibilidade e scripts > Scripting)")
    a = admin() if callable(admin) else admin
    if a is not None:
        add(INFO, "Python rodando como administrador",
            "sim (o SAP GUI precisa estar no MESMO nível)" if a else "não")

    # --- pywin32
    if client is None:
        try:
            import win32com.client as client
        except ImportError as e:
            add(FALHOU, "pywin32 instalado?", f"não: {e}. Rode: pip install pywin32")
            return etapas
    add(OK, "pywin32 instalado")

    # --- SAP GUI em execução
    try:
        sap_gui = client.GetObject("SAPGUI")
    except Exception as e:
        add(FALHOU, "SAP GUI em execução (GetObject)", _explicar(e))
        return etapas
    add(OK, "SAP GUI em execução (GetObject)")

    # --- scripting habilitado
    try:
        app = sap_gui.GetScriptingEngine
    except Exception as e:
        add(FALHOU, "Scripting habilitado (GetScriptingEngine)", _explicar(e))
        return etapas
    if app is None:
        add(FALHOU, "Scripting habilitado (GetScriptingEngine)",
            "o SAP GUI está aberto, mas o scripting está DESABILITADO. Ative em Alt+F12 > Opções > "
            "Acessibilidade e scripts > Scripting > 'Habilitar scripts'")
        return etapas
    add(OK, "Scripting habilitado (GetScriptingEngine)")

    # --- conexões e sessões
    try:
        n = int(app.Children.Count)
    except Exception as e:
        add(FALHOU, "Conexões do SAP", f"{type(e).__name__}: {e}")
        return etapas
    if n == 0:
        add(FALHOU, "Conexões do SAP", "nenhum login ativo: entre no SAP (SAP Logon) e deixe a sessão aberta")
        return etapas
    for i in range(n):
        try:
            conn = app.Children(i)
            add(INFO, f"Conexão {i}", f"{getattr(conn, 'Description', '?')} | sessões: {int(conn.Children.Count)}")
        except Exception as e:
            add(ATENCAO, f"Conexão {i}", f"{type(e).__name__}: {e}")

    try:
        sessao = app.Children(0).Children(0)
        info = sessao.Info
        add(OK, "Sessão 0 acessível",
            f"sistema={info.SystemName} mandante={info.Client} usuário={info.User} transação atual={info.Transaction}")
    except Exception as e:
        add(FALHOU, "Sessão 0 acessível", f"{type(e).__name__}: {e}")
        return etapas

    if abrir:
        try:
            sessao.StartTransaction(abrir)
            add(OK, f"Abrir a transação {abrir}", f"transação agora: {sessao.Info.Transaction}")
        except Exception as e:
            add(FALHOU, f"Abrir a transação {abrir}", f"{type(e).__name__}: {e}")
    return etapas


def main(argv=None, client=None, reg=None) -> int:
    usar_utf8()
    argv = sys.argv[1:] if argv is None else argv
    if reg is None:
        try:
            import winreg as reg
        except ImportError:
            reg = None
    import config as cfg_mod
    etapas = diagnosticar(client=client, reg=reg, abrir=cfg_mod.carregar().transacao if "--abrir" in argv else None)
    for nivel, etapa, detalhe in etapas:
        print(f"[{nivel:8}] {etapa}" + (f": {detalhe}" if detalhe else ""))
    falhas = [e for e in etapas if e[0] == FALHOU]
    print()
    if falhas:
        print(f"CONCLUSÃO: parou em '{falhas[0][1]}'. Corrija isso primeiro e rode de novo.")
        return 1
    print("CONCLUSÃO: a conexão com o SAP GUI está funcionando." + (
        "" if "--abrir" in argv else " (use --abrir para testar a abertura da transação)"))
    return 0


if __name__ == "__main__":
    sys.exit(main())
