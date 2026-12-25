"""Base SQLite qui simule le système de gestion de la maintenance (GMAO) de la station SP-Oulad Saleh.

Tables :
  utilisateurs   comptes autorisés (la clé d'accès est stockée hachée, jamais en clair)
  equipements    repères de la station (P1, P2, P3, M1..., VF1..., TR1...)
  interventions  historique des interventions par équipement
  tickets        demandes d'intervention (ouvertes ou fermées)
  journal        trace de chaque appel d'outil (qui, quoi, quand, résultat)

Toutes les données sont fictives et cohérentes avec les PDF du corpus.
La base est créée automatiquement au premier lancement (data/maintenance.db).
"""
import hashlib
import os
import re
import sqlite3
from contextlib import contextmanager
from datetime import datetime
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
DB_PATH = Path(os.getenv("MAINTIDOC_DB", str(ROOT / "data" / "maintenance.db")))

# Rôles et droits (vérifiés côté serveur à chaque appel)
PERMISSIONS = {
    "technicien": {"lire_historique", "lire_tickets", "creer_ticket", "gerer_documents"},
    "consultant": {"lire_historique", "lire_tickets"},
}

# Comptes de démonstration : (identifiant, nom, rôle, clé d'accès)
UTILISATEURS_DEMO = [
    ("ahmed", "Ahmed Benali", "technicien", "cle-demo-ahmed"),
    ("salma", "Salma Idrissi", "technicien", "cle-demo-salma"),
    ("youssef", "Youssef Alaoui", "consultant", "cle-demo-youssef"),
]

EQUIPEMENTS = [
    ("P1", "Pompe centrifuge", "HM-160", "Groupe de pompage n°1 (en service)"),
    ("P2", "Pompe centrifuge", "HM-160", "Groupe de pompage n°2 (en service)"),
    ("P3", "Pompe centrifuge", "HM-160", "Groupe de pompage n°3 (secours)"),
    ("M1", "Moteur asynchrone", "MA-37", "Moteur du groupe P1, 37 kW"),
    ("M2", "Moteur asynchrone", "MA-37", "Moteur du groupe P2, 37 kW"),
    ("M3", "Moteur asynchrone", "MA-37", "Moteur du groupe P3, 37 kW"),
    ("VF1", "Variateur de fréquence", "VF-45", "Variateur du moteur M1"),
    ("VF2", "Variateur de fréquence", "VF-45", "Variateur du moteur M2"),
    ("VF3", "Variateur de fréquence", "VF-45", "Variateur du moteur M3"),
    ("C1", "Clapet anti-retour", "CL-150", "Refoulement du groupe P1"),
    ("C2", "Clapet anti-retour", "CL-150", "Refoulement du groupe P2"),
    ("C3", "Clapet anti-retour", "CL-150", "Refoulement du groupe P3"),
    ("V10", "Vanne de sectionnement", "VP-300", "Vanne motorisée du collecteur"),
    ("TR1", "Transformateur", "TS-250", "Transformateur 22 kV / 400 V"),
    ("API", "Automate programmable", "AP-20", "Automate de surveillance de la station"),
]

INTERVENTIONS = [
    ("P1", "2026-03-12", "Préventive", "Graissage des roulements (plan de maintenance 2026).", "ahmed"),
    ("P1", "2026-09-15", "Contrôle", "Analyse vibratoire : 4,6 mm/s côté pompe (acceptable), "
     "pic à 1x la vitesse de rotation : balourd probable de la roue.", "salma"),
    ("P1", "2026-11-18", "Corrective", "Remplacement de la garniture mécanique (16 000 h atteintes) "
     "et équilibrage de la roue.", "ahmed"),
    ("P2", "2026-03-12", "Préventive", "Graissage des roulements (plan de maintenance 2026).", "ahmed"),
    ("P2", "2026-09-15", "Contrôle", "Analyse vibratoire : 2,2 mm/s côté pompe (bon état).", "salma"),
    ("P2", "2026-10-21", "Corrective", "Cavitation (alarme A05) : crépine d'aspiration colmatée par des "
     "algues, nettoyée ; roue inspectée sans dommage.", "ahmed"),
    ("P2", "2026-10-22", "Remise en service", "Remise en service du groupe P2 après l'incident de cavitation.",
     "ahmed"),
    ("P3", "2026-02-10", "Essai", "Essai trimestriel du groupe de secours : démarrage correct.", "salma"),
    ("P3", "2026-05-12", "Essai", "Essai trimestriel du groupe de secours : démarrage correct.", "salma"),
    ("P3", "2026-08-11", "Essai", "Essai trimestriel du groupe de secours : démarrage correct.", "salma"),
    ("P3", "2026-10-21", "Exploitation", "Démarrage en secours pendant l'arrêt du groupe P2.", "ahmed"),
    ("P3", "2026-11-10", "Essai", "Essai trimestriel du groupe de secours : démarrage correct.", "salma"),
    ("VF1", "2026-06-04", "Préventive", "Nettoyage des filtres de ventilation du variateur.", "salma"),
    ("VF2", "2026-06-04", "Préventive", "Nettoyage des filtres de ventilation du variateur.", "salma"),
    ("TR1", "2026-04-20", "Contrôle", "Contrôle annuel par thermographie infrarouge : aucun point chaud.",
     "ahmed"),
]

TICKETS = [
    ("P1", "Surveiller les vibrations après l'équilibrage de la roue",
     "Refaire une mesure vibratoire côté pompe un mois après l'équilibrage du 18/11.", "ouvert", "salma",
     "2026-11-20"),
    ("P2", "Prévenir le colmatage de la crépine d'aspiration",
     "Mettre en place un nettoyage préventif de la crépine (algues) suite à l'incident du 21/10.",
     "ouvert", "ahmed", "2026-10-23"),
    ("VF3", "Révision annuelle des variateurs",
     "Révision prévue en décembre dans le plan de maintenance 2026.", "ouvert", "salma", "2026-12-01"),
    ("P2", "Inspection de la roue après cavitation",
     "Inspection réalisée le 21/10 : aucun dommage.", "ferme", "ahmed", "2026-10-21"),
]


def hacher(cle: str) -> str:
    """Empreinte SHA-256 d'une clé d'accès (seule l'empreinte est stockée)."""
    return hashlib.sha256(cle.encode("utf-8")).hexdigest()


def normaliser_equipement(equipment_id: str) -> str:
    """'p 1', 'vf-2' ou 'Vf2' deviennent 'P1', 'VF2'."""
    return re.sub(r"[\s\-_]", "", str(equipment_id)).upper()


@contextmanager
def connexion():
    DB_PATH.parent.mkdir(parents=True, exist_ok=True)
    con = sqlite3.connect(DB_PATH)
    con.row_factory = sqlite3.Row
    try:
        yield con
        con.commit()
    finally:
        con.close()


def initialiser(reset: bool = False) -> None:
    """Crée les tables et les données de démonstration (si la base est vide ou si reset=True)."""
    if reset and DB_PATH.exists():
        DB_PATH.unlink()
    with connexion() as con:
        con.executescript("""
        CREATE TABLE IF NOT EXISTS utilisateurs (id TEXT PRIMARY KEY, nom TEXT NOT NULL,
            role TEXT NOT NULL, cle_hash TEXT NOT NULL UNIQUE);
        CREATE TABLE IF NOT EXISTS equipements (id TEXT PRIMARY KEY, type TEXT NOT NULL,
            modele TEXT NOT NULL, description TEXT);
        CREATE TABLE IF NOT EXISTS interventions (id INTEGER PRIMARY KEY AUTOINCREMENT,
            equipement_id TEXT NOT NULL REFERENCES equipements(id), date TEXT NOT NULL,
            type TEXT NOT NULL, description TEXT NOT NULL, intervenant TEXT);
        CREATE TABLE IF NOT EXISTS tickets (id TEXT PRIMARY KEY,
            equipement_id TEXT NOT NULL REFERENCES equipements(id), titre TEXT NOT NULL,
            description TEXT NOT NULL, statut TEXT NOT NULL, cree_par TEXT NOT NULL,
            date_creation TEXT NOT NULL, approuve_par TEXT, cle_idempotence TEXT UNIQUE);
        CREATE TABLE IF NOT EXISTS journal (id INTEGER PRIMARY KEY AUTOINCREMENT, horodatage TEXT NOT NULL,
            utilisateur TEXT, outil TEXT NOT NULL, equipement TEXT, resultat TEXT NOT NULL);
        """)
        if con.execute("SELECT COUNT(*) FROM utilisateurs").fetchone()[0] == 0:
            con.executemany("INSERT INTO utilisateurs VALUES (?, ?, ?, ?)",
                            [(u, n, r, hacher(k)) for u, n, r, k in UTILISATEURS_DEMO])
            con.executemany("INSERT INTO equipements VALUES (?, ?, ?, ?)", EQUIPEMENTS)
            con.executemany("INSERT INTO interventions (equipement_id, date, type, description, intervenant) "
                            "VALUES (?, ?, ?, ?, ?)", INTERVENTIONS)
            for i, (eq, titre, desc, statut, par, date) in enumerate(TICKETS, start=1):
                con.execute("INSERT INTO tickets (id, equipement_id, titre, description, statut, cree_par, "
                            "date_creation) VALUES (?, ?, ?, ?, ?, ?, ?)",
                            (f"T-2026-{i:04d}", eq, titre, desc, statut, par, date))


def authentifier(cle: str | None) -> dict | None:
    """Renvoie l'utilisateur correspondant à la clé d'accès, ou None si la clé est inconnue."""
    if not cle:
        return None
    initialiser()
    with connexion() as con:
        row = con.execute("SELECT id, nom, role FROM utilisateurs WHERE cle_hash = ?", (hacher(cle),)).fetchone()
    return dict(row) if row else None


def journaliser(utilisateur: str | None, outil: str, equipement: str | None, resultat: str) -> None:
    with connexion() as con:
        con.execute("INSERT INTO journal (horodatage, utilisateur, outil, equipement, resultat) "
                    "VALUES (?, ?, ?, ?, ?)",
                    (datetime.now().isoformat(timespec="seconds"), utilisateur, outil, equipement, resultat))


def equipement(equipment_id: str) -> dict | None:
    with connexion() as con:
        row = con.execute("SELECT * FROM equipements WHERE id = ?", (equipment_id,)).fetchone()
    return dict(row) if row else None


def ids_equipements() -> list[str]:
    initialiser()
    with connexion() as con:
        return [r[0] for r in con.execute("SELECT id FROM equipements ORDER BY id")]


def interventions(equipment_id: str, limite: int) -> list[dict]:
    with connexion() as con:
        rows = con.execute("SELECT date, type, description, intervenant FROM interventions "
                           "WHERE equipement_id = ? ORDER BY date DESC LIMIT ?", (equipment_id, limite))
        return [dict(r) for r in rows]


def tickets_ouverts(equipment_id: str) -> list[dict]:
    with connexion() as con:
        rows = con.execute("SELECT id, titre, description, cree_par, date_creation FROM tickets "
                           "WHERE equipement_id = ? AND statut = 'ouvert' ORDER BY date_creation DESC",
                           (equipment_id,))
        return [dict(r) for r in rows]


def ticket(ticket_id: str) -> dict | None:
    with connexion() as con:
        row = con.execute("SELECT * FROM tickets WHERE id = ?", (ticket_id,)).fetchone()
    return dict(row) if row else None


def ticket_par_cle(cle_idempotence: str) -> dict | None:
    with connexion() as con:
        row = con.execute("SELECT * FROM tickets WHERE cle_idempotence = ?", (cle_idempotence,)).fetchone()
    return dict(row) if row else None


def inserer_ticket(equipment_id: str, titre: str, description: str, cree_par: str,
                   cle_idempotence: str) -> dict:
    with connexion() as con:
        n = con.execute("SELECT COUNT(*) FROM tickets").fetchone()[0]
        ticket_id = f"T-{datetime.now().year}-{n + 1:04d}"
        con.execute("INSERT INTO tickets (id, equipement_id, titre, description, statut, cree_par, date_creation, "
                    "approuve_par, cle_idempotence) VALUES (?, ?, ?, ?, 'ouvert', ?, ?, ?, ?)",
                    (ticket_id, equipment_id, titre, description, cree_par,
                     datetime.now().isoformat(timespec="seconds"), cree_par, cle_idempotence))
        row = con.execute("SELECT * FROM tickets WHERE id = ?", (ticket_id,)).fetchone()
    return dict(row)
