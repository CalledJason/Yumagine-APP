import os
import sys
from logging.config import fileConfig
from pathlib import Path

from alembic import context
from alembic.script import ScriptDirectory
from dotenv import load_dotenv
from sqlalchemy import create_engine, pool

# Pastikan folder backend/ masuk sys.path agar "from app.models import Base" terbaca
BACKEND_DIR = Path(__file__).resolve().parent.parent
if str(BACKEND_DIR) not in sys.path:
    sys.path.insert(0, str(BACKEND_DIR))

load_dotenv(dotenv_path=BACKEND_DIR / ".env")

from app.models import Base  # noqa: E402

config = context.config
if config.config_file_name is not None:
    fileConfig(config.config_file_name)

target_metadata = Base.metadata


def _get_direct_psycopg_url() -> str:
    raw = (
        os.getenv("DATABASE_DIRECT_URL") or os.getenv("DATABASE_URL") or ""
    ).strip()
    if not raw:
        raise RuntimeError(
            "DATABASE_DIRECT_URL atau DATABASE_URL belum diisi di backend/.env"
        )
    # SQLAlchemy 2.0 default ke psycopg2 untuk postgresql:// -> paksa psycopg 3
    if raw.startswith("postgresql://"):
        return raw.replace("postgresql://", "postgresql+psycopg://", 1)
    if raw.startswith("postgres://"):
        return raw.replace("postgres://", "postgresql+psycopg://", 1)
    return raw


def process_revision_directives(_context, _revision, directives) -> None:
    if not directives:
        return

    # Batalkan pembuatan file jika autogenerate tidak mendeteksi perubahan apa pun
    if getattr(config.cmd_opts, "autogenerate", False):
        if directives[0].upgrade_ops.is_empty():
            directives[:] = []
            print("Tidak ada perubahan skema terdeteksi; file migrasi tidak dibuat.")
            return

    # Lewati penomoran otomatis jika user mengisi --rev-id manual
    if getattr(config.cmd_opts, "rev_id", None):
        return

    script_dir = ScriptDirectory.from_config(_context.config)
    head = script_dir.get_current_head()
    if head is None:
        next_num = 1
    else:
        prefix = head.split("_", 1)[0]
        next_num = (
            int(prefix) + 1
            if prefix.isdigit()
            else len(list(script_dir.walk_revisions())) + 1
        )
    directives[0].rev_id = f"{next_num:04d}"


def run_migrations_offline() -> None:
    context.configure(
        url=_get_direct_psycopg_url(),
        target_metadata=target_metadata,
        literal_binds=True,
        dialect_opts={"paramstyle": "named"},
        compare_type=True,
        compare_server_default=True,
        process_revision_directives=process_revision_directives,
    )
    with context.begin_transaction():
        context.run_migrations()


def run_migrations_online() -> None:
    # Langsung oper URL ke create_engine() agar karakter '%' di password tidak error di configparser
    connectable = create_engine(
        _get_direct_psycopg_url(),
        poolclass=pool.NullPool,
    )
    with connectable.connect() as connection:
        context.configure(
            connection=connection,
            target_metadata=target_metadata,
            compare_type=True,
            compare_server_default=True,
            process_revision_directives=process_revision_directives,
        )
        with context.begin_transaction():
            context.run_migrations()


if context.is_offline_mode():
    run_migrations_offline()
else:
    run_migrations_online()