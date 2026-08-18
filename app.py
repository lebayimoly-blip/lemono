import os
from flask import Flask
from flask_compress import Compress
from extensions import db
from models import User
from flask_socketio import SocketIO
from migrations import run_lightweight_migrations

socketio = SocketIO()

def create_app():
    app = Flask(__name__)
    Compress(app)
    app.secret_key = os.environ.get("FLASK_SECRET_KEY", "fallback_key")
    if not os.environ.get("FLASK_SECRET_KEY"):
        print("⚠️ FLASK_SECRET_KEY non définie : clé de secours utilisée (à éviter en production).")

    # Configuration base de données
    raw_uri = os.getenv("DATABASE_URL")
    if raw_uri and raw_uri.startswith("postgres://"):
        raw_uri = raw_uri.replace("postgres://", "postgresql+pg8000://")
    app.config["SQLALCHEMY_DATABASE_URI"] = raw_uri or "sqlite:///app.db"
    app.config["SQLALCHEMY_TRACK_MODIFICATIONS"] = False

    db.init_app(app)

    app.jinja_env.filters['fcfa'] = lambda v: f"{v:,}".replace(',', ' ') + " FCFA" if v is not None else "—"

    with app.app_context():
        db.create_all()
        User.create_default_admin()
    run_lightweight_migrations(app)

    socketio.init_app(app)

    # Importer les routes principales
    from routes import register_routes
    register_routes(app)

    # Importer et enregistrer les routes de messagerie (utilise socketio)
    from routers.messagerie import register_messagerie_routes
    register_messagerie_routes(app, socketio)

    # Importer et enregistrer les routes de verbalisation / paiement des amendes
    from routers.verbalisation import register_verbalisation_routes
    register_verbalisation_routes(app)

    return app

# ✅ Cloud Run / gunicorn attend une variable `app` ici
app = create_app()

if __name__ == '__main__':
    print("🚀 Application Flask en cours de démarrage...")
    port = int(os.environ.get('PORT', 8080))
    socketio.run(app, host='0.0.0.0', port=port)
