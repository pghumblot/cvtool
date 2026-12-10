"""Comparaison de rendus : planche visuelle côte à côte + différences de contenu et de forme."""
from __future__ import annotations

import difflib
import json
import re
from pathlib import Path

from .refs import DRAFTS, Rendered, _safe

ENTRY_KEYS = ("company", "institution", "label", "name")
ENTRY_FIELDS = ("position", "area", "degree", "location", "start_date", "end_date", "date", "summary", "details")


# --------------------------------------------------------------------------- contenu

def _short(text, n=90) -> str:
    text = re.sub(r"\s+", " ", str(text)).strip()
    text = re.sub(r"\*{1,2}", "", text)
    return text if len(text) <= n else text[: n - 1] + "…"


def _entry_key(e, i):
    if isinstance(e, dict):
        for k in ENTRY_KEYS:
            if e.get(k):
                return str(e[k])
        return f"#{i + 1}"
    return None  # chaîne simple : comparée comme une liste de textes


def _diff_texts(a: list, b: list, where: str, out: list):
    sm = difflib.SequenceMatcher(a=[str(x) for x in a], b=[str(x) for x in b], autojunk=False)
    for op, i1, i2, j1, j2 in sm.get_opcodes():
        if op == "equal":
            continue
        if op == "replace" and i2 - i1 == j2 - j1:
            for k in range(i2 - i1):
                out.append({"where": where, "change": "modifié", "before": _short(a[i1 + k]), "after": _short(b[j1 + k])})
            continue
        for k in range(i1, i2):
            out.append({"where": where, "change": "retiré", "before": _short(a[k])})
        for k in range(j1, j2):
            out.append({"where": where, "change": "ajouté", "after": _short(b[k])})


def content_diff(doc_a: dict, doc_b: dict) -> list[dict]:
    """Différences de contenu entre deux documents assemblés (partie cv)."""
    a, b = doc_a.get("cv", {}), doc_b.get("cv", {})
    out: list[dict] = []
    pa, pb = (Path(x).name if x else None for x in (a.get("photo"), b.get("photo")))
    if pa != pb:
        out.append({"where": "En-tête › photo", "change": "modifié", "before": pa or "aucune", "after": pb or "aucune"})
    for f in ("name", "headline", "location", "email", "phone"):
        if a.get(f) != b.get(f):
            out.append({"where": f"En-tête › {f}", "change": "modifié", "before": _short(a.get(f)), "after": _short(b.get(f))})
    ca = [c.get("placeholder") for c in a.get("custom_connections") or []]
    cb = [c.get("placeholder") for c in b.get("custom_connections") or []]
    _diff_texts(ca, cb, "En-tête › mentions", out)

    sa, sb = a.get("sections", {}), b.get("sections", {})
    for name in list(sa) + [s for s in sb if s not in sa]:
        if name not in sb:
            out.append({"where": name, "change": "section retirée"})
            continue
        if name not in sa:
            out.append({"where": name, "change": "section ajoutée"})
            continue
        ea, eb = sa[name], sb[name]
        if all(not isinstance(x, dict) for x in ea + eb):
            _diff_texts(ea, eb, name, out)
            continue
        ka = {_entry_key(e, i): e for i, e in enumerate(ea)}
        kb = {_entry_key(e, i): e for i, e in enumerate(eb)}
        for k in list(ka) + [k for k in kb if k not in ka]:
            where = f"{name} › {k}"
            if k not in kb:
                out.append({"where": where, "change": "entrée retirée"})
                continue
            if k not in ka:
                out.append({"where": where, "change": "entrée ajoutée"})
                continue
            x, y = ka[k], kb[k]
            for f in ENTRY_FIELDS:
                if x.get(f) != y.get(f):
                    out.append({"where": f"{where} › {f}", "change": "modifié",
                                "before": _short(x.get(f)), "after": _short(y.get(f))})
            _diff_texts(x.get("highlights") or [], y.get("highlights") or [], f"{where} › puces", out)
    # ordre des sections
    common = [s for s in sa if s in sb]
    if common != [s for s in sb if s in sa]:
        out.append({"where": "Sections", "change": "ordre modifié"})
    return out


def _flatten(d, prefix=""):
    flat = {}
    for k, v in (d or {}).items():
        key = f"{prefix}{k}"
        if isinstance(v, dict):
            flat.update(_flatten(v, key + "."))
        else:
            flat[key] = v
    return flat


META_LABELS = {"design": "design", "design_version": "version du design", "colors": "palette",
               "company_color": "couleur des entreprises", "tags": "tags", "language": "langue"}


def settings_diff(meta_a: dict, meta_b: dict) -> list[dict]:
    """Réglages de haut niveau (design choisi, palette, tags…) qui différencient deux rendus."""
    return [{"key": label, "before": meta_a.get(k), "after": meta_b.get(k)}
            for k, label in META_LABELS.items() if (meta_a or {}).get(k) != (meta_b or {}).get(k)]


def design_diff(doc_a: dict, doc_b: dict) -> list[dict]:
    fa, fb = _flatten(doc_a.get("design")), _flatten(doc_b.get("design"))
    return [{"key": k, "before": fa.get(k), "after": fb.get(k)}
            for k in sorted(set(fa) | set(fb)) if fa.get(k) != fb.get(k)]


# --------------------------------------------------------------------------- visuel

def contact_sheet(items: list[Rendered], out_png: Path, max_pages: int | None = None) -> Path:
    from PIL import Image, ImageDraw, ImageFont

    pages = max(len(it.pages) for it in items)
    if max_pages:
        pages = min(pages, max_pages)
    imgs = [[Image.open(p).convert("RGB") for p in it.pages[:pages]] for it in items]
    w = max(im.width for col in imgs for im in col)
    h = max(im.height for col in imgs for im in col)
    pad, lab = 24, 46
    sheet = Image.new("RGB", (len(items) * (w + pad) + pad, lab + pages * (h + pad) + pad), "white")
    draw = ImageDraw.Draw(sheet)
    font = None
    for cand in ("DejaVuSans-Bold.ttf", "/usr/share/fonts/truetype/dejavu/DejaVuSans-Bold.ttf",
                 "/System/Library/Fonts/Supplemental/Arial Bold.ttf", "Arial Bold.ttf"):
        try:
            font = ImageFont.truetype(cand, 22)
            break
        except OSError:
            continue
    font = font or ImageFont.load_default()
    for c, (it, col) in enumerate(zip(items, imgs)):
        x = pad + c * (w + pad)
        draw.text((x, pad // 2), it.label, fill=(0, 0, 0), font=font)
        for r, im in enumerate(col):
            y = lab + pad + r * (h + pad)
            sheet.paste(im, (x, y))
            draw.rectangle((x - 1, y - 1, x + im.width, y + im.height), outline=(185, 185, 185))
    out_png.parent.mkdir(parents=True, exist_ok=True)
    sheet.save(out_png)
    return out_png


# --------------------------------------------------------------------------- rapport

def _meta_line(it: Rendered) -> str:
    m = it.meta or {}
    bits = [f"variante {m.get('variant')}"]
    if m.get("design"):
        bits.append(f"design {m['design']} v{m.get('design_version', 1)}")
    if m.get("colors"):
        bits.append(f"palette {m['colors']}")
    if m.get("tags") is not None:
        bits.append("tags " + ",".join(m.get("tags") or []))
    return " · ".join(bits)


def compare(root: Path, items: list[Rendered], name: str | None = None, max_pages: int | None = None) -> dict:
    slug = name or "__vs__".join(_safe(it.label) for it in items)
    out = root / DRAFTS / "_compare" / slug
    sheet = contact_sheet(items, out / "sheet.png", max_pages)
    base = items[0]
    diffs = []
    for it in items[1:]:
        diffs.append({"from": base.label, "to": it.label,
                      "content": content_diff(base.doc, it.doc),
                      "settings": settings_diff(base.meta, it.meta),
                      "design": design_diff(base.doc, it.doc)})

    lines = [f"# Comparaison : {' / '.join(it.label for it in items)}", ""]
    for it in items:
        lines.append(f"- **{it.label}** ({it.kind}) — {_meta_line(it)} — {len(it.pages)} page(s)")
    for d in diffs:
        lines += ["", f"## {d['from']} → {d['to']}", "", "### Contenu", ""]
        if not d["content"]:
            lines.append("Aucune différence de contenu.")
        for c in d["content"]:
            detail = ""
            if c.get("before") is not None and c.get("after") is not None:
                detail = f" : « {c['before']} » → « {c['after']} »"
            elif c.get("before") is not None:
                detail = f" : « {c['before']} »"
            elif c.get("after") is not None:
                detail = f" : « {c['after']} »"
            lines.append(f"- {c['where']} — {c['change']}{detail}")
        lines += ["", "### Forme", ""]
        for c in d["settings"]:
            lines.append(f"- **{c['key']}** : {c['before']} → {c['after']}")
        if not d["design"] and not d["settings"]:
            lines.append("Aucune différence de mise en forme.")
        for c in d["design"]:
            lines.append(f"- `{c['key']}` : {c['before']} → {c['after']}")
    report = "\n".join(lines) + "\n"
    (out / "report.md").write_text(report, encoding="utf-8")
    result = {"dir": str(out), "sheet": str(sheet), "report": str(out / "report.md"),
              "items": [{"label": it.label, "kind": it.kind, "pdf": str(it.pdf), "pages": len(it.pages),
                         "meta": it.meta} for it in items],
              "diffs": diffs}
    (out / "report.json").write_text(json.dumps(result, ensure_ascii=False, indent=2, default=str), encoding="utf-8")
    result["text"] = report
    return result
