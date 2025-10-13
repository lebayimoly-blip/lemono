import os
import google.cloud.secretmanager as secretmanager
from flask_sqlalchemy import SQLAlchemy

# Initialisation du client Secret Manager (réutilisable)
secret_manager_client = secretmanager.SecretManagerServiceClient()

def get_db_password_from_secret_manager(project_id, region):
    """
    Récupère le mot de passe de la base de données depuis Secret Manager.
    Le nom du secret est construit dynamiquement selon la région.
    """
    secret_name = f"projects/{project_id}/secrets/python-github-app-db-secret-{region}/versions/latest"
    try:
        response = secret_manager_client.access_secret_version(name=secret_name)
        return response.payload.data.decode("UTF-8")
    except Exception as e:
        print(f"Erreur lors de l'accès au secret {secret_name}: {e}")
        return None

def get_db_connection():
    """
    Établit une connexion PostgreSQL en utilisant les variables d'environnement
    et le mot de passe sécurisé depuis Secret Manager.
    """
    project_id = os.environ.get("GCP_PROJECT_ID")
    region = os.environ.get("GCP_REGION")
    db_user = os.environ.get("DB_USER")
    db_name = os.environ.get("DB_NAME")
    db_host = os.environ.get("DB_HOST")

    if not all([project_id, region, db_user, db_name, db_host]):
        print("❌ Variables d'environnement manquantes pour la base de données.")
        return None

    db_password = get_db_password_from_secret_manager(project_id, region)
    if not db_password:
        print("❌ Impossible de récupérer le mot de passe depuis Secret Manager.")
        return None

    try:
        conn = psycopg2.connect(
            host=db_host,
            user=db_user,
            password=db_password,
            dbname=db_name
        )
        return conn
    except Exception as e:
        print(f"❌ Erreur de connexion à la base de données: {e}")
        return None

