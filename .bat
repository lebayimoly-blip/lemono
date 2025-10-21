@echo off
REM Active l'environnement virtuel
call venv\Scripts\activate

REM Nettoyage des fichiers pyc et cache
echo Nettoyage des fichiers temporaires...
del /s /q __pycache__\
del /s /q *.pyc

REM Lancement de l'application Flask
echo Démarrage de l'application Flask...
python app.py

pause



