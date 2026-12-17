from collections.abc import Iterator
from pathlib import Path

import pytest
from fake_mqtt import RecordingPublisher
from fake_pc import Pc

from pi_device.storage import PiDatabase


@pytest.fixture
def pc(tmp_path: Path) -> Iterator[Pc]:
    computer = Pc(tmp_path, publisher=RecordingPublisher())
    with computer.api:
        yield computer
    computer.close()


@pytest.fixture
def pi_database(tmp_path: Path) -> Iterator[PiDatabase]:
    database = PiDatabase(tmp_path / "gizmo.db")
    database.migrate()
    yield database
    database.close()
