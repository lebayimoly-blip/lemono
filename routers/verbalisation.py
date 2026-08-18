import os
from datetime import datetime
from flask import render_template, request, redirect, url_for, session, make_response
from extensions import db
from models import InfractionType, Verbalisation, Payment, Vehicle
from auth import login_required, admin_required
from payments import get_payment_provider


def _now():
    return datetime.now().strftime('%Y-%m-%d %H:%M:%S')


def register_verbalisation_routes(app):

    # ───────────────────────── Barème des infractions (admin) ─────────────────────────

    @app.route('/infractions/types', methods=['GET', 'POST'])
    @admin_required
    def infraction_types():
        message = None
        if request.method == 'POST':
            type_id = request.form.get('type_id')
            label = request.form.get('label', '').strip()
            amount_raw = request.form.get('amount', '').strip()
            code = request.form.get('code', '').strip() or None
            description = request.form.get('description', '').strip() or None

            if not label or not amount_raw.isdigit():
                message = "⚠️ Libellé et montant (en FCFA, nombre entier) sont obligatoires."
            else:
                it = InfractionType.query.get(type_id) if type_id else InfractionType()
                it.label = label
                it.amount = int(amount_raw)
                it.code = code
                it.description = description
                it.active = bool(request.form.get('active'))
                db.session.add(it)
                db.session.commit()
                message = "✅ Type d'infraction enregistré."

        types = InfractionType.query.order_by(InfractionType.label).all()
        return render_template('infraction_types.html', types=types, message=message)

    @app.route('/infractions/types/delete/<int:type_id>')
    @admin_required
    def delete_infraction_type(type_id):
        it = InfractionType.query.get(type_id)
        if it:
            db.session.delete(it)
            db.session.commit()
        return redirect('/infractions/types')

    # ───────────────────────── Émission d'un PV (agent / admin) ─────────────────────────

    @app.route('/verbalisation/new', methods=['GET', 'POST'])
    @login_required
    def new_verbalisation():
        types = InfractionType.query.filter_by(active=True).order_by(InfractionType.label).all()
        error = None

        if request.method == 'POST':
            plate_input = request.form.get('plate', '').strip().upper()
            driver_name = request.form.get('driver_name', '').strip() or None
            driver_id_number = request.form.get('driver_id_number', '').strip() or None
            infraction_type_id = request.form.get('infraction_type_id')
            location = request.form.get('location', '').strip() or None
            notes = request.form.get('notes', '').strip() or None

            infraction_type = InfractionType.query.get(infraction_type_id) if infraction_type_id else None
            if not plate_input or not infraction_type:
                error = "⚠️ La plaque et le type d'infraction sont obligatoires."
            else:
                vehicle = Vehicle.query.filter(db.func.upper(Vehicle.plate) == plate_input).first()
                v = Verbalisation(
                    vehicle_plate=vehicle.plate if vehicle else None,
                    plate_input=plate_input,
                    driver_name=driver_name,
                    driver_id_number=driver_id_number,
                    infraction_type_id=infraction_type.id,
                    amount=infraction_type.amount,
                    location=location,
                    notes=notes,
                    agent_username=session.get('admin'),
                    timestamp=_now(),
                )
                db.session.add(v)
                db.session.commit()
                return redirect(url_for('verbalisation_detail', id=v.id))

        return render_template('add_verbalisation.html', types=types, error=error)

    @app.route('/verbalisation/<int:id>')
    @login_required
    def verbalisation_detail(id):
        v = Verbalisation.query.get(id)
        if not v:
            return "PV introuvable", 404
        payment_url = url_for('pay_verbalisation', token=v.public_token, _external=True)
        return render_template('verbalisation_detail.html', v=v, payment_url=payment_url)

    @app.route('/verbalisation')
    @login_required
    def list_verbalisations():
        status_filter = request.args.get('status')
        q = Verbalisation.query
        if status_filter:
            q = q.filter_by(status=status_filter)
        verbalisations = q.order_by(Verbalisation.timestamp.desc()).all()
        return render_template('list_verbalisations.html', verbalisations=verbalisations, status_filter=status_filter)

    # ───────────────────────── Page publique de paiement (sans connexion) ─────────────────────────
    # Accès via un jeton opaque (public_token), jamais via l'id auto-incrémenté.

    @app.route('/pv/<token>')
    def pay_verbalisation(token):
        v = Verbalisation.query.filter_by(public_token=token).first()
        if not v:
            return "PV introuvable", 404
        return render_template('verbalisation_pay.html', v=v)

    @app.route('/pv/<token>/initier', methods=['POST'])
    def initiate_payment(token):
        v = Verbalisation.query.filter_by(public_token=token).first()
        if not v:
            return "PV introuvable", 404
        if v.status == 'payée':
            return redirect(url_for('pay_verbalisation', token=token))

        provider = get_payment_provider()
        payment = Payment(
            verbalisation_id=v.id,
            provider=provider.name,
            amount=v.amount,
            status='en_attente',
            created_at=_now(),
        )
        db.session.add(payment)
        db.session.flush()  # obtenir payment.id avant l'appel au fournisseur

        try:
            result = provider.initiate(v, payment)
        except Exception as e:
            payment.status = 'échoué'
            db.session.commit()
            return render_template('verbalisation_pay.html', v=v, error=f"Erreur d'initialisation du paiement : {e}")

        db.session.commit()
        return redirect(result['checkout_url'])

    # ───────────────────────── Simulateur de paiement (mode bac à sable uniquement) ─────────────────────────

    @app.route('/verbalisation/mock-checkout/<int:payment_id>', methods=['GET', 'POST'])
    def mock_checkout(payment_id):
        if get_payment_provider().name != 'mock':
            return "Simulateur désactivé (fournisseur de paiement réel configuré).", 403

        payment = Payment.query.get(payment_id)
        if not payment:
            return "Paiement introuvable", 404
        v = payment.verbalisation

        if request.method == 'POST':
            outcome = request.form.get('outcome')
            method = request.form.get('method')
            payment.method = method
            payment.updated_at = _now()
            if outcome == 'success':
                payment.status = 'réussi'
                v.status = 'payée'
                v.paid_at = payment.updated_at
            else:
                payment.status = 'échoué'
            db.session.commit()
            return redirect(url_for('pay_verbalisation', token=v.public_token))

        return render_template('mock_checkout.html', payment=payment, v=v)

    # ───────────────────────── Retour navigateur après paiement (fournisseur réel) ─────────────────────────

    @app.route('/pv/<token>/retour')
    def verbalisation_payment_return(token):
        v = Verbalisation.query.filter_by(public_token=token).first()
        if not v:
            return "PV introuvable", 404
        _sync_last_payment_status(v)
        return redirect(url_for('pay_verbalisation', token=token))

    # ───────────────────────── Webhook serveur-à-serveur (notify_url du fournisseur) ─────────────────────────

    @app.route('/verbalisation/payment/webhook', methods=['POST'])
    def verbalisation_payment_webhook():
        transaction_id = request.form.get('cpm_trans_id') or request.form.get('transaction_id')
        payment = Payment.query.filter_by(provider_transaction_id=transaction_id).first() if transaction_id else None
        if payment:
            _sync_last_payment_status(payment.verbalisation, payment=payment)
        return '', 200

    def _sync_last_payment_status(v, payment=None):
        payment = payment or (v.payments[-1] if v.payments else None)
        provider = get_payment_provider()
        # La confirmation d'un paiement réel se fait TOUJOURS via un appel serveur-à-serveur
        # au fournisseur (jamais en se fiant au seul retour navigateur ou au corps du webhook),
        # pour éviter qu'un paiement soit falsifié côté client.
        if not payment or payment.status == 'réussi' or provider.name == 'mock':
            return
        status = provider.check_status(payment)
        payment.status = status
        payment.updated_at = _now()
        if status == 'réussi':
            v.status = 'payée'
            v.paid_at = payment.updated_at
        db.session.commit()

    # ───────────────────────── Reçu PDF (une fois payé) ─────────────────────────

    @app.route('/pv/<token>/recu')
    def verbalisation_receipt(token):
        v = Verbalisation.query.filter_by(public_token=token).first()
        if not v or v.status != 'payée':
            return "Reçu indisponible : ce PV n'est pas (encore) payé.", 404

        import pdfkit
        html = render_template('verbalisation_receipt.html', v=v)
        wkhtmltopdf_path = os.environ.get('WKHTMLTOPDF_PATH')
        config = pdfkit.configuration(wkhtmltopdf=wkhtmltopdf_path) if wkhtmltopdf_path else pdfkit.configuration()
        pdf = pdfkit.from_string(html, False, configuration=config, options={'encoding': 'UTF-8'})
        response = make_response(pdf)
        response.headers['Content-Type'] = 'application/pdf'
        response.headers['Content-Disposition'] = f'attachment; filename=recu_PV_{v.id}.pdf'
        return response
