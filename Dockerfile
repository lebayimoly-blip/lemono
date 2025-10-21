FROM python:3.9-slim

# Empêche les prompts interactifs (utile pour Cloud Build)
ENV PYTHONUNBUFFERED=1

# Définir le dossier de travail
WORKDIR /app

# Copier les fichiers dans le conteneur
COPY . /app

# Installer les dépendances
RUN pip install --upgrade pip && \
    pip install --no-cache-dir -r requirements.txt

# Définir le port attendu par Cloud Run
ENV PORT=8080
EXPOSE 8080

# Lancer l'app Flask via gunicorn
CMD ["gunicorn", "-b", ":8080", "app:app"]
