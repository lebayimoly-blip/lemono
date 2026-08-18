from flask import render_template, request, redirect, url_for, session, make_response
from werkzeug.security import check_password_hash, generate_password_hash
from werkzeug.utils import secure_filename
from datetime import datetime
import os
import pdfkit
import pandas as pd

from extensions import db
from models import User, Vehicle, Incident, Verbalisation
from utils import vehicle_alerts, insurance_status, is_stolen
from auth import login_required, admin_required


def register_routes(app):

    app.jinja_env.globals['vehicle_alerts'] = vehicle_alerts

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
    @login_required
    def dashboard():
        vehicles = Vehicle.query.all()
        stats = {
            'total_vehicles': len(vehicles),
            'stolen_count': sum(1 for v in vehicles if is_stolen(v)),
            'unpaid_fines': Verbalisation.query.filter_by(status='impayée').count(),
        }
        return render_template('dashboard.html', admin=session['admin'], role=session['role'], stats=stats)

    @app.route('/add_vehicle', methods=['GET', 'POST'])
    @login_required
    def add_or_edit_vehicle():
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
                safe_plate = secure_filename(plate)
                photo_filename = f"{safe_plate}_{secure_filename(photo_file.filename)}"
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

    @app.route('/vehicle/<plate>', methods=['GET', 'POST'])
    @login_required
    def vehicle_detail(plate):
        vehicle = Vehicle.query.filter_by(plate=plate).first()
        if not vehicle:
            return "Véhicule introuvable", 404

        message = None
        safe_plate = secure_filename(plate)

        if request.method == 'POST':
            description = request.form.get('description')

            if description:
                # Formulaire "Ajouter un incident" (utilisé par les agents)
                photo_file = request.files.get('photo')
                incident_photo_filename = None
                if photo_file and photo_file.filename != '':
                    incident_photo_filename = f"{safe_plate}_{secure_filename(photo_file.filename)}"
                    photo_file.save(os.path.join('static/uploads', incident_photo_filename))

                incident = Incident(
                    description=description,
                    photo=incident_photo_filename,
                    timestamp=datetime.now().strftime('%Y-%m-%d %H:%M:%S'),
                    vehicle_plate=plate,
                    created_by=session.get('admin'),
                )
                db.session.add(incident)
                message = "✅ Incident ajouté."
            else:
                new_date = request.form.get('last_maintenance')
                if new_date:
                    vehicle.last_maintenance = new_date
                    message = "✅ Date d’entretien mise à jour."

                photo_file = request.files.get('photo')
                if photo_file and photo_file.filename != '':
                    photo_filename = f"{safe_plate}_{secure_filename(photo_file.filename)}"
                    photo_path = os.path.join('static/uploads', photo_filename)
                    photo_file.save(photo_path)
                    vehicle.photo = photo_filename
                    message = "✅ Photo du véhicule mise à jour."

            db.session.commit()

        incidents = Incident.query.filter_by(vehicle_plate=plate).order_by(Incident.timestamp.desc()).all()
        alerts = vehicle_alerts(vehicle)

        return render_template('vehicle_detail.html', vehicle=vehicle, incidents=incidents, message=message, alerts=alerts)

    @app.route('/import_excel', methods=['GET', 'POST'])
    @admin_required
    def import_excel():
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
    @login_required
    def admin_stats():
        # Récupérer les dates depuis le formulaire GET
        start_date = request.args.get('start_date')
        end_date = request.args.get('end_date')

        query = Incident.query

        if start_date and end_date:
            # Filtrer par période
            query = query.filter(
                Incident.timestamp >= start_date,
                Incident.timestamp <= end_date
            )

        total_incidents = query.count()

        # Stats fixes
        vehicles = Vehicle.query.all()
        total_vehicles = len(vehicles)
        total_users = User.query.count()
        total_admins = User.query.filter_by(role='admin').count()
        total_agents = User.query.filter_by(role='agent').count()
        expired_insurance = sum(1 for v in vehicles if insurance_status(v) == 'expired')
        expiring_soon = sum(1 for v in vehicles if insurance_status(v) == 'expiring_soon')
        stolen_count = sum(1 for v in vehicles if is_stolen(v))

        return render_template(
            'admin_stats.html',
            total_vehicles=total_vehicles,
            total_incidents=total_incidents,
            total_users=total_users,
            total_admins=total_admins,
            total_agents=total_agents,
            start_date=start_date,
            end_date=end_date,
            expired_insurance=expired_insurance,
            expiring_soon=expiring_soon,
            stolen_count=stolen_count,
        )

    @app.route('/vehicles')
    @login_required
    def list_vehicles():
        vehicles = Vehicle.query.order_by(Vehicle.plate).all()
        return render_template('list_vehicles.html', vehicles=vehicles)

    @app.route('/search', methods=['GET', 'POST'])
    @login_required
    def search():
        result = None
        results = []
        searched = False

        if request.method == 'POST':
            searched = True
            plate_query = (request.form.get('plate') or '').strip().upper()
            owner_query = (request.form.get('owner') or '').strip()

            if plate_query and not owner_query:
                result = Vehicle.query.filter(db.func.upper(Vehicle.plate) == plate_query).first()
                if not result:
                    results = Vehicle.query.filter(db.func.upper(Vehicle.plate).like(f"%{plate_query}%")).all()
            elif plate_query or owner_query:
                q = Vehicle.query
                if plate_query:
                    q = q.filter(db.func.upper(Vehicle.plate).like(f"%{plate_query}%"))
                if owner_query:
                    q = q.filter(db.func.lower(Vehicle.owner).like(f"%{owner_query.lower()}%"))
                results = q.all()

        return render_template('search.html', result=result, results=results, searched=searched)

    @app.route('/admin/add_user', methods=['GET', 'POST'])
    @admin_required
    def add_user():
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
    @admin_required
    def manage_users():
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
    @admin_required
    def delete_user(user_id):
        user = User.query.get(user_id)
        if user:
            db.session.delete(user)
            db.session.commit()
        return redirect('/admin/users')

    @app.route('/add_incident', methods=['GET', 'POST'])
    @login_required
    def add_incident():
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
            photo_filename = f"{secure_filename(vehicle_plate)}_{secure_filename(photo_file.filename)}"
            photo_path = os.path.join('static/uploads', photo_filename)
            photo_file.save(photo_path)

            incident = Incident(
                description=description,
                photo=photo_filename,
                timestamp=datetime.now().strftime('%Y-%m-%d %H:%M:%S'),
                vehicle_plate=vehicle_plate,
                created_by=session.get('admin'),
            )
            db.session.add(incident)
            db.session.commit()
            return redirect('/admin/incidents')

        vehicles = Vehicle.query.all()
        return render_template('add_incident.html', vehicles=vehicles)

    @app.route('/admin/incidents')
    @login_required
    def list_incidents():
        incidents = Incident.query.order_by(Incident.timestamp.desc()).all()
        return render_template('list_incidents.html', incidents=incidents)

    @app.route('/modify_vehicle')
    @login_required
    def modify_vehicle():
        vehicles = Vehicle.query.with_entities(Vehicle.plate, Vehicle.model).all()
        return render_template('modify_vehicle.html', vehicles=vehicles)

    @app.route('/select_vehicle', methods=['POST'])
    @login_required
    def select_vehicle():
        plate = request.form['plate']
        return redirect(url_for('vehicle_detail_modify', plate=plate))

    @app.route('/vehicle/modify/<plate>', methods=['GET', 'POST'])
    @login_required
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
                photo_filename = f"{secure_filename(plate)}_{secure_filename(photo_file.filename)}"
                photo_path = os.path.join('static/uploads', photo_filename)
                photo_file.save(photo_path)
                vehicle.photo = photo_filename

            db.session.commit()

        return render_template('vehicle_detail_modify.html', vehicle=vehicle)

    @app.route('/init-db')
    @admin_required
    def init_db():
        db.create_all()
        User.create_default_admin()
        return "✅ Base initialisée avec succès !"

    @app.route('/incident/<int:id>')
    @login_required
    def incident_detail(id):
        incident = Incident.query.get(id)
        return render_template('incident_detail.html', incident=incident)

    @app.route('/declaration-vol', methods=['GET', 'POST'])
    @login_required
    def declaration_vol():
        if request.method == 'POST':
            immatriculation = request.form['immatriculation'].strip().upper()
            marque_modele = request.form['marque_modele']
            couleur = request.form['couleur']
            circonstances = request.form['circonstances']
            numero_serie = request.form['numero_serie']
            date = datetime.now().strftime('%d/%m/%Y')

            matched_vehicle = Vehicle.query.filter(db.func.upper(Vehicle.plate) == immatriculation).first()
            if not matched_vehicle:
                vehicles = Vehicle.query.all()
                return render_template(
                    'declaration_vol.html',
                    vehicles=vehicles,
                    error=f"⚠️ Aucun véhicule enregistré avec la plaque {immatriculation}.",
                )
            # Utiliser la casse exacte stockée en base (contrainte de clé étrangère)
            immatriculation = matched_vehicle.plate

            # Récupération et sauvegarde de la photo
            photo = request.files.get('photo1')
            if not photo or photo.filename == '':
                return "Photo manquante", 400

            filename = f"{secure_filename(immatriculation)}_{secure_filename(photo.filename)}"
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
                type='vol',
                created_by=session.get('admin'),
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

    @app.route('/generate-pdf', methods=['POST'])
    @login_required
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

            # Configuration de wkhtmltopdf : chemin explicite en local (Windows) via variable
            # d'environnement, sinon résolution automatique via le PATH système (Linux/Cloud Run).
            wkhtmltopdf_path = os.environ.get('WKHTMLTOPDF_PATH')
            config = pdfkit.configuration(wkhtmltopdf=wkhtmltopdf_path) if wkhtmltopdf_path else pdfkit.configuration()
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
