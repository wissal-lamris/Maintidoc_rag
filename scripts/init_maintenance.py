"""(Ré)initialise la base de maintenance simulée : équipements, interventions, tickets, utilisateurs.

    python -m scripts.init_maintenance          crée la base si elle n'existe pas
    python -m scripts.init_maintenance --reset  repart des données de démonstration
"""
import sys

from mcp_server import database as db

db.initialiser(reset="--reset" in sys.argv)
print("Base de maintenance prête :", db.DB_PATH)
print("Équipements :", ", ".join(db.ids_equipements()))
print("Comptes de démonstration :")
for identifiant, nom, role, cle in db.UTILISATEURS_DEMO:
    print(f"  {nom:16s} rôle {role:11s} clé {cle}")
