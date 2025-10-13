import os
from flask import Flask, render_template, request, redirect, url_for, session
from werkzeug.security import check_password_hash, generate_password_hash
from werkzeug.utils import secure_filename
from datetime import datetime
import pandas as pd

from extensions import db
from models import User, Vehicle, Incident
from db import get_db_connection  # pour les routes /db-test et /

# Initialisation de Flask
app = Flask(__name__)
app.secret_key = os.environ.get("FLASK_SECRET_KEY", "fallback_key")

# Configuration base de données
raw_uri = os.getenv("DATABASE_URL")
if raw_uri and raw_uri.startswith("postgres://"):
    raw_uri = raw_uri.replace("postgres://", "postgresql+pg8000://")
app.config["SQLALCHEMY_DATABASE_URI"] = raw_uri or "sqlite:///app.db"
app.config["SQLALCHEMY_TRACK_MODIFICATIONS"] = False
db.init_app(app)

# Crée le dossier d’upload si nécessaire
os.makedirs('static/uploads', exist_ok=True)

# Initialisation des tables
with app.app_context():
    db.create_all()
    User.create_default_admin()

# ROUTES

@app.route('/')
def home():
    return redirect('/login')

@app.route('/login', methods=['GET', 'POST'])
def login():
    error = None
    if request.method == 'POST':
        username = request.form.get('username')
        password = request.form.get('password')
        user = User.query.filter_by(username=username).first()
        if user and check_password_hash(user.password, password):
            session['admin'] = user.username
            session['role'] = user.role
            return redirect('/search' if user.role == 'agent' else '/dashboard')
        error = "Identifiants incorrects"
    return render_template('login.html', error=error)

@app.route('/logout')
def logout():
    session.clear()
    return redirect('/')

@app.route('/dashboard')
def dashboard():
    if 'admin' not in session:
        return redirect('/')
    return render_template('dashboard.html', admin=session['admin'], role=session['role'])

@app.route('/add_vehicle', methods=['GET', 'POST'])
def add_or_edit_vehicle():
    if 'admin' not in session:
        return redirect('/')
    message = None
    if request.method == 'POST':
        plate = request.form['plate']
        vehicle = Vehicle.query.filter_by(plate=plate).first()
        photo_file = request.files.get('photo')
        photo_filename = None
        if photo_file and photo_file.filename:
            photo_filename = f"{plate}_{secure_filename(photo_file.filename)}"
            photo_file.save(os.path.join('static/uploads', photo_filename))
        if vehicle:
            vehicle.owner = request.form['owner']
            vehicle.brand = request.form['brand']
            vehicle.model = request.form['model']
            vehicle.insurance_expiry = request.form['insurance_expiry']
            vehicle.first_registration = request.form['first_registration']
            vehicle.last_maintenance = request.form['last_maintenance']
            vehicle.photo = photo_filename
            message = "✅ Véhicule mis à jour avec succès."
        else:
            new_vehicle = Vehicle(
                plate=plate,
                owner=request.form['owner'],
                brand=request.form['brand'],
                model=request.form['model'],
                insurance_expiry=request.form['insurance_expiry'],
                first_registration=request.form['first_registration'],
                last_maintenance=request.form['last_maintenance'],
                photo=photo_filename
            )
            db.session.add(new_vehicle)
            message = "✅ Véhicule ajouté avec succès."
        db.session.commit()
    return render_template('add_vehicle.html', message=message)

@app.route('/vehicle/<plate>', methods=['GET', 'POST'])
def vehicle_detail(plate):
    if 'admin' not in session:
        return redirect('/')
    vehicle = Vehicle.query.filter_by(plate=plate).first()
    if not vehicle:
        return "Véhicule introuvable", 404
    message = None
    if request.method == 'POST':
        vehicle.last_maintenance = request.form.get('last_maintenance')
        photo_file = request.files.get('photo')
        if photo_file and photo_file.filename:
            photo_filename = f"{plate}_{secure_filename(photo_file.filename)}"
            photo_file.save(os.path.join('static/uploads', photo_filename))
            vehicle.photo = photo_filename
        db.session.commit()
        message = "✅ Modifications enregistrées."
    incidents = Incident.query.filter_by(vehicle_plate=plate).all()
    return render_template('vehicle_detail.html', vehicle=vehicle, incidents=incidents, message=message)

@app.route('/import_excel', methods=['GET', 'POST'])
def import_excel():
    if session.get('admin') != "lebayi moly":
        return redirect('/')
    message, duplicates, format_errors = None, [], []
    expected_columns = ['plate', 'owner', 'insurance_expiry', 'history', 'brand', 'model', 'first_registration']
    if request.method == 'POST':
        file = request.files['excel_file']
        if file and file.filename.endswith('.xlsx'):
            try:
                df = pd.read_excel(file)
                missing = [col for col in expected_columns if col not in df.columns]
                if missing:
                    return render_template('import_excel.html', message=f"⚠️ Colonnes manquantes : {', '.join(missing)}")
                for col in ['insurance_expiry', 'first_registration']:
                    if not pd.to_datetime(df[col], errors='coerce').notna().all():
                        format_errors.append(f"⚠️ Dates invalides dans '{col}'")
                existing_plates = [v.plate for v in Vehicle.query.all()]
                for _, row in df.iterrows():
                    if row['plate'] in existing_plates:
                        duplicates.append(row['plate'])
                    else:
                        db.session.add(Vehicle(**row))
                db.session.commit()
                message = "✅ Importation réussie." if not duplicates else f"⚠️ Partielle : {', '.join(duplicates)}"
            except Exception as e:
                message = f"⚠️ Erreur : {str(e)}"
        else:
            message = "⚠️ Format non supporté (.xlsx requis)"
    return render_template('import_excel.html', message=message, format_errors=format_errors, duplicates=duplicates)

@app.route('/admin/stats')
def admin_stats():
    if 'admin' not in session:
        return redirect('/')
    total_vehicles = Vehicle.query.count()
    return render_template('stats.html', total_vehicles=total_vehicles)

@app.route('/search', methods=['GET', 'POST'])
def search():
    if 'admin' not in session:
        return redirect('/')
    result = None
    if request.method == 'POST':
        plate = request.form.get('plate', '').strip().lower()
        result = Vehicle.query.filter(db.func.lower(Vehicle.plate) == plate).first()
    return render_template('search.html', result=result)

@app.route('/admin/add_user', methods=['GET', 'POST'])
def add_user():
    if session.get('role') != 'admin':
        return "⛔ Accès réservé aux administrateurs"
    message = None
    if request.method == 'POST':
        username = request.form.get('username')
        if User.query.filter_by(username=username).first():
            message = "⚠️ Nom d'utilisateur déjà existant."
        else:
            new_user = User(
                username=username,
                password=generate_password_hash(request.form.get('password')),
                role=request.form.get('role'),
                email=f"{username}@example.com"
            )
            db.session.add(new_user)
            db.session.commit()
            message = "✅ Utilisateur ajouté avec succès."
    return render_template('add_user.html', message=message)

@app.route('/admin/users', methods=['GET', 'POST'])
def manage_users():
    if session.get('admin') != 'lebayi moly':
        return redirect('/')
    if request.method == 'POST':
        user_id = request.form.get('user_id')
        user = User.query.get(user_id) if user_id else User()
        user.username = request.form['username']
        user.email = request.form['email']
        user.role = request.form['role']
        if request.form['password']:
            user.password = generate_password_hash(request.form['password'])
        db.session.add(user)
        db.session.commit()
    users = User.query.all()
    return render_template('manage_users.html', users=users)

@app.route('/admin/users/delete/<int:user_id>')
def delete_user(user_id):
    if session.get('admin') != 'lebayi moly':
        return redirect('/')
    user = User.query.get(user_id)
    if user:
        db.session.delete(user)
        db.session.commit()
    return redirect('/admin/users')

@app.route('/add_incident', methods=['GET', 'POST'])
def add_incident():
    if 'admin' not in session:
        return redirect('/')

    if request.method == 'POST':
        description = request.form.get('description')
        photo = request.form.get('photo')  # à gérer si tu veux uploader
        vehicle_plate = request.form.get('vehicle_plate')

        if not description or not vehicle_plate:
            return render_template('add_incident.html', error="Tous les champs obligatoires doivent être remplis.")

        incident = Incident(
            description=description,
            photo=photo,
            timestamp=datetime.now().strftime('%Y-%m-%d %H:%M:%S'),
            vehicle_plate=vehicle_plate
        )
        db.session.add(incident)
        db.session.commit()
        return redirect('/admin/incidents')

    return render_template('add_incident.html')

@app.route('/admin/incidents')
def list_incidents():
    if 'admin' not in session:
        return redirect('/')
    incidents = Incident.query.order_by(Incident.timestamp.desc()).all()
    return render_template('list_incidents.html', incidents=incidents)

@app.route('/init-db')
def init_db():
    db.create_all()
    User.create_default_admin()
    return "✅ Base PostgreSQL initialisée avec succès !"

@app.route('/reset-lebayi')
def reset_lebayi():
    user = User.query.filter_by(username='lebayi moly').first()
    if user:
        user.password = generate_password_hash('Google99.')
        db.session.commit()
        return "✅ Mot de passe réinitialisé pour 'lebayi moly'"
    else:
        return "❌ Utilisateur introuvable"

@app.route('/db-test')
def db_test():
    conn = get_db_connection()
    if conn:
        return "✅ Connexion réussie à la base PostgreSQL"
    else:
        return "❌ Connexion échouée — vérifie les variables d'environnement"

@app.route('/db-version')
def db_version():
    conn = get_db_connection()
    if conn:
        try:
            cursor = conn.cursor()
            cursor.execute("SELECT version();")
            version = cursor.fetchone()[0]
            cursor.close()
            return f"✅ PostgreSQL version : {version}"
        except Exception as e:
            return f"❌ Erreur lors de la requête : {e}"
        finally:
            conn.close()
    else:
        return "❌ Impossible de se connecter à la base"

# 🚀 Démarrage de l'application
if __name__ == '__main__':
    print("🚀 Application Flask en cours de démarrage...")
    port = int(os.environ.get('PORT', 8080))
    app.run(host='0.0.0.0', port=port)