"""Configuration commune des tests : une base de maintenance temporaire, recréée pour chaque test."""
import os
import sys
from pathlib import Path

import pytest

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT))

# Base de test séparée (la vraie base data/maintenance.db n'est jamais touchée)
BASE_TEST = ROOT / "data" / "maintenance_test.db"
os.environ["MAINTIDOC_DB"] = str(BASE_TEST)
os.environ.setdefault("MAINTIDOC_APPROVAL_SECRET", "secret-de-test")


@pytest.fixture(autouse=True)
def base_neuve():
    from app.limites import LIMITEUR
    from mcp_server import database as db
    db.initialiser(reset=True)
    LIMITEUR.reinitialiser()  # chaque test repart avec un compteur de requêtes à zéro
    yield
    if BASE_TEST.exists():
        BASE_TEST.unlink()
