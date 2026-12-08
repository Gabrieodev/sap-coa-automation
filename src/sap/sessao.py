# Mantem a sessão dentro do SAP

from src.sap.conexao import SapConnection
from src.sap.exceptions import SapNaoLogadoError

class SapSession:

    @staticmethod
    def get(index_conexao=0, index_sessao=0):
        connection = SapConnection.get_connection(index_conexao)
        if connection.Children.Count == 0:
            raise SapNaoLogadoError("A conexao do SAP esta aberta, mas sem nenhuma sessao.")
        return connection.Children(index_sessao)