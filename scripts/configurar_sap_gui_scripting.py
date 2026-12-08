r"""Liga/desliga os avisos "um script quer acessar o SAP GUI" (os 3 avisos rápidos do início).

Esses avisos são configurações do SAP GUI do SEU usuário do Windows (não do robô):
  SAP GUI > Opções (Alt+F12) > Acessibilidade e scripts > Scripting >
    [ ] Notificar quando um script se conectar a um GUI em execução     (WarnOnAttach)
    [ ] Notificar quando um script abrir uma conexão                     (WarnOnConnection)
Este script faz o mesmo pelo registro do Windows (HKEY_CURRENT_USER, sem precisar de administrador).

Uso (PowerShell, na pasta do projeto):
  python scripts\configurar_sap_gui_scripting.py              # só MOSTRA os valores atuais
  python scripts\configurar_sap_gui_scripting.py --aplicar    # desliga os avisos (e garante UserScripting=1)
  python scripts\configurar_sap_gui_scripting.py --reverter   # volta a avisar
Feche e abra o SAP GUI depois. Se a TI controla essa configuração (política no HKLM), o valor do
usuário pode ser ignorado: o script mostra os dois.

Atenção: desligar o aviso reduz uma proteção do SAP GUI (qualquer script passa a se conectar sem
perguntar). Faça só no computador do robô e com a anuência da TI.
"""
import sys
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent.parent))

from src.utils.console import usar_utf8  # noqa: E402
from src.utils.registro_sap import CHAVE, NOMES, gravar, ler  # noqa: E402,F401


def _mostrar(reg, titulo: str) -> None:
    print(titulo)
    for rotulo, raiz in (("Usuário (HKCU)", reg.HKEY_CURRENT_USER), ("Máquina (HKLM)", reg.HKEY_LOCAL_MACHINE)):
        valores = ler(reg, raiz)
        texto = ", ".join(f"{k}={'(não definido)' if v is None else v}" for k, v in valores.items())
        print(f"  {rotulo}: {texto}")


def main(argv=None, reg=None) -> int:
    usar_utf8()
    argv = sys.argv[1:] if argv is None else argv
    if reg is None:
        try:
            import winreg as reg
        except ImportError:
            print("Este script só funciona no Windows (módulo winreg).")
            return 2

    _mostrar(reg, "Valores atuais (WarnOn*: 1 = avisa, 0 = não avisa; UserScripting: 1 = scripting ligado):")

    if "--aplicar" in argv:
        gravar(reg, 0, 1)   # sem avisos e com o scripting explicitamente HABILITADO (o robô depende dele)
        _mostrar(reg, "\nAvisos DESLIGADOS (e scripting garantido) para o seu usuário. Valores agora:")
        print("\nFeche e abra o SAP GUI. Se o aviso continuar, a TI deve estar forçando a política (HKLM).")
    elif "--reverter" in argv:
        gravar(reg, 1)      # volta a avisar; não mexe em UserScripting
        _mostrar(reg, "\nAvisos RELIGADOS. Valores agora:")
    else:
        print("\nNada foi alterado. Use --aplicar para desligar os avisos ou --reverter para religar.")
    return 0


if __name__ == "__main__":
    sys.exit(main())
