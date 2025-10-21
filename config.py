import os
from google.cloud import secretmanager

def get_secret(secret_id, project_id="atlantean-tide-474801-f0"):
    try:
        client = secretmanager.SecretManagerServiceClient()
        name = f"projects/{project_id}/secrets/{secret_id}/versions/latest"
        response = client.access_secret_version(request={"name": name})
        return response.payload.data.decode("UTF-8")
    except Exception as e:
        print(f"⚠️ Secret Manager inaccessible ({secret_id}) : {e}")
        return None

def get_database_uri():
    # 🔐 Essaye d'abord Secret Manager
    db_url = get_secret("DATABASE_URL")

    # 🔁 Fallback vers variable d'environnement
    if not db_url:
        db_url = os.getenv("DATABASE_URL")

    # 🧪 Fallback local SQLite si rien n’est défini
    if not db_url:
        print("⚠️ Aucune configuration de base trouvée, fallback vers SQLite.")
        return "sqlite:///app.db"

    # 🛠️ Correction Render postgres:// → postgresql+pg8000://
    if db_url.startswith("postgres://"):
        db_url = db_url.replace("postgres://", "postgresql+pg8000://")

    return db_url

class Config:
    SQLALCHEMY_DATABASE_URI = get_database_uri()
    SQLALCHEMY_TRACK_MODIFICATIONS = False
