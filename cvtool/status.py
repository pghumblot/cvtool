"""Publication : état des variantes par rapport à leurs versions publiées, et préparation d'une version."""
from __future__ import annotations

import datetime as dt
import re
from pathlib import Path

from .assemble import assemble, list_variants, load_spec
from .compare import content_diff, design_diff, settings_diff
from .refs import assemble_ref, is_dirty, parse_version, release_tags


def variant_status(root: Path, variant: str) -> dict:
    spec = load_spec(root, variant)
    tags = release_tags(root, variant)
    latest = tags[-1] if tags else None
    current = assemble(root, spec)
    res = {"variant": variant, "version": spec.version, "published": [t.split("/v", 1)[1] for t in tags],
           "latest": latest, "design": current.meta["design"], "design_version": current.meta["design_version"],
           "colors": current.meta["colors"], "content_changes": [], "design_changes": [], "settings_changes": []}
    if spec.version and f"{variant}/v{spec.version}" not in tags:
        res["state"] = "pending"            # version incrémentée, pas encore publiée
        res["message"] = f"v{spec.version} prête : sera publiée au prochain push sur main"
        if not latest:
            return res
    elif not latest:
        res["state"] = "never"
        res["message"] = "jamais publiée (ajouter `version:` puis pousser)"
        return res
    published, _, _ = assemble_ref(root, latest)
    res["content_changes"] = content_diff(published.doc, current.doc)
    res["design_changes"] = design_diff(published.doc, current.doc)
    res["settings_changes"] = settings_diff(published.meta, current.meta)
    if res.get("state") != "pending":
        changed = bool(res["content_changes"] or res["design_changes"] or res["settings_changes"])
        res["state"] = "changed" if changed else "up-to-date"
        res["message"] = (f"modifiée depuis {latest} : {len(res['content_changes'])} changement(s) de contenu, "
                          f"{len(res['design_changes']) + len(res['settings_changes'])} de forme — à publier"
                          if changed else f"à jour ({latest})")
    return res


def all_status(root: Path, variants: list[str] | None = None) -> list[dict]:
    return [variant_status(root, v) for v in (variants or list_variants(root))]


def next_version(current: str | None, published: list[str], major: bool) -> str:
    if not current and not published:
        return "1.0"
    base = max([parse_version(v) for v in published] + ([parse_version(current)] if current else []) or [(1, 0)])
    maj, minor = (base + (0,))[:2]
    return f"{maj + 1}.0" if major else f"{maj}.{minor + 1}"


def bump(root: Path, variant: str, message: str, major: bool = False, allow_dirty: bool = False) -> dict:
    if is_dirty(root) and not allow_dirty:
        raise SystemExit("cv : modifications non commitées. Committer d'abord (la version doit figer un état connu).")
    st = variant_status(root, variant)
    if st["state"] == "pending":
        raise SystemExit(f"cv : {variant} a déjà une version en attente (v{st['version']}). Pousser d'abord.")
    if st["state"] == "up-to-date":
        raise SystemExit(f"cv : {variant} est identique à {st['latest']}, rien à publier.")
    new = next_version(st["version"], st["published"], major)

    vfile = root / "variants" / f"{variant}.yaml"
    text = vfile.read_text(encoding="utf-8")
    if re.search(r'^version:\s*"?[\d.]+"?', text, flags=re.M):
        text = re.sub(r'^version:\s*"?[\d.]+"?', f'version: "{new}"', text, count=1, flags=re.M)
    else:
        text = re.sub(r"^(output_name:)", f'version: "{new}"\n\\1', text, count=1, flags=re.M)
    vfile.write_text(text, encoding="utf-8")

    tag = f"{variant}/v{new}"
    lines = [f"## {tag} — {dt.date.today().isoformat()}", "", f"- {message}"]
    if st["content_changes"] or st["design_changes"]:
        lines += ["", f"Changements détectés depuis {st['latest'] or 'la création'} :", ""]
        for c in st["content_changes"]:
            lines.append(f"- {c['where']} — {c['change']}")
        for c in st["settings_changes"]:
            lines.append(f"- Réglage {c['key']} : {c['before']} → {c['after']}")
        if st["design_changes"]:
            lines.append(f"- Mise en forme : {len(st['design_changes'])} réglage(s) "
                         f"(design {st['design']} v{st['design_version']}, palette {st['colors']})")
    section = "\n".join(lines) + "\n\n"
    cl = root / "CHANGELOG.md"
    body = cl.read_text(encoding="utf-8")
    idx = body.find("\n## ")
    body = body[: idx + 1] + section + body[idx + 1:] if idx >= 0 else body + "\n" + section
    cl.write_text(body, encoding="utf-8")
    return {"variant": variant, "version": new, "tag": tag, "files": ["variants/" + vfile.name, "CHANGELOG.md"]}
