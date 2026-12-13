"""Vérification ATS : ce qu'un logiciel de recrutement lit réellement dans le PDF.

Un ATS commence toujours par extraire le texte du PDF, avec des bibliothèques comparables à celles-ci.
On extrait donc le texte avec plusieurs moteurs, puis on vérifie, en le comparant au contenu attendu :

  - couche texte    : le PDF contient bien du texte (pas une image)
  - coordonnées     : nom, e-mail et téléphone retrouvés, et en début de document
  - couverture      : part des mots du CV effectivement extraits
  - ordre de lecture: titres de section et entrées (entreprises, écoles) lus dans l'ordre du document
  - intégrité       : chaque entrée suivie de ses propres puces, sans contenu d'une autre zone intercalé
  - dates           : l'année de chaque entrée lue à proximité de celle-ci
  - caractères      : icônes extraites en caractères privés, ligatures, caractères de remplacement
  - longueur        : nombre de pages (si `max_pages:` est défini dans la variante)

Gravité : `error` (un ATS risque de mal lire le CV), `warning` (à surveiller), `info`.
"""
from __future__ import annotations

import json
import re
import shutil
import subprocess
import unicodedata
from dataclasses import asdict, dataclass, field
from pathlib import Path

PUA = re.compile(r"[-\U000f0000-\U000ffffd]")
LIGATURES = re.compile(r"[ﬀ-ﬆ]")
DASHES = re.compile(r"[‐-―−⁃]")
SPACES = re.compile(r"[  -​  　]")
MD_LINK = re.compile(r"\[([^\]]+)\]\([^)]+\)")
MARKERS = re.compile(r"⟦(?:\\?/|[a-z]*)⟧?|⟧")  # repères de gabarit, même tronqués
WORD = re.compile(r"[^\W_]{3,}", re.UNICODE)

# Titres de section que les ATS reconnaissent couramment (FR / EN), normalisés.
STANDARD_HEADINGS = {
    "profil", "résumé", "à propos", "expérience", "expériences", "expérience professionnelle",
    "expériences professionnelles", "parcours professionnel", "formation", "formations", "éducation",
    "compétences", "compétences techniques", "certifications", "langues", "centres d'intérêt",
    "projets", "publications", "bénévolat",
    "summary", "profile", "about", "experience", "work experience", "professional experience",
    "employment history", "education", "skills", "technical skills", "certifications", "languages",
    "interests", "projects", "publications", "volunteering",
}
ENGINES = ("pdftotext", "pdfminer", "pdfium")


# --------------------------------------------------------------------------- extraction

def _pdfium(pdf: Path) -> str:
    import pypdfium2 as pdfium

    doc = pdfium.PdfDocument(str(pdf))
    try:
        return "\n\f".join(doc[i].get_textpage().get_text_range() for i in range(len(doc)))
    finally:
        doc.close()


def _pdfminer(pdf: Path) -> str:
    from pdfminer.high_level import extract_text

    return extract_text(str(pdf))


def _pdftotext(pdf: Path) -> str:
    return subprocess.run(["pdftotext", "-enc", "UTF-8", str(pdf), "-"], capture_output=True, text=True,
                          check=True).stdout


def available_engines() -> list[str]:
    out = []
    if shutil.which("pdftotext"):
        out.append("pdftotext")
    try:
        import pdfminer  # noqa: F401
        out.append("pdfminer")
    except ImportError:
        pass
    out.append("pdfium")
    return out


def extract(pdf: Path, engine: str) -> str:
    return {"pdfium": _pdfium, "pdfminer": _pdfminer, "pdftotext": _pdftotext}[engine](pdf)


def page_count(pdf: Path) -> int:
    import pypdfium2 as pdfium

    doc = pdfium.PdfDocument(str(pdf))
    n = len(doc)
    doc.close()
    return n


# --------------------------------------------------------------------------- normalisation

def normalize(text: str) -> str:
    """Forme comparable : ligatures dépliées, tirets et espaces unifiés, sans icônes, minuscules."""
    text = PUA.sub(" ", text)
    text = unicodedata.normalize("NFKC", text)
    text = text.replace("­", "")                       # tiret conditionnel
    text = re.sub(r"-\s*\n\s*(?=[a-zà-ÿ])", "", text)        # coupure de mot en fin de ligne
    text = DASHES.sub("-", SPACES.sub(" ", text))
    text = text.replace("’", "'").replace("‘", "'")
    return re.sub(r"\s+", " ", text).strip().casefold()


def wordify(text: str) -> str:
    """Suite de mots séparés par une espace : la ponctuation et la mise en page ne comptent plus."""
    return " ".join(re.findall(r"[^\W_]+", normalize(strip_markup(text)))).join("  ")


def strip_markup(text) -> str:
    text = MARKERS.sub("", str(text))
    text = MD_LINK.sub(r"\1", text)
    return re.sub(r"[*_`#]", "", text)


def words(text: str) -> list[str]:
    return WORD.findall(normalize(strip_markup(text)))


def digits(text: str) -> str:
    return re.sub(r"\D", "", str(text))


# --------------------------------------------------------------------------- contenu attendu

@dataclass
class Entry:
    section: str
    key: str                 # entreprise, école, libellé…
    first_line: str          # début de la première puce (pour l'intégrité)
    year: str | None


@dataclass
class Expected:
    name: str | None
    email: str | None
    phone: str | None
    sections: list[str]
    entries: list[Entry]
    texts: list[str]


def _text_fields(e) -> list[str]:
    if isinstance(e, str):
        return [e]
    out = []
    for k, v in e.items():
        if k in ("tags", "url", "start_date", "end_date", "date"):
            continue
        if isinstance(v, str):
            out.append(v)
        elif isinstance(v, list):
            out += [x for x in v if isinstance(x, str)]
    return out


def expected_from_doc(doc: dict) -> Expected:
    cv = doc.get("cv", {})
    sections, entries, texts = [], [], []
    for f in ("name", "headline", "location", "email"):
        if cv.get(f):
            texts.append(cv[f])
    for c in cv.get("custom_connections") or []:
        texts.append(c.get("placeholder", ""))
    for title, items in (cv.get("sections") or {}).items():
        sections.append(title)
        texts.append(title)
        for e in items:
            texts += _text_fields(e)
            if not isinstance(e, dict):
                continue
            key = e.get("company") or e.get("institution") or e.get("name")
            if not key:
                continue
            first = (e.get("highlights") or [e.get("summary") or ""])[0]
            date = str(e.get("start_date") or e.get("end_date") or e.get("date") or "")
            year = m[0] if (m := re.search(r"\b(19|20)\d{2}\b", date)) else None
            entries.append(Entry(title, strip_markup(key), " ".join(wordify(first).split()[:6]), year))
    return Expected(cv.get("name"), cv.get("email"), cv.get("phone"), sections, entries, texts)


# --------------------------------------------------------------------------- contrôles

@dataclass
class Finding:
    severity: str
    check: str
    message: str
    engine: str | None = None


@dataclass
class Report:
    pdf: str
    pages: int
    engines: list[str]
    findings: list[Finding] = field(default_factory=list)
    coverage: dict = field(default_factory=dict)

    @property
    def errors(self) -> int:
        return sum(f.severity == "error" for f in self.findings)

    @property
    def warnings(self) -> int:
        return sum(f.severity == "warning" for f in self.findings)

    @property
    def status(self) -> str:
        return "error" if self.errors else "warning" if self.warnings else "ok"

    def to_dict(self) -> dict:
        return {**asdict(self), "status": self.status, "errors": self.errors, "warnings": self.warnings}


def _find(hay: str, needle: str, start: int = 0) -> int:
    """Cherche une suite de mots entiers dans un texte « wordifié »."""
    return hay.find(wordify(needle), start) if needle and wordify(needle).strip() else -1


def check_text(raw: str, exp: Expected | None, engine: str) -> tuple[list[Finding], float | None]:
    out: list[Finding] = []
    add = lambda sev, chk, msg: out.append(Finding(sev, chk, msg, engine))  # noqa: E731
    text = normalize(raw)

    if len(text) < 200:
        add("error", "couche texte", f"seulement {len(text)} caractères extraits : PDF image ou police non extractible")
        return out, 0.0
    if n := len(PUA.findall(raw)):
        add("warning", "caractères", f"{n} icône(s) extraite(s) en caractères privés (U+E000–F8FF) : du bruit "
                                     "autour des coordonnées ; préférer des libellés texte pour la version ATS")
    if n := raw.count("�"):
        add("error", "caractères", f"{n} caractère(s) illisible(s) (U+FFFD) : police mal encodée")
    if n := len(LIGATURES.findall(raw)):
        add("info", "caractères", f"{n} ligature(s) typographique(s) (ﬁ, ﬂ…) : dépliées par la plupart des ATS")

    flat_text = wordify(raw)
    # coordonnées : présentes, et dans le premier quart du texte
    head = max(len(flat_text) // 4, 400)
    if exp:
        for label, value in (("nom", exp.name), ("e-mail", exp.email)):
            if not value:
                continue
            pos = _find(flat_text, value)
            if pos < 0:
                add("error", "coordonnées", f"{label} introuvable dans le texte extrait : « {value} »")
            elif pos > head:
                add("warning", "coordonnées", f"{label} lu tardivement (caractère {pos} sur {len(flat_text)})")
        if exp.phone:
            want = digits(exp.phone)[-9:]
            flat = digits(text)
            if want not in flat:
                add("error", "coordonnées", "téléphone introuvable dans le texte extrait")
            elif want not in digits(flat_text[:head]):
                add("warning", "coordonnées", "téléphone lu tardivement (hors du début du document)")
    else:
        if not re.search(r"[\w.+-]+@[\w-]+\.\w+", text[:head]):
            add("warning", "coordonnées", "aucune adresse e-mail en début de document")

    if not exp:
        return out, None

    # couverture des mots
    want = [w for t in exp.texts for w in words(t)]
    got = set(WORD.findall(text))
    missing = sorted({w for w in want if w not in got})
    coverage = 1 - (sum(w not in got for w in want) / len(want)) if want else 1.0
    if coverage < 0.90:
        add("error", "couverture", f"{coverage:.0%} des mots du CV extraits ; manquants : {', '.join(missing[:15])}")
    elif coverage < 0.98:
        add("warning", "couverture", f"{coverage:.1%} des mots extraits ; manquants : {', '.join(missing[:15])}")

    # titres de section : reconnus, puis lus dans l'ordre
    for s in exp.sections:
        if normalize(s) not in STANDARD_HEADINGS:
            add("info", "titres", f"titre « {s} » peu standard : un ATS peut ne pas classer cette section")
    pos, order_ok = 0, True
    for s in exp.sections:
        p = _find(flat_text, s, pos)
        if p < 0:
            order_ok = False
            where = "absent" if _find(flat_text, s) < 0 else "lu hors de l'ordre du document"
            add("error", "ordre de lecture", f"titre de section « {s} » {where}")
        else:
            pos = p

    # entrées : ordre, intégrité (puces juste après l'entrée), dates à proximité
    anchors = []
    pos = 0
    for e in exp.entries:
        p = _find(flat_text, e.key, pos)
        if p < 0:
            if order_ok:
                add("error", "ordre de lecture", f"« {e.key} » ({e.section}) lu hors de l'ordre du document")
            anchors.append(None)
            continue
        anchors.append(p)
        pos = p
    for i, (e, p) in enumerate(zip(exp.entries, anchors)):
        if p is None:
            continue
        nxt = next((q for q in anchors[i + 1:] if q is not None), len(flat_text))
        if e.first_line:
            q = flat_text.find(f" {e.first_line} ", p)
            if q < 0 or q > nxt:
                add("warning", "intégrité", f"« {e.key} » : sa première puce n'est pas lue juste après l'entrée")
            elif q - p > 600:
                add("warning", "intégrité", f"« {e.key} » : {q - p} caractères d'un autre contenu avant ses puces")
        if e.year and e.year not in flat_text[max(0, p - 250): p + 450]:
            add("warning", "dates", f"« {e.key} » : année {e.year} non lue à proximité de l'entrée")
    return out, round(coverage, 4)


def _merge(findings: list[Finding], engines: list[str]) -> list[Finding]:
    """Un même constat sur plusieurs moteurs n'est listé qu'une fois, avec les moteurs concernés."""
    merged: dict[tuple, Finding] = {}
    for f in findings:
        k = (f.severity, f.check, f.message)
        if k in merged:
            merged[k].engine += f", {f.engine}"
        else:
            merged[k] = Finding(f.severity, f.check, f.message, f.engine)
    for f in merged.values():
        if f.engine and len(f.engine.split(", ")) == len(engines):
            f.engine = "tous"
    order = {"error": 0, "warning": 1, "info": 2}
    return sorted(merged.values(), key=lambda f: (order[f.severity], f.check))


def check_pdf(pdf: Path, doc: dict | None = None, *, max_pages: int | None = None,
              engines: list[str] | None = None, text_dir: Path | None = None) -> Report:
    engines = engines or available_engines()
    exp = expected_from_doc(doc) if doc else None
    rep = Report(pdf=str(pdf), pages=page_count(pdf), engines=engines)
    found: list[Finding] = []
    for eng in engines:
        try:
            raw = extract(pdf, eng)
        except Exception as exc:  # un moteur défaillant ne doit pas masquer les autres
            found.append(Finding("warning", "extraction", f"échec de l'extraction : {exc}", eng))
            continue
        if text_dir:
            text_dir.mkdir(parents=True, exist_ok=True)
            (text_dir / f"{eng}.txt").write_text(raw, encoding="utf-8")
        f, cov = check_text(raw, exp, eng)
        found += f
        if cov is not None:
            rep.coverage[eng] = cov
    if max_pages and rep.pages > max_pages:
        found.append(Finding("error", "longueur", f"{rep.pages} pages pour {max_pages} maximum", "tous"))
    rep.findings = _merge(found, engines)
    return rep


# --------------------------------------------------------------------------- rapport

ICONS = {"error": "✗", "warning": "!", "info": "·"}


def to_text(rep: Report, title: str = "") -> str:
    head = f"ATS {title} : {rep.status.upper()} — {rep.errors} erreur(s), {rep.warnings} avertissement(s)"
    cov = ", ".join(f"{k} {v:.1%}" for k, v in rep.coverage.items())
    lines = [head, f"  {rep.pages} page(s) · moteurs : {', '.join(rep.engines)}" + (f" · couverture : {cov}" if cov else "")]
    for f in rep.findings:
        lines.append(f"  {ICONS[f.severity]} [{f.check}] {f.message}" + (f"  ({f.engine})" if f.engine else ""))
    return "\n".join(lines)


def to_markdown(rep: Report, title: str = "") -> str:
    cov = " · ".join(f"{k} {v:.1%}" for k, v in rep.coverage.items()) or "—"
    md = [f"# Vérification ATS {title}".rstrip(), "",
          f"**Statut : {rep.status.upper()}** — {rep.errors} erreur(s), {rep.warnings} avertissement(s)  ",
          f"{rep.pages} page(s) · moteurs : {', '.join(rep.engines)} · couverture des mots : {cov}", ""]
    if rep.findings:
        md += ["| Gravité | Contrôle | Constat | Moteurs |", "|---|---|---|---|"]
        md += [f"| {f.severity} | {f.check} | {f.message.replace('|', '/')} | {f.engine or ''} |" for f in rep.findings]
    else:
        md.append("Aucun constat.")
    md += ["", "Textes extraits : `ats/<moteur>.txt` (ce que lit un ATS)."]
    return "\n".join(md) + "\n"


def write(rep: Report, out_dir: Path, title: str = "") -> None:
    out_dir.mkdir(parents=True, exist_ok=True)
    (out_dir / "ats-report.md").write_text(to_markdown(rep, title), encoding="utf-8")
    (out_dir / "ats-report.json").write_text(json.dumps(rep.to_dict(), ensure_ascii=False, indent=2), encoding="utf-8")
