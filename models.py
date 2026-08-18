import uuid
from extensions import db
from werkzeug.security import generate_password_hash

# 🧑 Utilisateur
class User(db.Model):
    id = db.Column(db.Integer, primary_key=True)
    username = db.Column(db.String(80), unique=True, nullable=False)
    email = db.Column(db.String(120), unique=True, nullable=False)
    role = db.Column(db.String(20), nullable=False)
    password = db.Column(db.String(128), nullable=False)

    @staticmethod
    def create_default_admin():
        if not User.query.filter_by(username='admin').first():
            admin = User(
                username='admin',
                email='admin@example.com',
                role='admin',
                password=generate_password_hash('admin123')
            )
            db.session.add(admin)
            db.session.commit()


# 🚗 Véhicule
class Vehicle(db.Model):
    plate = db.Column(db.String, primary_key=True)
    owner = db.Column(db.String, nullable=False)
    brand = db.Column(db.String, nullable=True)
    model = db.Column(db.String, nullable=True)
    insurance_expiry = db.Column(db.String, nullable=True)
    first_registration = db.Column(db.String, nullable=True)
    last_maintenance = db.Column(db.String, nullable=True)
    maintenance_date = db.Column(db.String, nullable=True)
    history = db.Column(db.Text, nullable=True)
    photo = db.Column(db.String, nullable=True)


# ⚠️ Incident
class Incident(db.Model):
    id = db.Column(db.Integer, primary_key=True)
    description = db.Column(db.Text, nullable=False)
    photo = db.Column(db.String, nullable=True)
    timestamp = db.Column(db.String, nullable=False)
    vehicle_plate = db.Column(db.String, db.ForeignKey('vehicle.plate'), nullable=False)
    type = db.Column(db.String(50), nullable=False, default='général')  # ✅ Champ ajouté
    status = db.Column(db.String(20), nullable=False, default='ouvert')  # ouvert / résolu
    created_by = db.Column(db.String(80), nullable=True)  # agent ayant saisi l'incident

    vehicle = db.relationship('Vehicle', backref=db.backref('incidents', cascade='all, delete'))

class Message(db.Model):
    __tablename__ = 'messages'
    id = db.Column(db.Integer, primary_key=True, index=True)  # index sur id
    username = db.Column(db.String(50), nullable=False, index=True)  # index sur username
    content = db.Column(db.Text, nullable=False)
    timestamp = db.Column(db.String, nullable=False, index=True)  # index sur timestamp


# 📋 Barème des infractions — géré par l'admin, aucun montant présumé au départ
class InfractionType(db.Model):
    __tablename__ = 'infraction_type'
    id = db.Column(db.Integer, primary_key=True)
    code = db.Column(db.String(20), unique=True, nullable=True)
    label = db.Column(db.String(200), nullable=False)
    amount = db.Column(db.Integer, nullable=False)  # montant en FCFA
    description = db.Column(db.Text, nullable=True)
    active = db.Column(db.Boolean, nullable=False, default=True)


# 🚓 Procès-verbal (verbalisation)
class Verbalisation(db.Model):
    __tablename__ = 'verbalisation'
    id = db.Column(db.Integer, primary_key=True)
    # Jeton opaque utilisé pour le lien de paiement public (jamais l'id auto-incrémenté,
    # pour ne pas permettre l'énumération des PV d'autres personnes).
    public_token = db.Column(db.String(32), unique=True, nullable=False, index=True, default=lambda: uuid.uuid4().hex)
    vehicle_plate = db.Column(db.String, db.ForeignKey('vehicle.plate'), nullable=True)
    plate_input = db.Column(db.String, nullable=False)  # saisie brute même si véhicule non enregistré
    driver_name = db.Column(db.String(120), nullable=True)
    driver_id_number = db.Column(db.String(50), nullable=True)
    infraction_type_id = db.Column(db.Integer, db.ForeignKey('infraction_type.id'), nullable=False)
    amount = db.Column(db.Integer, nullable=False)  # montant figé au moment de l'émission
    location = db.Column(db.String(200), nullable=True)
    notes = db.Column(db.Text, nullable=True)
    agent_username = db.Column(db.String(80), nullable=True)
    status = db.Column(db.String(20), nullable=False, default='impayée')  # impayée / payée / annulée
    timestamp = db.Column(db.String, nullable=False)
    paid_at = db.Column(db.String, nullable=True)

    vehicle = db.relationship('Vehicle')
    infraction_type = db.relationship('InfractionType')


# 💳 Tentative de paiement (une verbalisation peut avoir plusieurs tentatives)
class Payment(db.Model):
    __tablename__ = 'payment'
    id = db.Column(db.Integer, primary_key=True)
    verbalisation_id = db.Column(db.Integer, db.ForeignKey('verbalisation.id'), nullable=False)
    provider = db.Column(db.String(30), nullable=False)  # 'mock' / 'cinetpay'
    method = db.Column(db.String(30), nullable=True)  # 'mobile_money' / 'carte'
    provider_transaction_id = db.Column(db.String(100), nullable=True, index=True)
    amount = db.Column(db.Integer, nullable=False)
    status = db.Column(db.String(20), nullable=False, default='en_attente')  # en_attente / réussi / échoué
    created_at = db.Column(db.String, nullable=False)
    updated_at = db.Column(db.String, nullable=True)

    verbalisation = db.relationship('Verbalisation', backref=db.backref('payments', cascade='all, delete', order_by='Payment.id'))


