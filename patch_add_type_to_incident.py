from app import app
from extensions import db
from sqlalchemy import text

with app.app_context():
    try:
        db.session.execute(text("ALTER TABLE incident ADD COLUMN type TEXT DEFAULT 'général';"))
        db.session.commit()
        print("✅ Colonne 'type' ajoutée à la table 'incident'.")
    except Exception as e:
        print("⚠️ Erreur :", e)