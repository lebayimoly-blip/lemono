import os
from flask import Flask, render_template, request, redirect, url_for, session
from werkzeug.security import check_password_hash, generate_password_hash
from flask_compress import Compress
from datetime import datetime
from werkzeug.utils import secure_filename
from extensions import db
from models import User, Vehicle, Incident

def create_app():
    app = Flask(__name__)
    Compress(app)
    app.secret_key = os.environ.get("FLASK_SECRET_KEY", "fallback_key")

    # Configuration base de données
    raw_uri = os.getenv("DATABASE_URL")
    if raw_uri and raw_uri.startswith("postgres://"):
        raw_uri = raw_uri.replace("postgres://", "postgresql+pg8000://")
    app.config["SQLALCHEMY_DATABASE_URI"] = raw_uri or "sqlite:///app.db"
    app.config["SQLALCHEMY_TRACK_MODIFICATIONS"] = False

    db.init_app(app)

    with app.app_context():
        db.create_all()
        User.create_default_admin()

    return app

# ✅ Cloud Run attend une variable `app` ici
app = create_app()

# Ensuite tu peux ajouter tes routes ici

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

from utils import get_incidents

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
        owner = request.form['owner']
        insurance_expiry = request.form['insurance_expiry']
        first_registration = request.form['first_registration']

        # Ces champs ne sont utilisés que si le véhicule n'existe pas encore
        brand = request.form.get('brand')
        model = request.form.get('model')
        last_maintenance = request.form.get('last_maintenance')

        photo_file = request.files.get('photo')
        photo_filename = None

        if photo_file and photo_file.filename != '':
            photo_filename = f"{plate}_{secure_filename(photo_file.filename)}"
            photo_path = os.path.join('static/uploads', photo_filename)
            photo_file.save(photo_path)

        vehicle = Vehicle.query.filter_by(plate=plate).first()

        if vehicle:
            # 🔒 Ne pas modifier brand ni model
            vehicle.owner = owner
            vehicle.insurance_expiry = insurance_expiry
            vehicle.first_registration = first_registration
            if photo_filename:
                vehicle.photo = photo_filename
            message = "✅ Véhicule mis à jour (marque et modèle inchangés)."
        else:
            new_vehicle = Vehicle(
                plate=plate,
                owner=owner,
                brand=brand,
                model=model,
                insurance_expiry=insurance_expiry,
                first_registration=first_registration,
                last_maintenance=last_maintenance,
                photo=photo_filename
            )
            db.session.add(new_vehicle)
            message = "✅ Véhicule ajouté avec succès."

        db.session.commit()

    return render_template('add_vehicle.html', message=message)



import os

@app.route('/vehicle/<plate>', methods=['GET', 'POST'])
def vehicle_detail(plate):
    if 'admin' not in session:
        return redirect('/')

    vehicle = Vehicle.query.filter_by(plate=plate).first()
    if not vehicle:
        return "Véhicule introuvable", 404

    message = None

    if request.method == 'POST':
        new_date = request.form.get('last_maintenance')
        if new_date:
            vehicle.last_maintenance = new_date
            message = "✅ Date d’entretien mise à jour."

        photo_file = request.files.get('photo')
        if photo_file and photo_file.filename != '':
            photo_filename = f"{plate}_{secure_filename(photo_file.filename)}"
            photo_path = os.path.join('static/uploads', photo_filename)
            photo_file.save(photo_path)
            vehicle.photo = photo_filename
            message = "✅ Photo du véhicule mise à jour."

        db.session.commit()

    incidents = Incident.query.filter_by(vehicle_plate=plate).order_by(Incident.timestamp.desc()).all()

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

from werkzeug.utils import secure_filename

@app.route('/add_incident', methods=['GET', 'POST'])
def add_incident():
    if 'admin' not in session:
        return redirect('/')

    if request.method == 'POST':
        description = request.form.get('description')
        vehicle_plate = request.form.get('plate')
        photo_file = request.files.get('photo')

        # Vérification stricte
        if not description or not vehicle_plate or not photo_file or photo_file.filename == '':
            vehicles = Vehicle.query.all()
            return render_template(
                'add_incident.html',
                error="Tous les champs obligatoires doivent être remplis, y compris la photo.",
                vehicles=vehicles
            )

        # Sauvegarde du fichier
        photo_filename = f"{vehicle_plate}_{secure_filename(photo_file.filename)}"
        photo_path = os.path.join('static/uploads', photo_filename)
        photo_file.save(photo_path)

        incident = Incident(
            description=description,
            photo=photo_filename,
            timestamp=datetime.now().strftime('%Y-%m-%d %H:%M:%S'),
            vehicle_plate=vehicle_plate
        )
        db.session.add(incident)
        db.session.commit()
        return redirect('/admin/incidents')

    vehicles = Vehicle.query.all()
    return render_template('add_incident.html', vehicles=vehicles)


@app.route('/admin/incidents')
def list_incidents():
    if 'admin' not in session:
        return redirect('/')

    incidents = Incident.query.order_by(Incident.timestamp.desc()).all()
    return render_template('list_incidents.html', incidents=incidents)

@app.route('/modify_vehicle')
def modify_vehicle():
    vehicles = Vehicle.query.with_entities(Vehicle.plate, Vehicle.model).all()
    return render_template('modify_vehicle.html', vehicles=vehicles)



@app.route('/select_vehicle', methods=['POST'])
def select_vehicle():
    plate = request.form['plate']
    return redirect(url_for('vehicle_detail_modify', plate=plate))

def get_vehicle_by_plate(plate):
    return Vehicle.query.filter_by(plate=plate).first()


# 🚗 Récupération d’un véhicule
def get_vehicle_by_plate(plate):
    return Vehicle.query.filter_by(plate=plate).first()


# 🛠️ Édition d’un véhicule
@app.route('/edit_vehicle/<plate>', methods=['GET', 'POST'])
def edit_vehicle(plate):
    if request.method == 'POST':
        pass  # à compléter si nécessaire

    vehicle = get_vehicle_by_plate(plate)
    if vehicle:
        return render_template('edit_vehicle.html', vehicle=vehicle)
    else:
        return "Véhicule introuvable", 404


# 🛠️ Modification complète d’un véhicule
@app.route('/vehicle/modify/<plate>', methods=['GET', 'POST'])
def vehicle_detail_modify(plate):
    vehicle = Vehicle.query.filter_by(plate=plate).first()
    if not vehicle:
        return "Véhicule introuvable", 404

    if request.method == 'POST':
        vehicle.owner = request.form['owner']
        vehicle.insurance_expiry = request.form['insurance_expiry']
        vehicle.history = request.form.get('history', '')
        vehicle.brand = request.form['brand']
        vehicle.model = request.form['model']
        vehicle.first_registration = request.form['first_registration']
        vehicle.maintenance_date = request.form.get('maintenance_date')

        photo_file = request.files.get('photo')
        if photo_file and photo_file.filename:
            photo_filename = secure_filename(photo_file.filename)
            photo_path = os.path.join('static/uploads', photo_filename)
            photo_file.save(photo_path)
            vehicle.photo = photo_filename

        db.session.commit()

    return render_template('vehicle_detail_modify.html', vehicle=vehicle)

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

@app.route('/incident/<int:id>')
def incident_detail(id):
    if 'admin' not in session and session.get('role') != 'agent':
        return redirect('/')

    incident = Incident.query.get(id)
    return render_template('incident_detail.html', incident=incident)

from flask import request, render_template, url_for
from datetime import datetime
from werkzeug.utils import secure_filename
import os
from models import Incident, Vehicle
from extensions import db

@app.route('/declaration-vol', methods=['GET', 'POST'])
def declaration_vol():
    if request.method == 'POST':
        immatriculation = request.form['immatriculation']
        marque_modele = request.form['marque_modele']
        couleur = request.form['couleur']
        circonstances = request.form['circonstances']
        numero_serie = request.form['numero_serie']
        date = datetime.now().strftime('%d/%m/%Y')

        # Récupération et sauvegarde de la photo
        photo = request.files.get('photo1')
        if not photo or photo.filename == '':
            return "Photo manquante", 400

        filename = secure_filename(photo.filename)
        photo_path = os.path.join('static/uploads', filename)
        photo.save(photo_path)

        # Générer une URL accessible pour l'image
        photo1_url = url_for('static', filename=f'uploads/{filename}', _external=True)

        # ✅ Enregistrement dans la base de données
        incident = Incident(
            vehicle_plate=immatriculation,
            description=f"Déclaration de vol : {circonstances}",
            photo=filename,
            timestamp=datetime.utcnow().isoformat(),
            type='vol'
        )
        db.session.add(incident)
        db.session.commit()

        # Données pour le document
        data = {
            'immatriculation': immatriculation,
            'marque_modele': marque_modele,
            'couleur': couleur,
            'circonstances': circonstances,
            'numero_serie': numero_serie,
            'date': date
        }

        return render_template('document_vol.html', data=data, photo1_url=photo1_url)

    # Méthode GET : afficher le formulaire avec la liste des véhicules
    vehicles = Vehicle.query.all()
    return render_template('declaration_vol.html', vehicles=vehicles)

from flask import request, render_template, url_for, make_response
import pdfkit

@app.route('/generate-pdf', methods=['POST'])
def generate_pdf():
    try:
        # Récupération des données du formulaire
        data = request.form.to_dict()
        photo_url = request.form.get('photo1')

        # Vérification de l'URL de la photo
        if not photo_url or not photo_url.startswith('http'):
            # Générer une URL absolue vers une image par défaut
            photo_url = url_for('static', filename='uploads/default.jpg', _external=True)

        # Générer le HTML à convertir en PDF
        html = render_template('document_vol.html', data=data, photo1_url=photo_url)

        # Configuration de wkhtmltopdf (chemin absolu requis sous Windows)
        config = pdfkit.configuration(
            wkhtmltopdf=r'C:\Program Files\wkhtmltopdf\bin\wkhtmltopdf.exe'
        )
        options = {
            'enable-local-file-access': None,
            'encoding': 'UTF-8'
        }

        # Génération du PDF en mémoire
        pdf = pdfkit.from_string(html, False, configuration=config, options=options)

        # Préparer la réponse HTTP avec le PDF
        response = make_response(pdf)
        response.headers['Content-Type'] = 'application/pdf'
        response.headers['Content-Disposition'] = 'attachment; filename=declaration_vol.pdf'
        return response

    except Exception as e:
        print(f"Erreur PDF : {e}")
        return f"Erreur interne : {e}", 500

# 🚀 Démarrage de l'application
if __name__ == '__main__':
    print("🚀 Application Flask en cours de démarrage...")
    port = int(os.environ.get('PORT', 8080))
    app.run(host='0.0.0.0', port=port)