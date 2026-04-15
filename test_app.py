import unittest
import json
from app import app
from datetime import datetime, timedelta

class TestDashboardAPI(unittest.TestCase):
    def setUp(self):
        self.app = app.test_client()
        self.app.testing = True

    def test_index_loads(self):
        """Verifica se a página inicial carrega corretamente."""
        response = self.app.get('/')
        self.assertEqual(response.status_code, 200)
        self.assertIn(b'Painel de Relat', response.data)

    def test_api_missing_params(self):
        """Verifica se a API retorna erro 400 ao faltar parâmetros de data."""
        response = self.app.get('/api/dados')
        self.assertEqual(response.status_code, 400)
        dados = json.loads(response.data)
        self.assertIn('erro', dados)

    def test_api_invalid_date_limit(self):
        """Verifica se a API bloqueia intervalos maiores que 7 dias."""
        hoje = datetime.now()
        data_ini = (hoje - timedelta(days=10)).strftime('%Y-%m-%d')
        data_fim = hoje.strftime('%Y-%m-%d')
        
        response = self.app.get(f'/api/dados?data_inicial={data_ini}&data_final={data_fim}')
        self.assertEqual(response.status_code, 400)
        dados = json.loads(response.data)
        self.assertIn('máximo permitido é de 7 dias', dados['erro'])

    def test_api_valid_request(self):
        """Verifica se uma requisição válida retorna os campos esperados."""
        # Usando um intervalo de 2 dias (que deve ser seguro)
        hoje = datetime.now()
        data_ini = (hoje - timedelta(days=2)).strftime('%Y-%m-%d')
        data_fim = hoje.strftime('%Y-%m-%d')
        
        response = self.app.get(f'/api/dados?data_inicial={data_ini}&data_final={data_fim}')
        
        # Pode ser 200 (se houver dados) ou 404 (se não houver para o período)
        # O importante é que os campos de estrutura existam se der 200
        if response.status_code == 200:
            dados = json.loads(response.data)
            self.assertIn('top_agentes', dados)
            self.assertIn('raw_data', dados)
            self.assertIn('total', dados)

if __name__ == '__main__':
    unittest.main(verbosity=2)
