from cvtool import ats

DOC = {"cv": {
    "name": "Camille Martin", "email": "camille.martin@example.com", "phone": "+33 6 00 00 00 00",
    "sections": {
        "Profil": ["Ingénieure backend avec six ans d'expérience sur des API Python."],
        "Expérience professionnelle": [
            {"company": "Entrepôts du Rhône", "position": "Ingénieure", "start_date": "2022-03",
             "highlights": ["**API de suivi** : refonte en FastAPI et PostgreSQL."]},
            {"company": "Boutique Exemple", "position": "Développeuse", "start_date": "2019-01",
             "highlights": ["**Paiement** : intégration de deux prestataires."]},
        ],
        "Compétences": [{"label": "Langages", "details": "Python, SQL, Bash"}],
    }}}

GOOD = """Camille Martin
 camille.martin@example.com  +33 6 00 00 00 00
Profil
Ingénieure backend avec six ans d’expérience sur des API Python.
Expérience professionnelle
Entrepôts du Rhône  mars 2022 – aujourd’hui
Ingénieure
• API de suivi : refonte en FastAPI et PostgreSQL.
Boutique Exemple  janv. 2019 – févr. 2022
Développeuse
• Paiement : intégration de deux prestataires.
Compétences
Langages : Python, SQL, Bash
""" + "remplissage " * 20

# Mise en page en colonnes mal lue : la barre latérale (compétences) s'intercale dans l'expérience
BAD = GOOD.replace("Compétences\nLangages : Python, SQL, Bash\n", "").replace(
    "Expérience professionnelle\n", "Compétences\nLangages : Python, SQL, Bash\nExpérience professionnelle\n")


def _sev(findings, check):
    return {f.severity for f in findings if f.check == check}


def test_texte_bien_lu():
    exp = ats.expected_from_doc(DOC)
    findings, cov = ats.check_text(GOOD, exp, "test")
    assert cov == 1.0
    assert not [f for f in findings if f.severity == "error"]
    assert _sev(findings, "caractères") == {"warning"}            # icône en caractère privé


def test_ordre_de_lecture_casse():
    findings, _ = ats.check_text(BAD, ats.expected_from_doc(DOC), "test")
    assert "error" in _sev(findings, "ordre de lecture")


def test_coordonnees_absentes_et_couverture():
    text = GOOD.replace("+33 6 00 00 00 00", "").replace("refonte en FastAPI et PostgreSQL", "")
    findings, cov = ats.check_text(text, ats.expected_from_doc(DOC), "test")
    assert "error" in _sev(findings, "coordonnées")
    assert cov < 1.0 and _sev(findings, "couverture")


def test_pdf_image():
    findings, cov = ats.check_text("   ", ats.expected_from_doc(DOC), "test")
    assert cov == 0.0 and _sev(findings, "couche texte") == {"error"}


def test_normalisation():
    assert ats.normalize("ﬁchier – test A") == "fichier - test a"
    assert ats.wordify("**API** (FORGE) : conception") == " api forge conception "
