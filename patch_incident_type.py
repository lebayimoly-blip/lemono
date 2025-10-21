from extensions import db
from app import app  # adapte si ton fichier principal s'appelle autrement
from sqlalchemy import text

with app.app_context():
    try:
        db.session.execute(text("ALTER TABLE incidents ADD COLUMN type TEXT DEFAULT 'général';"))
        db.session.commit()
        print("✅ Colonne 'type' ajoutée avec succès à la table incidents.")
    except Exception as e:
        print("⚠️ Erreur :", e)
