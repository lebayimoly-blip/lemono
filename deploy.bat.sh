#!/bin/bash

# 🚀 Variables
SERVICE_NAME="vehicle-app"
REGION="europe-west1"
PROJECT_ID="vehicle-app-hosting"

echo "📦 Construction et déploiement de $SERVICE_NAME sur Cloud Run..."

# ✅ Étape 1 : vérification des fichiers
if [ ! -f requirements.txt ]; then
  echo "❌ Fichier requirements.txt manquant."
  exit 1
fi

if [ ! -f Dockerfile ]; then
  echo "❌ Fichier Dockerfile manquant."
  exit 1
fi

# ✅ Étape 2 : déploiement
gcloud run deploy $SERVICE_NAME \
  --source . \
  --region $REGION \
  --project $PROJECT_ID \
  --allow-unauthenticated

# ✅ Étape 3 : récupération de l'URL
URL=$(gcloud run services describe $SERVICE_NAME \
  --region $REGION \
  --project $PROJECT_ID \
  --format='value(status.url)')

echo "✅ Déploiement terminé !"
echo "🌐 Accès : $URL"
