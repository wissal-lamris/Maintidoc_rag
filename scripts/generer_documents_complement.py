"""Génère les documents 11 à 30 du corpus de MaintiDoc (station fictive « SP-Oulad Saleh »).

Le corpus complet compte 30 documents, sur 2 familles d'équipements :
  - famille 1 : groupes de pompage (pompes, moteurs, variateurs, clapets, vanne, transformateur, automate) ;
  - famille 2 : production d'air comprimé et protection anti-bélier (compresseurs CA1 et CA2,
    réservoir anti-bélier RAB1).
Tout est inventé. Les valeurs restent cohérentes avec les documents 01 à 10.

Lancement (facultatif : les PDF sont déjà dans data/pdfs) :
    python -m scripts.generer_documents_complement
"""
import matplotlib

matplotlib.use("Agg")
import matplotlib.pyplot as plt  # noqa: E402
from matplotlib.patches import Circle, Rectangle  # noqa: E402
from reportlab.platypus import Paragraph  # noqa: E402

from scripts.generer_documents import H2, bloc, build, fig, fleche, png, tab, txt  # noqa: E402


# ======================= Schémas =======================
def circuit_air():
    f, ax = plt.subplots(figsize=(8, 3.6))
    bloc(ax, 0.2, 1.4, 1.5, 0.9, "Filtre\nd'aspiration", "#e5f5e0")
    bloc(ax, 2.2, 1.2, 1.7, 1.3, "Compresseur\nà vis CA-11\n(CA1 / CA2)", "#9ecae1")
    bloc(ax, 4.4, 1.4, 1.4, 0.9, "Refroidisseur\nfinal", "#deebf7")
    bloc(ax, 6.3, 1.4, 1.4, 0.9, "Sécheur\nfrigorifique", "#c6dbef")
    bloc(ax, 8.2, 1.1, 1.5, 1.5, "Réservoir\nd'air 500 L\n10 bar", "#fdd0a2")
    for a, b in [((1.7, 1.85), (2.2, 1.85)), ((3.9, 1.85), (4.4, 1.85)), ((5.8, 1.85), (6.3, 1.85)),
                 ((7.7, 1.85), (8.2, 1.85))]:
        fleche(ax, a, b)
    fleche(ax, (8.95, 1.1), (8.95, 0.45))
    ax.text(7.2, 0.15, "vers réservoir anti-bélier RAB1", fontsize=8, style="italic")
    ax.text(2.3, 0.75, "Purge automatique des condensats", fontsize=7.5)
    ax.set(xlim=(0, 10), ylim=(0, 3), title="Circuit d'air comprimé de la station")
    ax.axis("off")
    return png(f)


def points_purge():
    f, ax = plt.subplots(figsize=(7, 3.6))
    ax.add_patch(Rectangle((1, 0.8), 3, 2, fill=False, lw=2))
    ax.text(2.5, 1.8, "Compresseur\nCA-11", ha="center", fontsize=9)
    ax.add_patch(Rectangle((5, 0.6), 1.2, 2.4, fill=False, lw=2))
    ax.text(5.6, 1.8, "Réservoir\nd'air", ha="center", fontsize=8)
    for x, y, lab in [(1.6, 0.8, "1 - Vidange huile"), (3.4, 2.8, "2 - Bouchon de remplissage"),
                      (5.6, 0.6, "3 - Purge réservoir"), (3.9, 1.2, "4 - Voyant de niveau d'huile")]:
        ax.add_patch(Circle((x, y), 0.12, color="#e6550d"))
        ax.text(x + 0.2, y - 0.35 if y < 1 else y + 0.15, lab, fontsize=7.5)
    ax.set(xlim=(0, 8), ylim=(0, 3.6), title="Points de purge et de vidange du compresseur")
    ax.axis("off")
    return png(f)


def anti_belier():
    f, ax = plt.subplots(figsize=(7, 4))
    ax.add_patch(Rectangle((2.5, 0.6), 2, 3, fill=False, lw=2))
    ax.add_patch(Rectangle((2.5, 0.6), 2, 1.6, color="#9ecae1"))
    ax.text(3.5, 2.9, "Coussin d'air", ha="center", fontsize=9)
    ax.text(3.5, 1.3, "Eau", ha="center", fontsize=9)
    ax.plot([2.3, 4.7], [2.2, 2.2], ls="--", color="grey")
    ax.text(4.8, 2.15, "Niveau normal\n(55 % du volume)", fontsize=7.5)
    ax.plot([0.2, 2.5], [0.9, 0.9], lw=5, color="#08519c")
    ax.text(0.2, 0.5, "Collecteur de refoulement DN300", fontsize=7.5)
    fleche(ax, (6.5, 3.2), (4.5, 3.2))
    ax.text(5.2, 3.35, "Air des compresseurs", fontsize=7.5)
    ax.set(xlim=(0, 8), ylim=(0, 4), title="Réservoir anti-bélier RAB1 - principe")
    ax.axis("off")
    return png(f)


def plaque_moteur():
    f, ax = plt.subplots(figsize=(7, 3.4))
    ax.add_patch(Rectangle((0.5, 0.3), 7, 2.8, fill=False, lw=2))
    lignes = ["MOTEUR ASYNCHRONE TRIPHASÉ  MA-37", "37 kW   400 V Δ   68 A   50 Hz",
              "2950 tr/min   cos φ 0,88   IE3", "IP55   Classe F   S1   Masse 240 kg",
              "Roulements : 6311-2Z (AC) / 6309-2Z (AV)"]
    for i, l in enumerate(lignes):
        ax.text(4, 2.75 - i * 0.55, l, ha="center", fontsize=9, family="monospace")
    ax.set(xlim=(0, 8), ylim=(0, 3.4), title="Plaque signalétique du moteur MA-37")
    ax.axis("off")
    return png(f)


def alignement():
    f, ax = plt.subplots(figsize=(7.5, 3))
    ax.add_patch(Rectangle((0.5, 1.1), 2.5, 0.8, color="#9ecae1"))
    ax.text(1.75, 1.5, "Pompe", ha="center", fontsize=9)
    ax.add_patch(Rectangle((4.5, 1.15), 2.8, 0.8, color="#c6dbef"))
    ax.text(5.9, 1.55, "Moteur", ha="center", fontsize=9)
    ax.add_patch(Rectangle((3.1, 1.25), 0.6, 0.5, color="#fdae6b"))
    ax.add_patch(Rectangle((3.8, 1.27), 0.6, 0.5, color="#fdae6b"))
    ax.text(3.75, 2.05, "Accouplement", ha="center", fontsize=8)
    ax.annotate("Écart radial", xy=(3.75, 1.2), xytext=(2.6, 0.4), fontsize=8, arrowprops={"arrowstyle": "->"})
    ax.annotate("Écart angulaire", xy=(3.75, 1.75), xytext=(4.6, 2.5), fontsize=8, arrowprops={"arrowstyle": "->"})
    ax.set(xlim=(0, 8), ylim=(0, 2.9), title="Alignement pompe - moteur : écarts contrôlés")
    ax.axis("off")
    return png(f)


def coupe_clapet():
    f, ax = plt.subplots(figsize=(7, 3.2))
    ax.plot([0.3, 2.5], [1.0, 1.0], lw=3, color="black")
    ax.plot([0.3, 2.5], [2.2, 2.2], lw=3, color="black")
    ax.plot([5.5, 7.7], [1.0, 1.0], lw=3, color="black")
    ax.plot([5.5, 7.7], [2.2, 2.2], lw=3, color="black")
    ax.add_patch(Circle((4, 1.6), 1.2, fill=False, lw=2))
    ax.plot([4, 4.6], [2.5, 1.0], lw=4, color="#e6550d")
    ax.add_patch(Circle((4, 2.5), 0.08, color="black"))
    ax.text(4.75, 1.8, "Battant", fontsize=8)
    ax.text(3.75, 2.7, "Axe", fontsize=8)
    fleche(ax, (0.6, 1.6), (1.8, 1.6))
    ax.text(0.5, 1.75, "Sens de l'eau", fontsize=7.5)
    ax.set(xlim=(0, 8), ylim=(0.6, 3.1), title="Coupe du clapet anti-retour CL-150")
    ax.axis("off")
    return png(f)


def architecture_api():
    f, ax = plt.subplots(figsize=(8, 3.6))
    bloc(ax, 3.3, 2.4, 2.2, 0.8, "Automate AP-20", "#fdae6b")
    bloc(ax, 0.2, 0.4, 1.8, 0.8, "Capteurs\n(niveaux, pressions)", "#e5f5e0")
    bloc(ax, 2.4, 0.4, 1.8, 0.8, "Variateurs\nVF1 à VF3", "#deebf7")
    bloc(ax, 4.6, 0.4, 1.8, 0.8, "Compresseurs\nCA1, CA2", "#9ecae1")
    bloc(ax, 6.8, 0.4, 1.9, 0.8, "Modem 4G\ncentre de conduite", "#fcbba1")
    for x in (1.1, 3.3, 5.5, 7.75):
        fleche(ax, (4.4, 2.4), (x, 1.2))
    ax.set(xlim=(0, 9), ylim=(0, 3.4), title="Architecture de l'automate AP-20")
    ax.axis("off")
    return png(f)


def debits_novembre():
    jours = list(range(1, 31))
    vol = [7520, 7480, 7610, 7550, 7490, 7400, 7380, 7600, 7630, 7580, 7520, 7470, 7410, 7390, 7560,
           7600, 7640, 6900, 7350, 7580, 7610, 7550, 7500, 7460, 7430, 7590, 7620, 7570, 7510, 7480]
    f, ax = plt.subplots(figsize=(8, 3.6))
    ax.bar(jours, vol, color="#6baed6")
    ax.axhline(7500, ls="--", color="grey")
    ax.text(1, 7540, "Objectif 7 500 m³/jour", fontsize=8)
    ax.annotate("18 nov. : arrêt de P1\n(garniture)", xy=(18, 6900), xytext=(20, 6500), fontsize=8,
                arrowprops={"arrowstyle": "->"})
    ax.set(xlabel="Jour de novembre 2026", ylabel="Volume pompé (m³)", ylim=(6000, 7900),
           title="Volumes pompés par jour - novembre 2026")
    return png(f)


def thermographie():
    points = ["Borne HT L1", "Borne HT L2", "Borne HT L3", "Borne BT L1", "Borne BT L2", "Borne BT L3", "Cuve"]
    temp = [41, 42, 40, 48, 47, 49, 38]
    f, ax = plt.subplots(figsize=(8, 3.6))
    ax.bar(points, temp, color="#fd8d3c")
    ax.axhline(70, ls="--", color="red")
    ax.text(0, 71.5, "Seuil d'alerte 70 °C", fontsize=8, color="red")
    ax.set(ylabel="Température (°C)", ylim=(0, 80), title="Thermographie du transformateur TR1 - avril 2026")
    ax.tick_params(axis="x", labelsize=7.5)
    return png(f)


# ======================= Les documents 11 à 30 =======================
def doc11():
    build("11_notice_compresseur_air_CA-11.pdf", "Notice constructeur - Compresseur d'air à vis CA-11", [
        Paragraph("1. Rôle dans la station", H2),
        *txt("Deux compresseurs à vis CA-11 (repères CA1 et CA2) produisent l'air comprimé de la station. L'air "
             "maintient le coussin du réservoir anti-bélier RAB1 et alimente les vérins des vannes. Un seul "
             "compresseur fonctionne à la fois ; les deux sont permutés automatiquement toutes les 100 heures."),
        *fig(circuit_air(), "Figure 13 : Circuit d'air comprimé de la station"),
        *tab("Tableau 18 : Caractéristiques du compresseur CA-11", [
            ["Paramètre", "Valeur"], ["Débit d'air", "1,2 m³/min"], ["Pression maximale", "10 bar"],
            ["Pression d'enclenchement / de déclenchement", "7,5 bar / 9,5 bar"], ["Puissance du moteur", "7,5 kW"],
            ["Volume d'huile", "4,5 L"], ["Niveau sonore", "66 dB(A)"], ["Température de sortie d'air maximale", "105 °C"]],
            [9, 6])])


def doc12():
    build("12_plan_maintenance_compresseurs_2026.pdf", "Plan de maintenance préventive des compresseurs - 2026", [
        Paragraph("1. Gamme de maintenance", H2),
        *tab("Tableau 19 : Périodicités de maintenance des compresseurs CA1 et CA2", [
            ["Opération", "Périodicité", "Intervenant"], ["Contrôle du niveau d'huile", "Hebdomadaire", "Opérateur"],
            ["Purge manuelle du réservoir d'air", "Hebdomadaire", "Opérateur"],
            ["Nettoyage du filtre d'aspiration", "Toutes les 500 heures", "Technicien"],
            ["Remplacement du filtre à huile", "Toutes les 2 000 heures", "Technicien"],
            ["Vidange de l'huile", "Toutes les 4 000 heures", "Technicien"],
            ["Remplacement du séparateur air-huile", "Toutes les 4 000 heures", "Technicien"],
            ["Contrôle de la soupape de sécurité", "Annuelle", "Organisme agréé"]], [8, 4.2, 3.3]),
        *txt("Les compresseurs tournent environ 1 500 heures par an chacun : la vidange est donc faite tous les "
             "deux à trois ans, mais le filtre d'aspiration est nettoyé trois fois par an.",
             "La soupape de sécurité du réservoir d'air est tarée à 10,5 bar. Elle ne doit jamais être réglée ni "
             "bloquée par le personnel de la station.")])


def doc13():
    build("13_guide_defauts_compresseur_CA-11.pdf", "Guide des défauts et voyants du compresseur CA-11", [
        Paragraph("1. Voyants du panneau de commande", H2),
        *tab("Tableau 20 : Signification des voyants du compresseur", [
            ["Voyant", "État", "Signification"], ["Vert", "Fixe", "Compresseur en charge"],
            ["Vert", "Clignotant", "Compresseur à vide (pression atteinte)"],
            ["Orange", "Fixe", "Entretien à prévoir (compteur d'heures atteint)"],
            ["Orange", "Clignotant", "Filtre d'aspiration colmaté"], ["Rouge", "Fixe", "Arrêt sur défaut (voir code)"]],
            [3, 3.5, 8.5]),
        Paragraph("2. Codes de défaut", H2),
        *tab("Tableau 21 : Codes de défaut du compresseur CA-11", [
            ["Code", "Défaut", "Action"], ["E01", "Température de sortie d'air > 105 °C", "Nettoyer le refroidisseur, contrôler l'huile"],
            ["E02", "Surintensité du moteur", "Contrôler la tension et le contacteur"],
            ["E03", "Pression trop haute (> 10 bar)", "Vérifier le pressostat et la soupape"],
            ["E04", "Sens de rotation inversé", "Inverser deux phases (électricien habilité)"],
            ["E05", "Niveau d'huile bas", "Compléter avec l'huile préconisée"]], [1.8, 6.2, 7])])


def doc14():
    build("14_procedure_vidange_compresseur.pdf", "Procédure de vidange et de purge du compresseur CA-11", [
        Paragraph("1. Étapes", H2),
        *txt("1) Arrêter le compresseur depuis son panneau et ouvrir son sectionneur. 2) Laisser refroidir 15 "
             "minutes : l'huile doit être tiède, pas brûlante. 3) Faire chuter la pression interne à 0 bar. "
             "4) Ouvrir la vanne de vidange (point 1) et récupérer l'huile usagée dans un bac. 5) Remplacer le "
             "filtre à huile. 6) Remplir par le bouchon (point 2) jusqu'au milieu du voyant (point 4). "
             "7) Remettre en marche 5 minutes, arrêter et contrôler de nouveau le niveau."),
        *fig(points_purge(), "Figure 14 : Points de purge et de vidange du compresseur CA-11"),
        *tab("Tableau 22 : Huile et consommables", [
            ["Consommable", "Référence", "Quantité"], ["Huile synthétique pour compresseur", "ISO VG 46", "4,5 L"],
            ["Filtre à huile", "CA11-FH01", "1"], ["Séparateur air-huile", "CA11-SE02", "1"]], [7, 4.5, 3.5]),
        *txt("L'huile usagée est un déchet dangereux : elle est stockée dans le fût prévu et reprise par la "
             "société agréée.")])


def doc15():
    build("15_fiche_reservoir_anti_belier_RAB1.pdf", "Fiche technique - Réservoir anti-bélier RAB1", [
        Paragraph("1. Rôle", H2),
        *txt("À l'arrêt brutal d'une pompe, l'eau en mouvement dans la conduite crée un coup de bélier : une onde "
             "de pression qui peut briser les canalisations. Le réservoir RAB1, placé sur le collecteur de "
             "refoulement, absorbe cette onde grâce à son coussin d'air, maintenu par les compresseurs CA1 et CA2."),
        *fig(anti_belier(), "Figure 15 : Principe du réservoir anti-bélier RAB1"),
        *tab("Tableau 23 : Caractéristiques du réservoir RAB1", [
            ["Paramètre", "Valeur"], ["Volume total", "2 000 L"], ["Pression de service", "5,2 bar"],
            ["Pression maximale admissible", "10 bar"], ["Niveau d'eau normal", "55 % du volume"],
            ["Alarme niveau haut / bas", "70 % / 40 %"], ["Requalification", "Tous les 10 ans"]], [8, 7])])


def doc16():
    build("16_rapport_intervention_fuite_air_CA2.pdf", "Rapport d'intervention - Fuite d'air sur le compresseur CA2", [
        Paragraph("1. Constat", H2),
        *txt("Le 6 novembre 2026, l'opérateur a signalé que le compresseur CA2 démarrait toutes les 4 minutes au "
             "lieu de toutes les 20 minutes habituellement. Un contrôle à l'eau savonneuse a montré une fuite sur "
             "le raccord de sortie du réservoir d'air."),
        *tab("Tableau 24 : Chronologie de l'intervention", [
            ["Date et heure", "Événement"], ["6 nov. 9 h 30", "Signalement par l'opérateur"],
            ["6 nov. 10 h 15", "Recherche de fuite à l'eau savonneuse"], ["6 nov. 11 h 00", "Permutation sur CA1, consignation de CA2"],
            ["6 nov. 14 h 00", "Remplacement du raccord et du joint"], ["6 nov. 15 h 30", "Essai : démarrage toutes les 21 minutes"]],
            [4.5, 10.5]),
        *tab("Tableau 25 : Mesures avant et après réparation", [
            ["Mesure", "Avant", "Après"], ["Intervalle entre deux démarrages", "4 min", "21 min"],
            ["Temps de marche par heure", "38 min", "9 min"], ["Chute de pression en 10 min, compresseur arrêté", "1,8 bar", "0,1 bar"]],
            [8, 3.5, 3.5])])


def doc17():
    build("17_notice_moteur_asynchrone_MA-37.pdf", "Notice du moteur asynchrone MA-37", [
        Paragraph("1. Description", H2),
        *txt("Chaque pompe HM-160 est entraînée par un moteur asynchrone triphasé MA-37 (repères M1, M2, M3), "
             "alimenté par son variateur VF-45. Le moteur est refroidi par un ventilateur monté en bout d'arbre."),
        *fig(plaque_moteur(), "Figure 16 : Plaque signalétique du moteur MA-37"),
        *tab("Tableau 26 : Contrôles électriques du moteur", [
            ["Contrôle", "Valeur attendue", "Périodicité"], ["Résistance d'isolement (500 V)", "> 100 MΩ", "Annuelle"],
            ["Déséquilibre des courants", "< 5 %", "Semestrielle"], ["Température de la carcasse", "< 80 °C", "Mensuelle"]],
            [6.5, 4.5, 4])])


def doc18():
    build("18_procedure_alignement_accouplement.pdf", "Procédure d'alignement de l'accouplement pompe - moteur", [
        Paragraph("1. Pourquoi aligner ?", H2),
        *txt("Un mauvais alignement entre la pompe et le moteur use les roulements et la garniture mécanique et "
             "crée des vibrations à 2 fois la vitesse de rotation. L'alignement est contrôlé tous les six mois et "
             "après chaque démontage."),
        Paragraph("2. Étapes", H2),
        *txt("1) Consigner le groupe. 2) Nettoyer les pattes du moteur et vérifier qu'aucune patte ne boite "
             "(cale de 0,05 mm). 3) Monter l'outil laser sur les deux demi-accouplements. 4) Relever les écarts "
             "radial et angulaire en trois positions. 5) Corriger avec des cales sous le moteur, puis "
             "latéralement. 6) Serrer les pattes et contrôler de nouveau."),
        *fig(alignement(), "Figure 17 : Écarts contrôlés lors de l'alignement pompe - moteur"),
        *tab("Tableau 27 : Tolérances d'alignement à 2950 tr/min", [
            ["Écart", "Tolérance"], ["Écart radial", "0,05 mm maximum"], ["Écart angulaire", "0,05 mm pour 100 mm"],
            ["Jeu entre demi-accouplements", "3 mm ± 0,5 mm"]], [8, 7])])


def doc19():
    build("19_fiche_clapet_anti_retour_CL-150.pdf", "Fiche technique - Clapet anti-retour CL-150", [
        Paragraph("1. Rôle", H2),
        *txt("Un clapet anti-retour CL-150 (repères C1, C2, C3) est monté au refoulement de chaque pompe. Il "
             "empêche l'eau de redescendre dans la pompe à l'arrêt, ce qui la ferait tourner à l'envers."),
        *fig(coupe_clapet(), "Figure 18 : Coupe du clapet anti-retour CL-150"),
        *tab("Tableau 28 : Caractéristiques et contrôle du clapet", [
            ["Élément", "Valeur"], ["Diamètre nominal", "DN150"], ["Pression nominale", "PN16"],
            ["Type", "À battant, fermeture amortie"], ["Contrôle d'étanchéité", "Annuel"],
            ["Symptôme d'usure", "Claquement à l'arrêt de la pompe"]], [7, 8])])


def doc20():
    build("20_fiche_vanne_motorisee_VP-300.pdf", "Fiche technique - Vanne motorisée VP-300 (V10)", [
        Paragraph("1. Rôle", H2),
        *txt("La vanne V10 isole le collecteur de refoulement DN300 du réservoir de tête. Elle est motorisée et "
             "commandée par l'automate, avec un volant de secours pour la manœuvre manuelle."),
        *tab("Tableau 29 : Caractéristiques de la vanne VP-300", [
            ["Paramètre", "Valeur"], ["Type", "Vanne papillon motorisée"], ["Diamètre nominal", "DN300"],
            ["Temps de manœuvre complet", "60 s"], ["Alimentation du servomoteur", "400 V triphasé"],
            ["Couple de manœuvre", "450 N·m"]], [8, 7]),
        Paragraph("2. Manœuvre manuelle", H2),
        *txt("En cas de panne du servomoteur : mettre le sélecteur sur « Manuel », embrayer le volant et tourner "
             "lentement (environ 40 tours pour une course complète). Une fermeture trop rapide provoque un coup "
             "de bélier, même avec le réservoir RAB1.")])


def doc21():
    build("21_notice_automate_AP-20.pdf", "Notice de l'automate programmable AP-20", [
        Paragraph("1. Architecture", H2),
        *txt("L'automate AP-20 surveille et commande toute la station. Il reçoit les mesures des capteurs, pilote "
             "les variateurs et les compresseurs, et transmet les alarmes au centre de conduite par modem 4G."),
        *fig(architecture_api(), "Figure 19 : Architecture de l'automate AP-20"),
        *tab("Tableau 30 : Principales entrées et sorties de l'automate", [
            ["Repère", "Type", "Signal"], ["LT1", "Entrée analogique", "Niveau de la bâche (4-20 mA)"],
            ["PT1", "Entrée analogique", "Pression de refoulement (4-20 mA)"],
            ["PT2 à PT4", "Entrée analogique", "Pression d'aspiration des groupes"],
            ["VF1 à VF3", "Sortie analogique", "Consigne de vitesse des variateurs"],
            ["CA1, CA2", "Sortie tout-ou-rien", "Marche des compresseurs"]], [3, 4.5, 7.5])])


def doc22():
    build("22_fiche_transformateur_TS-250.pdf", "Fiche technique et contrôle annuel du transformateur TS-250 (TR1)", [
        Paragraph("1. Caractéristiques", H2),
        *tab("Tableau 31 : Caractéristiques du transformateur TR1", [
            ["Paramètre", "Valeur"], ["Puissance", "250 kVA"], ["Tensions", "22 kV / 400 V"], ["Couplage", "Dyn11"],
            ["Refroidissement", "Huile minérale, naturel (ONAN)"], ["Tension de court-circuit", "4 %"]], [8, 7]),
        Paragraph("2. Contrôle annuel", H2),
        *txt("Chaque année, un électricien habilité contrôle le niveau d'huile, l'état du silicagel (qui vire au "
             "rose quand il est saturé d'humidité), le serrage des connexions et la température par thermographie."),
        *fig(thermographie(), "Figure 20 : Relevé thermographique du transformateur TR1 (avril 2026)"),
        *txt("Résultat d'avril 2026 : aucun point chaud, toutes les températures restent sous le seuil d'alerte.")])


def doc23():
    build("23_procedure_demarrage_arret_station.pdf", "Procédure de démarrage et d'arrêt de la station", [
        Paragraph("1. Démarrage", H2),
        *txt("1) Vérifier le niveau de la bâche (au moins 1,5 m). 2) Vérifier que la pression du réservoir RAB1 "
             "est d'au moins 5 bar. 3) Ouvrir les vannes d'aspiration des groupes. 4) Démarrer le premier groupe "
             "en mode automatique, vanne V10 ouverte à 20 %. 5) Ouvrir progressivement V10. 6) Démarrer le "
             "deuxième groupe après 5 minutes."),
        Paragraph("2. Arrêt normal", H2),
        *txt("1) Réduire la consigne de pression. 2) Arrêter les groupes l'un après l'autre, à 5 minutes "
             "d'intervalle. 3) Fermer lentement la vanne V10. Ne jamais arrêter tous les groupes en même temps : "
             "le coup de bélier serait trop fort."),
        *tab("Tableau 32 : Conditions à vérifier avant le démarrage", [
            ["Condition", "Valeur minimale", "Alarme si non respectée"], ["Niveau de la bâche", "1,5 m", "A01"],
            ["Pression du réservoir RAB1", "5 bar", "-"], ["Vanne d'aspiration", "Ouverte", "A07"],
            ["Variateur", "Prêt, sans défaut", "A06"]], [6, 4.5, 4.5])])


def doc24():
    build("24_procedure_permutation_groupes.pdf", "Procédure de permutation des groupes de pompage", [
        Paragraph("1. Principe", H2),
        *txt("Pour user les groupes de façon égale, le groupe en secours change chaque lundi à 8 h. La permutation "
             "est automatique ; elle peut aussi être lancée à la main depuis l'automate, par exemple avant une "
             "intervention."),
        *tab("Tableau 33 : Cycle de permutation sur trois semaines", [
            ["Semaine", "Groupes en service", "Groupe en secours"], ["Semaine 1", "P1 et P2", "P3"],
            ["Semaine 2", "P2 et P3", "P1"], ["Semaine 3", "P3 et P1", "P2"]], [4, 6, 5]),
        Paragraph("2. Permutation manuelle", H2),
        *txt("1) Démarrer le groupe de secours. 2) Attendre que sa pression soit stable (environ 2 minutes). "
             "3) Arrêter le groupe à libérer. 4) Vérifier le débit total sur l'écran de l'automate. Un groupe "
             "consigné pour maintenance est exclu du cycle jusqu'à sa remise en service.")])


def doc25():
    build("25_analyse_risques_station.pdf", "Analyse des risques professionnels de la station", [
        Paragraph("1. Principaux risques", H2),
        *tab("Tableau 34 : Risques, gravité et mesures de prévention", [
            ["Risque", "Gravité", "Prévention"], ["Électrisation dans l'armoire", "Très grave", "Consignation, habilitation B1V, EPI"],
            ["Projection d'eau sous pression", "Grave", "Vidange et dépressurisation avant démontage"],
            ["Air comprimé (réservoir, flexibles)", "Grave", "Purge à 0 bar avant intervention"],
            ["Bruit des groupes (> 85 dB(A))", "Moyenne", "Bouchons d'oreille obligatoires"],
            ["Chute dans la bâche", "Très grave", "Garde-corps, travail à deux"],
            ["Brûlure (huile du compresseur)", "Moyenne", "Attendre 15 min de refroidissement"]], [5.5, 2.5, 7]),
        *txt("Toute intervention dans la station se fait à deux personnes au minimum. Le centre de conduite est "
             "prévenu au début et à la fin de chaque intervention.")])


def doc26():
    build("26_rapport_exploitation_novembre_2026.pdf", "Rapport d'exploitation - novembre 2026", [
        Paragraph("1. Synthèse du mois", H2),
        *txt("En novembre 2026, la station a pompé 225 360 m³, soit 7 512 m³ par jour en moyenne, au-dessus de "
             "l'objectif de 7 500 m³/jour. Le seul creux est le 18 novembre, jour du remplacement de la garniture "
             "mécanique du groupe P1, pendant lequel le groupe P3 a pris le relais."),
        *fig(debits_novembre(), "Figure 21 : Volumes pompés par jour en novembre 2026"),
        *tab("Tableau 35 : Heures de fonctionnement en novembre 2026", [
            ["Équipement", "Heures du mois", "Compteur total"], ["P1", "470 h", "16 090 h"], ["P2", "488 h", "13 428 h"],
            ["P3", "262 h", "9 572 h"], ["CA1", "128 h", "3 410 h"], ["CA2", "96 h", "3 285 h"]], [5, 5, 5])])


def doc27():
    build("27_rapport_intervention_garniture_P1.pdf", "Rapport d'intervention - Remplacement de la garniture de P1", [
        Paragraph("1. Motif", H2),
        *txt("Le groupe P1 a atteint 16 000 heures de fonctionnement, la périodicité de remplacement de la "
             "garniture mécanique. L'intervention a eu lieu le 18 novembre 2026 et la roue a été nettoyée et "
             "équilibrée à cette occasion, comme recommandé par l'analyse vibratoire de septembre."),
        *tab("Tableau 36 : Pièces remplacées", [
            ["Pièce", "Référence", "Quantité"], ["Garniture mécanique", "HM160-GM04", "1"],
            ["Joints toriques du corps", "HM160-JT07", "2"], ["Roulement côté pompe", "HM160-RL05", "1"]], [6.5, 5, 3.5]),
        *tab("Tableau 37 : Mesures avant et après intervention", [
            ["Mesure", "Avant", "Après"], ["Vibration roulement côté pompe", "4,6 mm/s", "1,7 mm/s"],
            ["Fuite le long de l'arbre", "6 gouttes/min", "aucune"], ["Écart d'alignement radial", "0,09 mm", "0,03 mm"]],
            [7, 4, 4]),
        *txt("Durée totale : 6 h 30, groupe remis en service à 15 h 45. Prochain remplacement à 32 000 heures.")])


def doc28():
    build("28_stock_pieces_rechange.pdf", "Stock des pièces de rechange de la station", [
        Paragraph("1. Pièces critiques", H2),
        *txt("Les pièces critiques sont celles dont l'absence arrêterait un groupe plus de 24 heures. Leur stock "
             "est vérifié chaque mois ; une commande est lancée dès que le stock descend au seuil minimal."),
        *tab("Tableau 38 : Stock des pièces critiques (décembre 2026)", [
            ["Pièce", "Référence", "Stock", "Seuil minimal", "Délai fournisseur"],
            ["Garniture mécanique HM-160", "HM160-GM04", "2", "1", "3 semaines"],
            ["Roulement côté pompe 6309", "HM160-RL05", "3", "2", "1 semaine"],
            ["Roulement côté moteur 6311", "HM160-RL06", "2", "2", "1 semaine"],
            ["Filtre à huile du compresseur", "CA11-FH01", "4", "2", "2 semaines"],
            ["Séparateur air-huile", "CA11-SE02", "1", "1", "4 semaines"],
            ["Carte de commande du variateur", "VF45-CC01", "1", "1", "6 semaines"]], [5, 3, 1.5, 2.5, 3])])


def doc29():
    build("29_analyse_huile_compresseurs.pdf", "Analyse d'huile des compresseurs CA1 et CA2 - octobre 2026", [
        Paragraph("1. Objet", H2),
        *txt("Un échantillon d'huile est prélevé sur chaque compresseur et analysé en laboratoire. L'analyse permet "
             "de décider d'avancer ou de repousser la vidange, et de détecter une usure interne (présence de "
             "métaux)."),
        *tab("Tableau 39 : Résultats de l'analyse d'huile", [
            ["Indicateur", "Limite", "CA1", "CA2"], ["Viscosité à 40 °C", "41 à 51 cSt", "45 cSt", "47 cSt"],
            ["Teneur en eau", "< 500 ppm", "180 ppm", "420 ppm"], ["Fer (usure)", "< 30 ppm", "8 ppm", "12 ppm"],
            ["Indice d'acidité", "< 1,0 mg KOH/g", "0,4", "0,7"]], [5, 4, 3, 3]),
        Paragraph("2. Conclusion", H2),
        *txt("Les deux huiles sont conformes. La teneur en eau de CA2 est proche de la limite : contrôler la purge "
             "automatique des condensats et refaire une analyse dans trois mois.")])


def doc30():
    build("30_guide_depannage_groupes.pdf", "Guide de dépannage rapide des groupes de pompage", [
        Paragraph("1. Symptômes et causes probables", H2),
        *tab("Tableau 40 : Symptômes, causes probables et vérifications", [
            ["Symptôme", "Cause probable", "Vérification"],
            ["Débit faible", "Crépine colmatée, roue usée", "Pression d'aspiration, état de la crépine"],
            ["Bruit de « cailloux »", "Cavitation", "Alarme A05, niveau de la bâche"],
            ["Vibrations à 1x la vitesse", "Balourd de la roue", "Spectre vibratoire, dépôts sur la roue"],
            ["Vibrations à 2x la vitesse", "Désalignement", "Alignement de l'accouplement"],
            ["Fuite le long de l'arbre", "Garniture usée", "Compteur d'heures (16 000 h)"],
            ["Moteur chaud", "Ventilation encrassée, surcharge", "Filtre, courant du moteur"],
            ["Claquement à l'arrêt", "Clapet usé", "Battant et axe du clapet"]], [4.2, 4.8, 6]),
        *txt("Avant toute intervention sur un groupe, appliquer la procédure de consignation électrique.")])


DOCUMENTS = (doc11, doc12, doc13, doc14, doc15, doc16, doc17, doc18, doc19, doc20,
             doc21, doc22, doc23, doc24, doc25, doc26, doc27, doc28, doc29, doc30)

if __name__ == "__main__":
    for build_doc in DOCUMENTS:
        build_doc()
