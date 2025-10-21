# secrets.py
from google.cloud import secretmanager

def get_secret(secret_id, project_id="atlantean-tide-474801-f0"):
    client = secretmanager.SecretManagerServiceClient()
    name = f"projects/{project_id}/secrets/{secret_id}/versions/latest"
    response = client.access_secret_version(request={"name": name})
    return response.payload.data.decode("UTF-8")
