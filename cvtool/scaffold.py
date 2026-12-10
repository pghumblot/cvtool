"""`cv init` : crée un dépôt de CV à partir du modèle fictif fourni avec l'outil."""
from __future__ import annotations

import shutil
from pathlib import Path

TEMPLATE = Path(__file__).parent / "defaults" / "project"
# Noms neutres dans le package (un .gitignore ou un dossier private/ seraient exclus du wheel)
RENAMES = {"gitignore": ".gitignore", "_private": "private", "_github": ".github"}


def _target(rel: Path) -> Path:
    return Path(*[RENAMES.get(part, part) for part in rel.parts])


def init(dest: Path, force: bool = False) -> dict:
    dest = dest.resolve()
    files = [p for p in TEMPLATE.rglob("*") if p.is_file() and "__pycache__" not in p.parts]
    clashes = [str(_target(p.relative_to(TEMPLATE))) for p in files if (dest / _target(p.relative_to(TEMPLATE))).exists()]
    if clashes and not force:
        raise SystemExit(f"cv init : fichiers déjà présents ({', '.join(clashes[:5])}…). Utiliser --force.")
    written = []
    for p in files:
        rel = _target(p.relative_to(TEMPLATE))
        (dest / rel).parent.mkdir(parents=True, exist_ok=True)
        shutil.copy2(p, dest / rel)
        written.append(str(rel))
    return {"dir": str(dest), "files": sorted(written)}
