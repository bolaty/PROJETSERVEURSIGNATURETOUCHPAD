"""Branche le registre de présence sur Flask et Socket.IO.

La liste des connectés n'est jamais diffusée aux clients : seule l'API la lit,
par GET /api/presence, avec le secret partagé.
"""
import hmac
import logging

from flask import jsonify, request
from flask_socketio import emit

logger = logging.getLogger(__name__)


def brancher(app, socketio, registre, secret):

    def diffuser(message, app_id, numero):
        emit('status', {
            'message': message,
            'connected_count': registre.effectif('ZENITHWEB'),
            'connected_countTontineWeb': registre.effectif('TONTINEWEB'),
            'connected_countZenithMobile': registre.effectif('ZENITHMOBILE'),
            'connected_countTontineMobile': registre.effectif('TONTINEMOBILE'),
            'connected_countGlobale': registre.total(),
            'cashier_id': numero,
            'app_id': app_id,
        }, broadcast=True)

    @socketio.on('connect_cashier')
    def connecter(data):
        app_id = data.get('APP_ID')
        numero = data.get('OP_CODEOPERATEUR')
        if not registre.connecter(app_id, numero, request.sid):
            logger.warning("Connexion invalide : APP_ID ou OP_CODEOPERATEUR manquant")
            return
        diffuser(f'Caissière connectée à {app_id}', app_id, str(numero))

    def retirer_le_demandeur():
        identite = registre.retirer(request.sid)
        if identite:
            app_id, numero = identite
            diffuser(f'Caissière déconnectée de {app_id}', app_id, numero)

    # Le contenu du message est ignoré : on ne retire que le socket qui demande.
    @socketio.on('disconnect_cashier')
    def deconnecter(data=None):
        retirer_le_demandeur()

    @socketio.on('disconnect')
    def coupure(*_):
        retirer_le_demandeur()

    @app.route('/api/presence')
    def presence():
        if not secret:
            return jsonify({'message': 'Présence non configurée'}), 503
        fourni = request.headers.get('X-Presence-Secret', '')
        if not hmac.compare_digest(fourni.encode('utf-8'), secret.encode('utf-8')):
            return jsonify({'message': 'Accès refusé'}), 401
        return jsonify({'presences': registre.liste()})
