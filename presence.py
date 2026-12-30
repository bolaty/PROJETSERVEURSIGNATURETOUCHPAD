"""Registre des applications connectées au serveur temps réel.

Gardé en mémoire : une seule instance du serveur doit tourner.
Une personne est présente tant qu'il lui reste au moins un socket ouvert.
"""
from datetime import datetime, timezone


def _maintenant():
    return datetime.now(timezone.utc)


class Registre:
    def __init__(self, horloge=_maintenant):
        self._horloge = horloge
        self._apps = {}   # {app_id: {numero: {sid: heure de connexion}}}
        self._sids = {}   # {sid: (app_id, numero)}

    def connecter(self, app_id, numero, sid):
        app_id = str(app_id or '').strip()
        numero = str(numero or '').strip()
        if not app_id or numero in ('', 'undefined', 'null'):
            return False
        if self._sids.get(sid) == (app_id, numero):
            return True
        self.retirer(sid)
        self._apps.setdefault(app_id, {}).setdefault(numero, {})[sid] = self._horloge()
        self._sids[sid] = (app_id, numero)
        return True

    def retirer(self, sid):
        identite = self._sids.pop(sid, None)
        if identite is None:
            return None
        app_id, numero = identite
        sockets = self._apps.get(app_id, {}).get(numero, {})
        sockets.pop(sid, None)
        if not sockets:
            self._apps.get(app_id, {}).pop(numero, None)
        if not self._apps.get(app_id):
            self._apps.pop(app_id, None)
        return identite

    def effectif(self, app_id):
        return len(self._apps.get(app_id, {}))

    def total(self):
        return sum(len(personnes) for personnes in self._apps.values())

    def dernier_sid(self, app_id, numero):
        sockets = self._apps.get(app_id, {}).get(str(numero), {})
        return next(reversed(sockets)) if sockets else None

    def liste(self):
        return [
            {
                'application': app_id,
                'numero': numero,
                'connecteDepuis': min(sockets.values()).strftime('%Y-%m-%dT%H:%M:%SZ'),
                'sessions': len(sockets),
            }
            for app_id, personnes in list(self._apps.items())
            for numero, sockets in list(personnes.items())
        ]
