"""Brouillons : rendus locaux, nommés, jetables (drafts/ est ignoré par Git)."""
from __future__ import annotations

import datetime as dt
import shutil
from dataclasses import replace
from pathlib import Path

from . import ats
from .assemble import Spec, assemble, design_name, dump_yaml, load_yaml
from .refs import DRAFTS, _safe, head, is_dirty
from .render import render


def default_name(spec: Spec, base: Spec) -> str:
    parts = [spec.variant, f"theme-{spec.theme}" if spec.theme else design_name(spec.design)]
    parts.append(spec.colors if isinstance(spec.colors, str) else ("custom" if spec.colors else "sans-couleur"))
    if sorted(spec.tags) != sorted(base.tags):
        parts.append("tags-" + "-".join(spec.tags))
    if spec.photo != base.photo:
        parts.append("photo" if spec.photo else "sans-photo")
    if spec.public:
        parts.append("public")
    return _safe("__".join(parts))


def create(root: Path, base: Spec, *, design=None, colors=None, tags=None, add_tags=None, photo=None,
           no_photo=False, theme=None, name=None, public=False, command: str = "") -> dict:
    spec = replace(base)
    spec.public = public
    if design:
        spec.design = design
    if theme:
        spec.theme = theme
    if colors:
        spec.colors = colors
    if tags is not None:
        spec.tags = tags
    if add_tags:
        spec.tags = list(dict.fromkeys(spec.tags + add_tags))
    if photo:
        spec.photo = photo
    if no_photo:
        spec.photo = None
    name = _safe(name) if name else default_name(spec, base)

    out = root / DRAFTS / name
    if out.exists():
        shutil.rmtree(out)        # régénérer un brouillon = le refaire entièrement
    asm = assemble(root, spec)
    files = render(root, asm, out, docx=True, pages=True)
    rep = ats.check_pdf(files["pdf"], asm.doc, max_pages=spec.max_pages, text_dir=out / "ats")
    ats.write(rep, out, name)
    info = {
        "name": name,
        "created": dt.datetime.now().isoformat(timespec="seconds"),
        "command": command,
        "commit": head(root),
        "uncommitted_changes": is_dirty(root),
        "meta": asm.meta,
        "files": {k: v.name for k, v in files.items() if k in ("pdf", "docx", "yaml", "md")},
        "pages": len(files["pages"]),
        "ats": {"status": rep.status, "errors": rep.errors, "warnings": rep.warnings},
    }
    (out / "draft.yaml").write_text(dump_yaml(info), encoding="utf-8")
    return {"name": name, "dir": str(out), "pdf": str(files["pdf"]), "pages": len(files["pages"]),
            "first_page": str(files["pages"][0]), "meta": asm.meta, "ats": info["ats"]}


def list_drafts(root: Path) -> list[dict]:
    out = []
    for d in sorted((root / DRAFTS).glob("*/draft.yaml")) if (root / DRAFTS).is_dir() else []:
        info = load_yaml(d)
        m = info.get("meta", {})
        out.append({"name": info["name"], "created": info.get("created"), "variant": m.get("variant"),
                    "design": m.get("design"), "colors": m.get("colors"), "pages": info.get("pages"),
                    "commit": info.get("commit"), "uncommitted_changes": info.get("uncommitted_changes")})
    return out


def prune(root: Path, older_than_days: int | None, everything: bool = False) -> list[str]:
    removed = []
    base = root / DRAFTS
    if not base.is_dir():
        return removed
    limit = dt.datetime.now() - dt.timedelta(days=older_than_days or 0)
    for d in sorted(base.iterdir()):
        if not d.is_dir():
            continue
        mtime = dt.datetime.fromtimestamp(d.stat().st_mtime)
        if everything or mtime < limit:
            shutil.rmtree(d)
            removed.append(d.name)
    return removed
