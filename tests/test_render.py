"""Repères de gabarit ⟦accent⟧…⟦/⟧ et ⟦muted⟧…⟦/⟧ : toujours fermés dans le Typst, même quand
RenderCV retire un placeholder absent (SUMMARY, LOCATION…) et nettoie la fin des lignes."""
import subprocess
from pathlib import Path

import pytest

from cvtool import ats
from cvtool.assemble import dump_yaml
from cvtool.render import MARKER, _rendercv_cmd, apply_markers, balance_markers, fix_markdown, recompile

ACCENT = "rgb(0, 80, 160)"


def closed(text: str) -> bool:
    """Chaque ouvrant a son fermant, dans l'ordre."""
    depth = 0
    for m in MARKER.finditer(text):
        depth += -1 if m[1].endswith("/") else 1
        if depth < 0:
            return False
    return depth == 0 and "⟦" not in MARKER.sub("", text) and "⟧" not in MARKER.sub("", text)


# --------------------------------------------------------------------------- balance_markers seul

@pytest.mark.parametrize("raw, want", [
    # fermant avalé en fin de ligne (cas du rapport de bug)
    ("    #emph[Pause] ⟦muted⟧· oct. 2022 – déc. 2024\n", "    #emph[Pause] ⟦muted⟧· oct. 2022 – déc. 2024⟦/⟧\n"),
    ("    ⟦accent⟧#strong[ACME]\n", "    ⟦accent⟧#strong[ACME]⟦/⟧\n"),
    # repère en milieu de ligne, intact
    ("a ⟦accent⟧#strong[2024]⟦\\/⟧ b\n", "a ⟦accent⟧#strong[2024]⟦\\/⟧ b\n"),
    # repère tronqué par la suppression d'un placeholder collé
    ("    #emph[Pause] ⟦muted\n", "    #emph[Pause] \n"),
    ("x ⟦\\/ y ⟧\n", "x  y \n"),
    # repère vide (placeholder absent entre ouvrant et fermant)
    ("    ⟦muted⟧ ⟦\\/⟧\n", "     \n"),
    ("    ⟦muted⟧\n", "    \n"),
    # fermant orphelin
    ("    texte⟦\\/⟧\n", "    texte\n"),
    # repère sur plusieurs paragraphes (durée sous DATE) : conservé
    ("  ⟦muted⟧· 2020 – 2022\n\n    \n\n    2 ans⟦\\/⟧\n", "  ⟦muted⟧· 2020 – 2022\n\n    \n\n    2 ans⟦\\/⟧\n"),
])
def test_balance(raw, want):
    assert balance_markers(raw) == want
    assert closed(balance_markers(raw))


def test_balance_ne_franchit_pas_un_bloc():
    raw = ("#regular-entry(\n  [\n    ⟦muted⟧· 2022\n  ],\n)\n\n"
           "#regular-entry(\n  [\n    texte⟦\\/⟧\n  ],\n)\n")
    out = balance_markers(raw)
    assert "⟦muted⟧· 2022⟦/⟧\n" in out
    assert "texte\n" in out and closed(out)


# --------------------------------------------------------------------------- RenderCV + Typst

TEMPLATE = ("⟦accent⟧**COMPANY**⟦/⟧ -- LOCATION\n\n*POSITION* ⟦muted⟧· DATE⟦/⟧\n\n"
            "⟦muted⟧SUMMARY⟦/⟧\n\nHIGHLIGHTS")
TEMPLATE_DATE = ("⟦accent⟧**COMPANY**⟦/⟧ -- LOCATION\n\n*POSITION* · ⟦accent⟧**DATE**⟦/⟧ -- fin\n\n"
                 "⟦muted⟧SUMMARY⟦/⟧\n\nHIGHLIGHTS")

PAUSE = {"company": "formation et projets personnels", "position": "Pause professionnelle",
         "start_date": "2022-10", "end_date": "2024-12", "highlights": ["Projet de domotique."]}
POSTE = {"company": "Entrepôts du Rhône", "position": "Ingénieure", "location": "Lyon",
         "start_date": "2019-01", "end_date": "2022-09", "summary": "Logistique régionale.",
         "highlights": ["Refonte de l'API de suivi."]}


def build(tmp: Path, template: str, entries: list[dict]) -> tuple[Path, Path, dict]:
    doc = {"cv": {"name": "Camille Martin", "sections": {"Expérience": entries}},
           "design": {"theme": "classic",
                      "sections": {"show_time_spans_in": []},
                      "templates": {"experience_entry": {"main_column": template,
                                                         "date_and_location_column": ""}}}}
    yaml_path = tmp / "cv.yaml"
    yaml_path.write_text(dump_yaml(doc), encoding="utf-8")
    typ, md = tmp / "cv.typ", tmp / "cv.md"
    subprocess.run([*_rendercv_cmd(), "render", str(yaml_path), "--typst-path", str(typ),
                    "--markdown-path", str(md), "-nopdf", "-nohtml", "-nopng"],
                   cwd=tmp, check=True, capture_output=True)
    return typ, md, doc


@pytest.mark.parametrize("template", [TEMPLATE, TEMPLATE_DATE], ids=["muted-DATE", "accent-DATE"])
@pytest.mark.parametrize("entries", [[PAUSE], [POSTE], [PAUSE, POSTE]], ids=["sans-summary", "avec-summary", "mixte"])
def test_rendu_compile(tmp_path, template, entries):
    typ, md, doc = build(tmp_path, template, entries)
    assert apply_markers(typ, ACCENT)
    text = typ.read_text(encoding="utf-8")
    assert "⟦" not in text and "⟧" not in text
    recompile(typ, tmp_path / "cv.pdf")  # plantait : « unclosed delimiter »

    # Texte lu par un ATS : ni repère ni débris, tout le contenu présent (CV trop court pour « couche texte »).
    raw = ats.extract(tmp_path / "cv.pdf", "pdfium")
    assert "⟦" not in raw and "⟧" not in raw
    findings, _ = ats.check_text(raw, ats.expected_from_doc(doc), "pdfium")
    assert not [f for f in findings if f.severity == "error" and f.check != "couche texte"], findings

    fix_markdown(md, doc["cv"], "fr")
    md_text = md.read_text(encoding="utf-8")
    assert "⟦" not in md_text and "⟧" not in md_text


def test_repere_couleur_applique(tmp_path):
    typ, _, _ = build(tmp_path, TEMPLATE, [PAUSE, POSTE])
    apply_markers(typ, ACCENT)
    text = typ.read_text(encoding="utf-8")
    assert f"#text(fill: {ACCENT}, size: 1.08em)[#strong[formation et projets personnels]]" in text
    assert "#text(fill: rgb(115, 115, 115))[· oct. 2022 – déc. 2024]" in text or \
           "#text(fill: rgb(115, 115, 115))[· Oct 2022 – Dec 2024]" in text
    assert "#text(fill: rgb(115, 115, 115))[Logistique régionale.]" in text


@pytest.mark.parametrize("raw", ["⟦accent⟧Entrepôts du Rhône⟦/⟧", "⟦accent⟧Entrepôts du Rhône⟦\\/⟧",
                                 "⟦accent⟧Entrepôts du Rhône", "Entrepôts du Rhône⟦/", "⟦muted⟦Entrepôts du Rhône⟧"])
def test_ats_strip_markup(raw):
    assert ats.strip_markup(raw) == "Entrepôts du Rhône"
