from sqlalchemy import inspect, text

from src.config.database import Base, engine
from src.models import account, dataset, retraction, review, run  # noqa: F401


_COLUMN_ADDITIONS = {
    'analysis_runs': {
        'batch_ids': 'JSON',
        'retracted': 'BOOLEAN DEFAULT 0',
        'retracted_at': 'VARCHAR(32)',
        'blocked_reason': 'TEXT',
        'replaces_run_id': 'INTEGER',
        'data_revision': 'INTEGER DEFAULT 0',
    },
    'datasets': {
        'original_checksum': 'VARCHAR(64)',
    },
}


def _ensure_columns():
    """Additive migration for databases created before batch retraction."""

    inspector = inspect(engine)
    table_names = set(inspector.get_table_names())
    with engine.begin() as connection:
        for table, columns in _COLUMN_ADDITIONS.items():
            if table not in table_names:
                continue
            existing = {column['name'] for column in inspector.get_columns(table)}
            for name, declaration in columns.items():
                if name not in existing:
                    connection.execute(text(f'ALTER TABLE {table} ADD COLUMN {name} {declaration}'))


def bootstrap():
    Base.metadata.create_all(engine)
    _ensure_columns()
