from pathlib import Path
import sys
import unittest

PLATFORM = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(PLATFORM))

try:
    from fastapi.testclient import TestClient
    from api.main import create_app
    app = create_app()
    client = TestClient(app)
    TEST_CLIENT_AVAILABLE = True
except (ImportError, RuntimeError):
    TEST_CLIENT_AVAILABLE = False


class MCDAApiTests(unittest.TestCase):
    def setUp(self):
        if not TEST_CLIENT_AVAILABLE:
            self.skipTest('FastAPI / TestClient unavailable')
        self.client = client
        self.sample_solutions = [
            {'solution_id': 'sol_1', 'selected_candidate_ids': ['c1', 'c2'], 'unmet_demand': 120.0, 'network_access_cost': 450.0, 'cvar_risk_p90': 850.0, 'proxy_cost': 2500.0},
            {'solution_id': 'sol_2', 'selected_candidate_ids': ['c3'], 'unmet_demand': 80.0, 'network_access_cost': 580.0, 'cvar_risk_p90': 920.0, 'proxy_cost': 3100.0},
            {'solution_id': 'sol_3', 'selected_candidate_ids': ['c1', 'c4'], 'unmet_demand': 150.0, 'network_access_cost': 380.0, 'cvar_risk_p90': 710.0, 'proxy_cost': 1800.0},
        ]

    def test_mcda_compromise_topsis(self):
        payload = {
            'method': 'topsis',
            'solutions': self.sample_solutions,
            'weights': {'w_u': 0.35, 'w_c': 0.25, 'w_r': 0.20, 'w_q': 0.20}
        }
        response = self.client.post('/api/v1/mcda/compromise', json=payload)
        self.assertEqual(response.status_code, 200)
        data = response.json()
        self.assertEqual(data['method'], 'topsis')
        self.assertEqual(len(data['rankings']), 3)
        self.assertEqual(data['rankings'][0]['rank'], 1)
        self.assertIn('closeness', data['rankings'][0])

    def test_archived_methods_are_rejected(self):
        for method in ("vikor", "promethee"):
            response = self.client.post('/api/v1/mcda/compromise', json={'method': method, 'solutions': self.sample_solutions})
            self.assertEqual(response.status_code, 422, method)

    def test_missing_objective_is_not_zero_filled(self):
        broken = [{'solution_id': 's', 'unmet_demand': 1.0, 'network_access_cost': 2.0, 'cvar_risk_p90': 3.0}]
        response = self.client.post('/api/v1/mcda/compromise', json={'method': 'topsis', 'solutions': broken})
        self.assertEqual(response.status_code, 422)
        self.assertIn('proxy_cost', response.json()['detail'])

    def test_topsis_response_carries_post_hoc_provenance(self):
        response = self.client.post('/api/v1/mcda/compromise', json={'solutions': self.sample_solutions})
        data = response.json()
        self.assertEqual(data['interpretation'], 'post_hoc_preference_layer_not_thesis_result')
        self.assertEqual(data['provenance']['status'], 'exploratory')

    def test_archived_mcda_personas_route_is_gone(self):
        self.assertEqual(self.client.get('/api/v1/mcda/personas').status_code, 404)

    def test_mcda_validation_empty_solutions(self):
        payload = {'method': 'topsis', 'solutions': []}
        response = self.client.post('/api/v1/mcda/compromise', json=payload)
        self.assertEqual(response.status_code, 422)


if __name__ == '__main__':
    unittest.main()
