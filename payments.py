import os
import uuid
import requests
from flask import url_for


class PaymentProvider:
    name = 'base'

    def initiate(self, verbalisation, payment):
        raise NotImplementedError

    def check_status(self, payment):
        raise NotImplementedError


class MockPaymentProvider(PaymentProvider):
    """Fournisseur de paiement simulé (bac à sable) — aucune transaction réelle.
    Actif tant qu'aucun compte marchand (PAYMENT_PROVIDER=cinetpay) n'est configuré."""
    name = 'mock'

    def initiate(self, verbalisation, payment):
        payment.provider_transaction_id = f"MOCK-{uuid.uuid4().hex[:12]}"
        checkout_url = url_for('mock_checkout', payment_id=payment.id, _external=True)
        return {'checkout_url': checkout_url}

    def check_status(self, payment):
        # Le statut est mis à jour directement par la page de simulation.
        return payment.status


class CinetPayProvider(PaymentProvider):
    """Intégration CinetPay (Mobile Money Airtel/Moov + carte bancaire).
    Nécessite les variables d'environnement CINETPAY_API_KEY et CINETPAY_SITE_ID
    (compte marchand CinetPay). Le paiement se fait sur une page hébergée par
    CinetPay — cette application ne manipule jamais de numéro de carte."""
    name = 'cinetpay'
    API_BASE = 'https://api-checkout.cinetpay.com/v2'

    def __init__(self):
        self.api_key = os.environ.get('CINETPAY_API_KEY')
        self.site_id = os.environ.get('CINETPAY_SITE_ID')
        if not self.api_key or not self.site_id:
            raise RuntimeError(
                "CINETPAY_API_KEY / CINETPAY_SITE_ID non configurées : "
                "impossible d'utiliser le fournisseur de paiement CinetPay."
            )

    def initiate(self, verbalisation, payment):
        transaction_id = f"PV{verbalisation.id}-{payment.id}-{uuid.uuid4().hex[:6]}"
        payload = {
            'apikey': self.api_key,
            'site_id': self.site_id,
            'transaction_id': transaction_id,
            'amount': payment.amount,
            'currency': 'XAF',
            'description': f"Amende - PV #{verbalisation.id}",
            'notify_url': url_for('verbalisation_payment_webhook', _external=True),
            'return_url': url_for('verbalisation_payment_return', token=verbalisation.public_token, _external=True),
            'channels': 'ALL',
        }
        response = requests.post(f"{self.API_BASE}/payment", json=payload, timeout=15)
        data = response.json()
        if str(data.get('code')) != '201':
            raise RuntimeError(f"Échec de l'initialisation du paiement CinetPay : {data}")
        payment.provider_transaction_id = transaction_id
        return {'checkout_url': data['data']['payment_url']}

    def check_status(self, payment):
        payload = {
            'apikey': self.api_key,
            'site_id': self.site_id,
            'transaction_id': payment.provider_transaction_id,
        }
        response = requests.post(f"{self.API_BASE}/payment/check", json=payload, timeout=15)
        data = response.json()
        status = (data.get('data') or {}).get('status')
        if status == 'ACCEPTED':
            return 'réussi'
        if status == 'REFUSED':
            return 'échoué'
        return 'en_attente'


def get_payment_provider():
    provider_name = os.environ.get('PAYMENT_PROVIDER', 'mock')
    if provider_name == 'cinetpay':
        return CinetPayProvider()
    return MockPaymentProvider()
