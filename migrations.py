from sqlalchemy import inspect, text
from extensions import db

# Colonnes ajoutées après la mise en prod initiale : on les ajoute à chaud si absentes,
# pour ne pas casser les bases SQLite/Postgres déjà déployées (pas d'outil de migration en place).
REQUIRED_COLUMNS = {
    'incident': {
        'status': "VARCHAR(20) DEFAULT 'ouvert'",
        'created_by': "VARCHAR(80)",
    },
}


def run_lightweight_migrations(app):
    with app.app_context():
        inspector = inspect(db.engine)
        existing_tables = set(inspector.get_table_names())

        with db.engine.connect() as conn:
            for table, columns in REQUIRED_COLUMNS.items():
                if table not in existing_tables:
                    continue
                existing_columns = {c['name'] for c in inspector.get_columns(table)}
                for column, ddl_type in columns.items():
                    if column in existing_columns:
                        continue
                    try:
                        conn.execute(text(f"ALTER TABLE {table} ADD COLUMN {column} {ddl_type}"))
                        conn.commit()
                    except Exception as e:
                        # Colonne déjà ajoutée par une autre instance en parallèle (Cloud Run) : on ignore.
                        print(f"⚠️ Migration '{table}.{column}' ignorée : {e}")
