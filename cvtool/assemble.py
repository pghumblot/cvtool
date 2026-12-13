"""Assemblage : master (filtré par tags) + variante + design + palette + locale → document RenderCV.

Les trois axes du dépôt :
  - contenu : content/master.<langue>.yaml (éléments tagués)
  - forme   : config/designs/<design>.yaml (versionnés via meta.version) + config/palettes.yaml
  - cible   : variants/<variante>.yaml (choisit tags, design, palette, photo)
  - contact : private/contact.yaml (ignoré par Git) fusionné dans l'en-tête ; `--public` le remplace

Les fichiers de forme (designs, palettes, locale, modèle Word) sont cherchés d'abord dans le dépôt du CV,
puis dans les valeurs par défaut fournies avec l'outil (cvtool/defaults/).
"""
from __future__ import annotations

import copy
import os
from dataclasses import dataclass, field
from pathlib import Path

import yaml

DEFAULTS = Path(__file__).parent / "defaults"
LOCALES = {"fr": "config/locale.fr.yaml", "en": None}
DEFAULT_DESIGN = "classic"
CONTACT_FILE = "private/contact.yaml"
CONTACT_KEYS = ("name", "email", "phone", "location", "website")


def resource(root: Path, rel: str) -> Path | None:
    """Fichier du dépôt s'il existe, sinon celui fourni par l'outil, sinon None."""
    for base in (root, DEFAULTS):
        if (base / rel).exists():
            return base / rel
    return None


def find_root(start: Path | None = None) -> Path:
    """Racine du dépôt : variable CV_ROOT, sinon premier parent contenant variants/ et content/."""
    if os.environ.get("CV_ROOT"):
        return Path(os.environ["CV_ROOT"]).resolve()
    p = (start or Path.cwd()).resolve()
    for d in [p, *p.parents]:
        if (d / "variants").is_dir() and (d / "content").is_dir():
            return d
    raise SystemExit("cv : racine du dépôt introuvable (dossiers variants/ et content/).")


def load_yaml(path: Path):
    return yaml.safe_load(path.read_text(encoding="utf-8"))


def dump_yaml(data) -> str:
    return yaml.safe_dump(data, allow_unicode=True, sort_keys=False, width=1000)


# --------------------------------------------------------------------------- tags

def keep(item, tags) -> bool:
    """Un élément sans tags est toujours gardé ; sinon il faut au moins un tag commun."""
    item_tags = item.get("tags") if isinstance(item, dict) else None
    return not item_tags or bool(set(item_tags) & set(tags))


def clean(item, tags):
    """Retire les éléments hors variante et la clé interne `tags`."""
    if isinstance(item, list):
        out = []
        for x in item:
            if not keep(x, tags):
                continue
            x = clean(x, tags)
            if isinstance(x, dict) and set(x) == {"text"}:  # {text: …, tags: […]} → chaîne
                x = x["text"]
            out.append(x)
        return out
    if isinstance(item, dict):
        return {k: clean(v, tags) for k, v in item.items() if k != "tags"}
    return item


# --------------------------------------------------------------------------- variantes

@dataclass
class Spec:
    """Tout ce qui définit un rendu. Une variante en fournit un ; un brouillon le surcharge."""
    variant: str
    master: str
    language: str = "fr"
    tags: list = field(default_factory=list)
    version: str | None = None
    output_name: str = "CV"
    overrides: dict = field(default_factory=dict)
    design: str = DEFAULT_DESIGN
    colors: object = None          # nom de palette, ou dict de couleurs RenderCV
    photo: str | None = None
    theme: str | None = None       # essai d'un thème RenderCV brut (ignore le design)
    max_pages: int | None = None   # contrôlé par la vérification ATS
    public: bool = False           # coordonnées remplacées (bloc `public:` de private/contact.yaml)


def list_variants(root: Path) -> list[str]:
    return sorted(p.stem for p in (root / "variants").glob("*.yaml") if not p.stem.startswith("_"))


def load_spec(root: Path, variant: str) -> Spec:
    path = root / "variants" / f"{variant}.yaml"
    if not path.exists():
        raise SystemExit(f"cv : variante inconnue « {variant} » (voir `cv list`).")
    v = load_yaml(path) or {}
    return Spec(
        variant=variant, master=v["master"], language=v.get("language", "fr"),
        tags=list(v.get("tags") or []), version=str(v["version"]) if v.get("version") else None,
        output_name=v.get("output_name", f"CV_{variant}"), overrides=v.get("overrides") or {},
        design=v.get("design", DEFAULT_DESIGN), colors=v.get("colors"), photo=v.get("photo"),
        theme=v.get("theme"), max_pages=v.get("max_pages"),
    )


# --------------------------------------------------------------------------- contact

def load_contact(root: Path) -> dict | None:
    path = root / CONTACT_FILE
    return (load_yaml(path) or {}) if path.exists() else None


def apply_contact(cv: dict, contact: dict | None, public: bool) -> str:
    """Fusionne les coordonnées privées dans l'en-tête. → origine retenue (traçabilité)."""
    if public:
        pub = (contact or {}).get("public") or {}
        for k in ("email", "phone", "location", "website"):
            cv.pop(k, None)
        cv.update({k: v for k, v in pub.items() if k in CONTACT_KEYS and v})
        return "public"
    if contact is None:
        return "master"           # ancien format : coordonnées écrites dans le master
    cv.update({k: v for k, v in contact.items() if k in CONTACT_KEYS and v})
    return "private"


# --------------------------------------------------------------------------- forme

def design_path(root: Path, design: str) -> Path:
    """Accepte un nom court (« hybride-gauche ») ou un chemin (ancien format)."""
    p = root / design
    if design.endswith(".yaml") and p.exists():
        return p
    p = resource(root, f"config/designs/{design}.yaml")
    if p:
        return p
    if design.endswith("design.yaml") and (p := resource(root, "config/designs/classic.yaml")):
        return p  # compatibilité avec les anciennes versions
    raise SystemExit(f"cv : design inconnu « {design} » (voir `cv list`).")


def design_name(design: str) -> str:
    return Path(design).stem if design.endswith(".yaml") else design


def list_designs(root: Path) -> list[dict]:
    found: dict[str, dict] = {}
    for source, base in (("outil", DEFAULTS), ("dépôt", root)):   # le dépôt l'emporte
        for p in sorted((base / "config" / "designs").glob("*.yaml")):
            meta = (load_yaml(p) or {}).get("meta") or {}
            found[p.stem] = {"name": p.stem, "version": meta.get("version", 1),
                             "description": meta.get("description", ""), "source": source}
    return [found[k] for k in sorted(found)]


def list_palettes(root: Path) -> dict:
    out = {}
    for base in (DEFAULTS, root):                                  # le dépôt l'emporte
        path = base / "config" / "palettes.yaml"
        if path.exists():
            out.update((load_yaml(path) or {}).get("palettes", {}))
    return out


def resolve_colors(root: Path, colors) -> tuple[dict, str | None, str | None]:
    """→ (couleurs RenderCV, couleur des entreprises, nom de palette)."""
    if not colors:
        return {}, None, None
    palette_name = None
    if isinstance(colors, str):
        palettes = list_palettes(root)
        if colors not in palettes:
            raise SystemExit(f"cv : palette inconnue « {colors} » (voir `cv list`).")
        palette_name, colors = colors, palettes[colors]
        if isinstance(colors, str):
            colors = {"name": colors}
    main = colors.get("name")
    rcv = {k: colors.get(k, main) for k in ("name", "headline", "section_titles", "links") if colors.get(k, main)}
    for k, val in colors.items():  # autres clés RenderCV éventuelles (body, connections…)
        if k not in rcv and k != "company":
            rcv[k] = val
    return rcv, colors.get("company", main), palette_name


# --------------------------------------------------------------------------- assemblage

@dataclass
class Assembled:
    doc: dict          # document RenderCV complet (cv + design + locale)
    spec: Spec
    company_color: str
    meta: dict         # traçabilité : design, version du design, palette, tags…


def assemble(root: Path, spec: Spec) -> Assembled:
    master = load_yaml(root / spec.master)
    cv = copy.deepcopy(master["cv"])
    tags = spec.tags

    sections = {name: clean(entries, tags) for name, entries in cv["sections"].items()}
    cv["sections"] = {k: v for k, v in sections.items() if v}
    conns = [
        {"placeholder": c["text"], "url": None, "fontawesome_icon": c.get("icon", "circle-info")}
        for c in cv.get("custom_connections", []) if keep(c, tags)
    ]
    cv.pop("custom_connections", None)
    if conns:
        cv["custom_connections"] = conns
    contact_source = apply_contact(cv, load_contact(root), spec.public)
    # Après les coordonnées : une variante peut retirer un champ (`location: null`) ou le remplacer.
    for k, v in (spec.overrides or {}).items():
        if v is None:
            cv.pop(k, None)
        else:
            cv[k] = v
    if spec.photo and (root / spec.photo).exists():
        cv["photo"] = str((root / spec.photo).resolve())

    if spec.theme:
        design_doc, dmeta = {"design": {"theme": spec.theme, "page": {"size": "a4"}}}, {"version": 1}
    else:
        raw = load_yaml(design_path(root, spec.design))
        design_doc, dmeta = {"design": copy.deepcopy(raw["design"])}, raw.get("meta") or {"version": 1}
    rcv_colors, company_color, palette_name = resolve_colors(root, spec.colors)
    if rcv_colors:
        design_doc["design"].setdefault("colors", {}).update(rcv_colors)
    company_color = company_color or design_doc["design"].get("colors", {}).get("name", "rgb(0, 0, 0)")

    doc = {"cv": cv, **design_doc}
    locale = LOCALES.get(spec.language)
    if locale and (lp := resource(root, locale)):
        doc.update(load_yaml(lp))

    from . import __version__
    meta = {
        "variant": spec.variant, "version": spec.version, "tags": tags, "contact": contact_source,
        "cvtool": __version__, "max_pages": spec.max_pages,
        "design": spec.theme and f"theme:{spec.theme}" or design_name(spec.design),
        "design_version": dmeta.get("version", 1),
        "colors": palette_name or ("custom" if spec.colors else None),
        "company_color": company_color, "photo": bool(cv.get("photo")), "language": spec.language,
    }
    return Assembled(doc=doc, spec=spec, company_color=company_color, meta=meta)
