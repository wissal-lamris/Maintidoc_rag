"""Fiche PDF d'un ticket de maintenance (ReportLab), téléchargeable depuis l'interface."""
import io
from datetime import datetime

from reportlab.lib import colors
from reportlab.lib.pagesizes import A4
from reportlab.lib.styles import getSampleStyleSheet
from reportlab.lib.units import cm
from reportlab.platypus import Paragraph, SimpleDocTemplate, Spacer, Table, TableStyle

STATION = "Station de pompage SP-Oulad Saleh (données fictives)"


def _texte(valeur) -> str:
    # Échappe les caractères spéciaux de ReportLab et garde les retours à la ligne
    t = str(valeur or "-").replace("&", "&amp;").replace("<", "&lt;").replace(">", "&gt;")
    return t.replace("\n", "<br/>")


def ticket_pdf(t: dict, equipement: dict | None = None) -> bytes:
    styles = getSampleStyleSheet()
    tampon = io.BytesIO()
    doc = SimpleDocTemplate(tampon, pagesize=A4, title=f"Ticket {t['id']}", author="MaintiDoc",
                            leftMargin=2 * cm, rightMargin=2 * cm, topMargin=2 * cm)
    eq = f"{t['equipement_id']}" + (f" - {equipement['type']} {equipement['modele']}" if equipement else "")
    lignes = [["N° du ticket", t["id"]], ["Équipement", eq], ["Statut", t["statut"]],
              ["Créé le", str(t["date_creation"]).replace("T", " à ")], ["Créé par", t["cree_par"]],
              ["Approuvé par", t.get("approuve_par") or "-"]]
    tableau = Table([[Paragraph(f"<b>{a}</b>", styles["BodyText"]), Paragraph(_texte(b), styles["BodyText"])]
                     for a, b in lignes], colWidths=[4.5 * cm, 12.5 * cm])
    tableau.setStyle(TableStyle([("GRID", (0, 0), (-1, -1), 0.5, colors.HexColor("#9CA3AF")),
                                 ("BACKGROUND", (0, 0), (0, -1), colors.HexColor("#E8F1FA")),
                                 ("VALIGN", (0, 0), (-1, -1), "MIDDLE")]))
    contenu = [Paragraph("MaintiDoc - Ticket de maintenance", styles["Title"]),
               Paragraph(STATION, styles["Italic"]), Spacer(1, 12),
               Paragraph(_texte(t["titre"]), styles["Heading2"]), tableau, Spacer(1, 14),
               Paragraph("Description", styles["Heading3"]), Paragraph(_texte(t["description"]), styles["BodyText"]),
               Spacer(1, 24),
               Paragraph(f"Ticket créé après approbation humaine, via le serveur MCP de maintenance. "
                         f"Fiche générée le {datetime.now():%d/%m/%Y à %H:%M}.", styles["Italic"])]
    doc.build(contenu)
    return tampon.getvalue()
