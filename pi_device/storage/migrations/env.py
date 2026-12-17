from pi_device.storage.orm import Base
from shared.alembic_env import run_migrations

run_migrations(Base.metadata)
