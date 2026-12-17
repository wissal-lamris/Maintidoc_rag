"""Démonstration de bout en bout de l'étape 3, dans le terminal (Ollama ouvert, Docker inutile ici).

    python -m scripts.demo_ticket

1. Ahmed (technicien) consulte l'historique de P2 via le serveur MCP.
2. Il demande un ticket : Qwen rédige un brouillon et le workflow se met EN PAUSE.
3. Ahmed approuve (ou refuse) dans le terminal : le ticket n'est créé qu'après son approbation.
4. Youssef (consultant, lecture seule) tente la même chose : le serveur MCP refuse.
"""
from app import workflow
from mcp_server import database as db

db.initialiser()
AHMED = db.authentifier("cle-demo-ahmed")
YOUSSEF = db.authentifier("cle-demo-youssef")


def afficher(r: dict) -> None:
    for i, t in enumerate(r.get("trace", []), start=1):
        print(f"   {i}. {t['outil']:28s} {t['argument'][:45]:45s} -> {t['resultat']}")
    print("\n" + r["answer"] + "\n")


print("=" * 90, "\n1) Historique de P2 (Ahmed, technicien)\n")
afficher(workflow.lancer("Quel est l'historique du groupe P2 ?", AHMED, "cle-demo-ahmed"))

print("=" * 90, "\n2) Demande de ticket (Ahmed) : Qwen rédige le brouillon (1 à 2 minutes sur CPU)...\n")
r = workflow.lancer("Crée un ticket pour P2 : bruit métallique au palier côté pompe depuis ce matin",
                    AHMED, "cle-demo-ahmed")
afficher(r)
b = r["approbation"]
print(f"   Brouillon pour {b['equipement']} (priorité {b['priorite']})\n   Titre : {b['titre']}\n"
      f"   Description :\n      " + b["description"].replace("\n", "\n      "))
if b["doublons"]:
    print("   ⚠ Ticket(s) ouvert(s) similaire(s) :", ", ".join(t["id"] for t in b["doublons"]))

reponse = input("\n3) Approuvez-vous ce ticket ? (o/n) : ").strip().lower()
afficher(workflow.reprendre(r["thread_id"], approuve=reponse.startswith("o")))

print("=" * 90, "\n4) Même demande par Youssef (consultant, lecture seule), approuvée :\n")
r = workflow.lancer("Crée un ticket pour P1 : vérifier le serrage des boulons", YOUSSEF, "cle-demo-youssef")
afficher(workflow.reprendre(r["thread_id"], approuve=True))
