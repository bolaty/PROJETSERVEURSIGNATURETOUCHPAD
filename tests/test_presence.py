import unittest
from datetime import datetime, timezone, timedelta

from flask import Flask
from flask_socketio import SocketIO

from presence import Registre
from presence_web import brancher


class Horloge:
    def __init__(self):
        self.t = datetime(2026, 1, 1, 8, 0, tzinfo=timezone.utc)

    def __call__(self):
        self.t += timedelta(minutes=1)
        return self.t


class RegistreTests(unittest.TestCase):
    def setUp(self):
        self.r = Registre(Horloge())

    def test_deux_onglets_font_une_personne_avec_la_premiere_heure(self):
        self.r.connecter('ZENITHWEB', '1', 'a')
        self.r.connecter('ZENITHWEB', '1', 'b')
        self.assertEqual(self.r.liste(), [{'application': 'ZENITHWEB', 'numero': '1',
                                           'connecteDepuis': '2026-01-01T08:01:00Z', 'sessions': 2}])

    def test_fermer_le_plus_ancien_garde_la_personne(self):
        self.r.connecter('ZENITHWEB', '1', 'a')
        self.r.connecter('ZENITHWEB', '1', 'b')
        self.r.retirer('a')
        self.assertEqual(self.r.effectif('ZENITHWEB'), 1)
        self.assertEqual(self.r.dernier_sid('ZENITHWEB', '1'), 'b')
        self.r.retirer('b')
        self.assertEqual(self.r.total(), 0)
        self.assertIsNone(self.r.dernier_sid('ZENITHWEB', '1'))

    def test_numero_entier_ou_texte(self):
        self.r.connecter('ZENITHMOBILE', 100000001, 'a')
        self.r.connecter('ZENITHMOBILE', '100000001', 'b')
        self.assertEqual(self.r.effectif('ZENITHMOBILE'), 1)

    def test_annonce_incomplete_refusee(self):
        for app, num in [('', '1'), ('ZENITHWEB', None), ('ZENITHWEB', ''), (None, '1'), ('ZENITHWEB', 'undefined')]:
            self.assertFalse(self.r.connecter(app, num, 'a'))
        self.assertEqual(self.r.total(), 0)

    def test_un_socket_qui_change_d_identite_libere_l_ancienne(self):
        self.r.connecter('ZENITHWEB', '1', 'a')
        self.r.connecter('ZENITHWEB', '2', 'a')
        self.assertEqual([p['numero'] for p in self.r.liste()], ['2'])

    def test_retirer_un_socket_inconnu(self):
        self.assertIsNone(self.r.retirer('zzz'))


class ServeurTests(unittest.TestCase):
    def nouvelle_app(self, secret):
        app = Flask(__name__)
        self.socketio = SocketIO(app, async_mode='threading')
        self.registre = Registre()
        brancher(app, self.socketio, self.registre, secret)
        return app

    def setUp(self):
        self.app = self.nouvelle_app('s3cret')

    def client(self):
        return self.socketio.test_client(self.app)

    def statuts(self, c):
        return [e['args'][0] for e in c.get_received() if e['name'] == 'status']

    def test_compteur_web_ignore_les_autres_applications(self):
        web = self.client()
        web.emit('connect_cashier', {'APP_ID': 'ZENITHWEB', 'OP_CODEOPERATEUR': '1'})
        for i in range(3):
            self.client().emit('connect_cashier', {'APP_ID': 'TONTINEMOBILE', 'OP_CODEOPERATEUR': str(100 + i)})
        dernier = self.statuts(web)[-1]
        self.assertEqual((dernier['connected_count'], dernier['connected_countTontineMobile'],
                          dernier['connected_countGlobale']), (1, 3, 4))

    def test_nul_ne_retire_un_autre(self):
        victime, intrus = self.client(), self.client()
        victime.emit('connect_cashier', {'APP_ID': 'ZENITHWEB', 'OP_CODEOPERATEUR': '1'})
        intrus.emit('disconnect_cashier', {'APP_ID': 'ZENITHWEB', 'OP_CODEOPERATEUR': '1'})
        self.assertEqual(self.registre.effectif('ZENITHWEB'), 1)

    def test_coupure_retire_et_previent(self):
        a, b = self.client(), self.client()
        a.emit('connect_cashier', {'APP_ID': 'ZENITHWEB', 'OP_CODEOPERATEUR': '1'})
        a.disconnect()
        self.assertEqual(self.statuts(b)[-1]['connected_count'], 0)

    def test_route_protegee(self):
        http = self.app.test_client()
        self.assertEqual(http.get('/api/presence').status_code, 401)
        self.assertEqual(http.get('/api/presence', headers={'X-Presence-Secret': 'faux'}).status_code, 401)
        ok = http.get('/api/presence', headers={'X-Presence-Secret': 's3cret'})
        self.assertEqual((ok.status_code, ok.json), (200, {'presences': []}))

    def test_sans_secret_configure_tout_est_refuse(self):
        app = self.nouvelle_app(None)
        reponse = app.test_client().get('/api/presence', headers={'X-Presence-Secret': ''})
        self.assertEqual(reponse.status_code, 503)


if __name__ == '__main__':
    unittest.main()
