import os
from flask_sqlalchemy import SQLAlchemy
from dotenv import load_dotenv

# 🔄 Charge les variables d'environnement depuis .env
load_dotenv()

# 🔐 Initialise le client Secret Manager si disponible
try:
    from google.cloud import secretmanager
    secret_manager_client = secretmanager.SecretManagerServiceClient()
except Exception as e:
    secret_manager_client = None
    print("⚠️ Secret Manager non disponible localement :", e)

def get_db_password(project_id, region):
    """
    Récupère le mot de passe de la base de données :
    - depuis Secret Manager si disponible et activé
    - sinon depuis les variables d'environnement locales
    """
    use_secret_manager = os.environ.get("USE_SECRET_MANAGER", "false").lower() == "true"

    if use_secret_manager and secret_manager_client:
        secret_name = f"projects/{project_id}/secrets/python-github-app-db-secret-{region}/versions/latest"
        try:
            response = secret_manager_client.access_secret_version(name=secret_name)
            return response.payload.data.decode("UTF-8")
        except Exception as e:
            print(f"❌ Erreur d'accès au secret {secret_name} :", e)
            return None
    else:
        return os.environ.get("DB_PASSWORD")

def get_db_connection():
    """
    Établit une connexion PostgreSQL en utilisant pg8000,
    avec mot de passe sécurisé (Secret Manager ou fallback .env).
    """
    import pg8000

    project_id = os.environ.get("GCP_PROJECT_ID")
    region = os.environ.get("GCP_REGION")
    db_user = os.environ.get("DB_USER")
    db_name = os.environ.get("DB_NAME")
    db_host = os.environ.get("DB_HOST")

    if not all([project_id, region, db_user, db_name, db_host]):
        print("❌ Variables d'environnement manquantes pour la base de données.")
        return None

    db_password = get_db_password(project_id, region)
    if not db_password:
        print("❌ Mot de passe introuvable (Secret Manager ou .env).")
        return None

    try:
        conn = pg8000.connect(
            host=db_host,
            user=db_user,
            password=db_password,
            database=db_name
        )
        return conn
    except Exception as e:
        print(f"❌ Erreur de connexion à la base de données :", e)
        return None
