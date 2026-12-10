"""Git et références de rendu.

Une référence désigne un rendu à regarder ou comparer :
  - <brouillon>          un brouillon existant dans drafts/
  - <variante>           l'état actuel (arbre de travail) d'une variante
  - <variante>@<ref git> une variante à un commit, une branche… (ex. exemple-fr@main)
  - <variante>/vX.Y      une version publiée (tag), reconstruite à l'identique
"""
from __future__ import annotations

import json
import re
import shutil
import subprocess
import tarfile
import io
from dataclasses import dataclass
from pathlib import Path

from .assemble import Assembled, assemble, load_spec
from .render import render

CACHE = ".cv-cache"
DRAFTS = "drafts"


# --------------------------------------------------------------------------- git

def git(root: Path, *args, check=True) -> str:
    r = subprocess.run(["git", *args], cwd=root, capture_output=True, text=True)
    if check and r.returncode != 0:
        raise SystemExit(f"cv : git {' '.join(args)} a échoué : {r.stderr.strip()}")
    return r.stdout.strip()


def head(root: Path) -> str:
    return git(root, "rev-parse", "--short", "HEAD", check=False) or "?"


def is_dirty(root: Path) -> bool:
    return bool(git(root, "status", "--porcelain", check=False))


def resolve_commit(root: Path, ref: str) -> str | None:
    out = subprocess.run(["git", "rev-parse", "--verify", "--quiet", f"{ref}^{{commit}}"], cwd=root,
                         capture_output=True, text=True)
    return out.stdout.strip() or None


def parse_version(v: str) -> tuple:
    return tuple(int(x) for x in re.findall(r"\d+", str(v)))


def release_tags(root: Path, variant: str) -> list[str]:
    tags = git(root, "tag", "--list", f"{variant}/v*", check=False).split()
    return sorted(tags, key=lambda t: parse_version(t.split("/v", 1)[1]))


def fetch_tags(root: Path) -> bool:
    r = subprocess.run(["git", "fetch", "--quiet", "--tags", "origin"], cwd=root, capture_output=True,
                       text=True, timeout=60)
    return r.returncode == 0


def export_tree(root: Path, commit: str) -> Path:
    """Extrait les fichiers du dépôt à un commit donné (mis en cache, immuable)."""
    dest = root / CACHE / "trees" / commit
    if (dest / "variants").is_dir():
        return dest
    if dest.exists():
        shutil.rmtree(dest)
    dest.mkdir(parents=True)
    data = subprocess.run(["git", "archive", commit], cwd=root, capture_output=True, check=True).stdout
    with tarfile.open(fileobj=io.BytesIO(data)) as tf:
        tf.extractall(dest, filter="data")
    # Fichiers non versionnés utiles au rendu (photo dans assets/, coordonnées dans private/) :
    # repris de l'arbre courant
    for folder in ("assets", "private"):
        for extra in (root / folder).glob("*") if (root / folder).is_dir() else []:
            target = dest / folder / extra.name
            if extra.is_file() and not target.exists():
                target.parent.mkdir(parents=True, exist_ok=True)
                shutil.copy2(extra, target)
    return dest


# --------------------------------------------------------------------------- rendus

@dataclass
class Rendered:
    label: str
    kind: str              # draft | work | commit | release
    dir: Path
    pdf: Path
    doc: dict              # document RenderCV assemblé
    meta: dict
    pages: list


def _safe(label: str) -> str:
    return re.sub(r"[^A-Za-z0-9._-]+", "_", label)


def assemble_ref(root: Path, ref: str) -> tuple[Assembled, str, str | None]:
    """Assemble sans rendre. → (assemblage, type, commit)."""
    if re.fullmatch(r"[\w-]+/v\d+(\.\d+)*", ref):
        variant = ref.split("/v", 1)[0]
        commit = resolve_commit(root, ref)
        if not commit:
            raise SystemExit(f"cv : version publiée « {ref} » introuvable (essayer `git fetch --tags`).")
        tree = export_tree(root, commit)
        return assemble(tree, load_spec(tree, variant)), "release", commit
    if "@" in ref:
        variant, gref = ref.split("@", 1)
        commit = resolve_commit(root, gref)
        if not commit:
            raise SystemExit(f"cv : référence git « {gref} » introuvable.")
        tree = export_tree(root, commit)
        return assemble(tree, load_spec(tree, variant)), "commit", commit
    return assemble(root, load_spec(root, ref)), "work", None


def resolve(root: Path, ref: str) -> Rendered:
    """Retourne un rendu prêt à comparer (rend et met en cache si nécessaire)."""
    draft_dir = root / DRAFTS / ref
    if (draft_dir / "draft.yaml").exists():
        from .assemble import load_yaml
        info = load_yaml(draft_dir / "draft.yaml")
        pdf = draft_dir / info["files"]["pdf"]
        doc = load_yaml(draft_dir / info["files"]["yaml"])
        pages = sorted((draft_dir / "pages").glob("page-*.png"), key=lambda p: int(p.stem.split("-")[1]))
        return Rendered(ref, "draft", draft_dir, pdf, doc, info.get("meta", {}), pages)

    asm, kind, commit = assemble_ref(root, ref)
    out = root / CACHE / "refs" / _safe(ref if kind == "work" else f"{ref}-{commit[:10]}")
    info_file = out / "info.json"
    if kind != "work" and info_file.exists():          # versions publiées et commits : immuables
        info = json.loads(info_file.read_text())
        pages = [out / p for p in info["pages"]]
        return Rendered(ref, kind, out, out / info["pdf"], asm.doc, asm.meta, pages)
    tree = export_tree(root, commit) if commit else root
    files = render(tree, asm, out, docx=False, pages=True)
    info_file.write_text(json.dumps({"pdf": files["pdf"].name,
                                     "pages": [str(p.relative_to(out)) for p in files["pages"]]}))
    return Rendered(ref, kind, out, files["pdf"], asm.doc, asm.meta, files["pages"])
