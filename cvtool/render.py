"""Rendu : document assemblé → PDF (RenderCV + Typst), Markdown, Word (Pandoc), aperçus PNG."""
from __future__ import annotations

import re
import shutil
import subprocess
import sys
from pathlib import Path

from .assemble import Assembled, dump_yaml, resource

# Repères utilisables dans les gabarits des designs (RenderCV échappe le Typst brut) :
#   ⟦accent⟧…⟦/⟧  texte en couleur d'accent, légèrement plus grand (noms d'entreprise)
#   ⟦muted⟧…⟦/⟧   texte gris discret (descriptions de contexte)
MUTED = "rgb(115, 115, 115)"
LABELS_FR = {"Phone": "Téléphone", "Email": "E-mail", "Location": "Localisation"}


def _rendercv_cmd() -> list[str]:
    exe = shutil.which("rendercv")
    return [exe] if exe else [sys.executable, "-m", "rendercv"]


# Repère complet ; RenderCV échappe « / » en « \/ » dans le Typst.
MARKER = re.compile(r"⟦(accent|muted|\\?/)⟧")
# Débris d'un repère tronqué par RenderCV (« ⟦muted », « ⟦/ », « ⟧ » seul).
MARKER_DEBRIS = re.compile(r"⟦(?:accent|muted|\\?/)?|⟧")
# Ligne qui ouvre ou ferme un bloc Typst (#regular-entry(, [, ], titre…) : un repère ne la franchit pas.
BLOCK_EDGE = re.compile(r"^(?:[ \t]*[\[\]()],?[ \t]*|#.*|=.*)$", re.M)


def balance_markers(text: str) -> str:
    """Rend les repères ⟦…⟧ bien formés : chaque ouvrant a son fermant, sans débris ni repère vide.

    Quand une entrée n'a pas un champ du gabarit (SUMMARY, LOCATION…), RenderCV retire le placeholder
    et nettoie la fin de chaque ligne de l'entrée (clean_trailing_parts) : un « ⟦/⟧ » en fin de ligne
    disparaît, et un repère collé au placeholder absent est tronqué (« ⟦muted »).
    Règles : un ouvrant sans fermant est fermé en fin de sa ligne (ou retiré si rien ne le suit) ;
    un fermant sans ouvrant est retiré ; un repère sans contenu est retiré.
    Un repère peut couvrir plusieurs lignes (durée sous DATE) tant qu'aucun autre repère ni bord
    de bloc Typst ne s'intercale.
    """
    parts = MARKER.split(text)  # texte, nom, texte, nom, …
    text = "".join(MARKER_DEBRIS.sub("", p) if i % 2 == 0 else f"⟦{p}⟧" for i, p in enumerate(parts))

    toks = list(MARKER.finditer(text))
    drop: set[int] = set()            # repères à retirer (indices dans toks)
    inserts: list[int] = []           # positions où insérer un fermant
    stack: list[int] = []

    def close_at_eol(i: int) -> None:
        start = toks[i].end()
        eol = text.find("\n", start)
        rest = text[start:len(text) if eol < 0 else eol].rstrip()
        if MARKER.sub("", rest).strip():
            inserts.append(start + len(rest))
        else:
            drop.add(i)

    for j, m in enumerate(toks):
        closing = m[1].endswith("/")
        while stack:
            between = text[toks[stack[-1]].end():m.start()]
            if "\n" in between and (not closing or BLOCK_EDGE.search(between, between.index("\n") + 1)):
                close_at_eol(stack.pop())
            else:
                break
        if not closing:
            stack.append(j)
        elif not stack:
            drop.add(j)
        else:
            i = stack.pop()
            if not text[toks[i].end():m.start()].strip():
                drop |= {i, j}
    for i in reversed(stack):
        close_at_eol(i)

    edits = [(toks[i].start(), toks[i].end(), "") for i in drop]
    edits += [(p, p, "⟦/⟧") for p in inserts]
    for start, end, new in sorted(edits, key=lambda e: (e[0], e[1]), reverse=True):
        text = text[:start] + new + text[end:]
    return text


def apply_markers(typ_path: Path, accent: str) -> bool:
    text = typ_path.read_text(encoding="utf-8")
    if "⟦" not in text and "⟧" not in text:
        return False
    text = MARKER.sub(lambda m: {"accent": f"#text(fill: {accent}, size: 1.08em)[",
                                 "muted": f"#text(fill: {MUTED})["}.get(m[1], "]"),
                      balance_markers(text))
    typ_path.write_text(text, encoding="utf-8")
    return True


def recompile(typ_path: Path, pdf_path: Path) -> None:
    import rendercv_fonts
    import typst
    from rendercv.renderer.pdf_png import get_package_path

    compiler = typst.Compiler(root=typ_path.parent, font_paths=list(rendercv_fonts.paths_to_font_folders),
                              package_path=get_package_path())
    compiler.compile(input=typ_path, format="pdf", output=pdf_path)


def fix_markdown(md_path: Path, cv: dict, language: str) -> None:
    """En-tête du Word : nom, titre du poste, coordonnées sur une ligne, libellés traduits."""
    text = MARKER_DEBRIS.sub("", md_path.read_text(encoding="utf-8"))
    head, sep, body = text.partition("\n\n\n")
    contacts = [line[2:].strip() for line in head.splitlines() if line.startswith("- ")]
    if language == "fr":
        contacts = [re.sub(r"^(\w+):", lambda m: LABELS_FR.get(m[1], m[1]) + " :", c) for c in contacts]
    for c in cv.get("custom_connections") or []:
        contacts.append(c["placeholder"])
    header = f"# {cv['name']}\n\n**{cv.get('headline', '')}**\n\n" + " · ".join(contacts) + "\n"
    for _ in range(2):  # listes compactes : pas de ligne vide entre deux puces
        body = re.sub(r"(^- [^\n]*)\n\n(?=- )", r"\1\n", body, flags=re.M)
    md_path.write_text(header + sep + body, encoding="utf-8")


def render_pages(pdf_path: Path, out_dir: Path, dpi: int = 80) -> list[Path]:
    """Aperçus PNG de chaque page (pypdfium2, sans dépendance système)."""
    import pypdfium2 as pdfium

    out_dir.mkdir(parents=True, exist_ok=True)
    for old in out_dir.glob("page-*.png"):
        old.unlink()
    pdf = pdfium.PdfDocument(str(pdf_path))
    paths = []
    for i in range(len(pdf)):
        img = pdf[i].render(scale=dpi / 72).to_pil()
        p = out_dir / f"page-{i + 1}.png"
        img.save(p)
        paths.append(p)
    pdf.close()
    return paths


def render(root: Path, asm: Assembled, out_dir: Path, *, docx: bool = True, pages: bool = False,
           quiet: bool = True) -> dict:
    """Produit <out>/<nom>.{yaml,typ,pdf,md,docx}. Retourne les chemins produits."""
    out_dir.mkdir(parents=True, exist_ok=True)
    name = asm.spec.output_name
    yaml_path = out_dir / f"{name}.yaml"
    yaml_path.write_text(dump_yaml(asm.doc), encoding="utf-8")
    pdf, typ, md = out_dir / f"{name}.pdf", out_dir / f"{name}.typ", out_dir / f"{name}.md"

    r = subprocess.run([*_rendercv_cmd(), "render", str(yaml_path), "--pdf-path", str(pdf),
                        "--markdown-path", str(md), "--typst-path", str(typ), "-nohtml", "-nopng"],
                       cwd=root, capture_output=quiet, text=True)
    if r.returncode != 0:
        raise SystemExit(f"cv : échec RenderCV pour {name}\n{(r.stdout or '')[-3000:]}{(r.stderr or '')[-2000:]}")
    if apply_markers(typ, asm.company_color):
        recompile(typ, pdf)

    files = {"yaml": yaml_path, "pdf": pdf, "typ": typ}
    fix_markdown(md, asm.doc["cv"], asm.spec.language)
    files["md"] = md
    if docx:
        if not shutil.which("pandoc"):
            raise SystemExit("cv : pandoc introuvable (macOS : brew install pandoc).")
        dx = out_dir / f"{name}.docx"
        subprocess.run(["pandoc", str(md), "-o", str(dx), "--reference-doc", str(resource(root, "templates/reference.docx"))],
                       check=True)
        files["docx"] = dx
    if pages:
        files["pages"] = render_pages(pdf, out_dir / "pages")
    return files


def page_count(pdf_path: Path) -> int:
    import pypdfium2 as pdfium

    pdf = pdfium.PdfDocument(str(pdf_path))
    n = len(pdf)
    pdf.close()
    return n
