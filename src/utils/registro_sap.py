"""Leitura/escrita das opcoes de scripting do SAP GUI no registro do Windows (winreg injetavel)."""

CHAVE = r"Software\SAP\SAPGUI Front\SAP Frontend Server\Security"
AVISOS = ("WarnOnAttach", "WarnOnConnection")     # 1 = avisa quando um script se conecta
NOMES = ("UserScripting",) + AVISOS               # UserScripting: 1 = scripting habilitado (o robo precisa)


def ler(reg, raiz) -> dict:
    """{nome: valor ou None} da chave de seguranca do SAP GUI na raiz (HKCU ou HKLM)."""
    achados = {}
    for nome in NOMES:
        try:
            with reg.OpenKey(raiz, CHAVE, 0, reg.KEY_READ) as chave:
                achados[nome] = reg.QueryValueEx(chave, nome)[0]
        except OSError:
            achados[nome] = None
    return achados


def gravar(reg, avisar: int, scripting: int | None = None) -> None:
    """Grava os avisos (0/1) e, se informado, UserScripting em HKEY_CURRENT_USER (cria a chave)."""
    with reg.CreateKeyEx(reg.HKEY_CURRENT_USER, CHAVE, 0, reg.KEY_SET_VALUE) as chave:
        for nome in AVISOS:
            reg.SetValueEx(chave, nome, 0, reg.REG_DWORD, int(avisar))
        if scripting is not None:
            reg.SetValueEx(chave, "UserScripting", 0, reg.REG_DWORD, int(scripting))
