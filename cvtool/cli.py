"""Commande `cv` : init, list, draft, compare, ats, status, bump, build, prune, check-pii, hooks.

Toutes les commandes acceptent --json (sortie structurée pour les agents).
"""
from __future__ import annotations

import argparse
import json
import shlex
import sys
from pathlib import Path

from . import __version__
from . import assemble as A
from . import ats as T
from . import compare as C
from . import drafts as D
from . import pii as P
from . import refs as R
from . import status as S
from .render import page_count, render


def _out(args, data, text: str):
    if args.json:
        print(json.dumps(data, ensure_ascii=False, indent=2, default=str))
    else:
        print(text)


def _csv(v):
    return [x.strip() for x in v.split(",") if x.strip()] if v is not None else None


# --------------------------------------------------------------------------- commandes

def cmd_list(args, root):
    variants = []
    for v in A.list_variants(root):
        spec = A.load_spec(root, v)
        tags = R.release_tags(root, v)
        variants.append({"name": v, "version": spec.version, "latest_release": tags[-1] if tags else None,
                         "design": A.design_name(spec.design), "colors": spec.colors, "tags": spec.tags,
                         "language": spec.language, "photo": spec.photo})
    data = {"variants": variants, "designs": A.list_designs(root),
            "palettes": A.list_palettes(root), "drafts": D.list_drafts(root)}
    t = ["Variantes :"]
    t += [f"  {v['name']:<16} version {v['version'] or '-':<5} publiée : {v['latest_release'] or 'jamais':<18} "
          f"design {v['design']} · couleurs {v['colors']} · tags {','.join(v['tags'])}" for v in variants]
    t += ["", "Designs :"] + [f"  {d['name']:<16} v{d['version']}  [{d['source']}] {d['description']}" for d in data["designs"]]
    t += ["", "Palettes :"] + [f"  {k:<16} {v if isinstance(v, str) else 'multi-tons : ' + ', '.join(f'{a}={b}' for a, b in v.items())}"
                               for k, v in data["palettes"].items()]
    t += ["", "Brouillons :"] + ([f"  {d['name']:<44} {d['created']}  commit {d['commit']}"
                                  f"{' (+ modifs non commitées)' if d['uncommitted_changes'] else ''}"
                                  for d in data["drafts"]] or ["  (aucun)"])
    _out(args, data, "\n".join(t))


def cmd_draft(args, root):
    base = A.load_spec(root, args.variant)
    res = D.create(root, base, design=args.design, colors=args.colors, tags=_csv(args.tags),
                   add_tags=_csv(args.add_tags), photo=args.photo, no_photo=args.no_photo, theme=args.theme,
                   name=args.name, public=args.public,
                   command="cv " + " ".join(shlex.quote(a) for a in sys.argv[1:]))
    m = res["meta"]
    _out(args, res, f"Brouillon « {res['name']} » : {res['pages']} page(s)\n"
                    f"  {m['variant']} · design {m['design']} v{m['design_version']} · couleurs {m['colors']} · "
                    f"tags {','.join(m['tags'])}\n  PDF : {res['pdf']}\n  Aperçu : {res['first_page']}\n"
                    f"  ATS : {res['ats']['status'].upper()} — {res['ats']['errors']} erreur(s), "
                    f"{res['ats']['warnings']} avertissement(s) (détail : {res['dir']}/ats-report.md)")


def cmd_compare(args, root):
    if len(args.refs) < 2:
        raise SystemExit("cv compare : au moins deux références.")
    items = [R.resolve(root, r) for r in args.refs]
    res = C.compare(root, items, name=args.name, max_pages=args.pages)
    _out(args, {k: v for k, v in res.items() if k != "text"}, res["text"] + f"\nPlanche : {res['sheet']}")


def cmd_status(args, root):
    if not args.no_fetch:
        R.fetch_tags(root)
    st = S.all_status(root, args.variants or None)
    icons = {"up-to-date": "✓", "changed": "●", "pending": "↑", "never": "○"}
    t = []
    for s in st:
        t.append(f"{icons.get(s['state'], '?')} {s['variant']:<16} {s['message']}")
        if args.verbose:
            for c in s["content_changes"]:
                t.append(f"      {c['where']} — {c['change']}")
            for c in s.get("settings_changes", []):
                t.append(f"      réglage : {c['key']} : {c['before']} → {c['after']}")
            for c in s["design_changes"]:
                t.append(f"      forme : {c['key']} : {c['before']} → {c['after']}")
    _out(args, st, "\n".join(t))
    return 1 if any(s["state"] in ("changed", "never") for s in st) else 0


def cmd_bump(args, root):
    res = S.bump(root, args.variant, args.message, major=args.major, allow_dirty=args.allow_dirty)
    _out(args, res, f"{args.variant} → v{res['version']} (tag {res['tag']} créé par la CI au push).\n"
                    f"Fichiers modifiés : {', '.join(res['files'])}\n"
                    f"Étapes suivantes : relire le CHANGELOG, puis "
                    f"git commit -am \"Publier {res['tag']}\" && git push")


def cmd_build(args, root):
    names = A.list_variants(root) if args.all or not args.variants else args.variants
    built = []
    failed = False
    for v in names:
        spec = A.load_spec(root, v)
        spec.public = args.public
        if not args.public and A.load_contact(root) is None:
            print(f"cv : {A.CONTACT_FILE} absent — coordonnées prises dans le master", file=sys.stderr)
        asm = A.assemble(root, spec)
        out = root / "build" / v
        files = render(root, asm, out, docx=not args.no_docx)
        info = {**asm.meta, "commit": R.head(root), "pages": page_count(files["pdf"]),
                "files": {k: str(p) for k, p in files.items() if k != "pages"}}
        if not args.no_ats:
            rep = T.check_pdf(files["pdf"], asm.doc, max_pages=spec.max_pages, text_dir=out / "ats")
            T.write(rep, out, v)
            info["ats"] = {"status": rep.status, "errors": rep.errors, "warnings": rep.warnings,
                           "coverage": rep.coverage}
            failed |= rep.errors > 0
            if not args.json:
                print(T.to_text(rep, v))
        (out / "build-info.json").write_text(json.dumps(info, ensure_ascii=False, indent=2))
        built.append(info)
        if not args.json:
            print(f"OK {v} : {info['pages']} page(s) — {out}")
    if args.json:
        print(json.dumps(built, ensure_ascii=False, indent=2))
    if failed and not args.ats_warn_only:
        print("cv : la vérification ATS a relevé des erreurs (voir build/<variante>/ats-report.md).", file=sys.stderr)
        return 2
    return 0


def cmd_ats(args, root):
    """Vérifie un PDF (chemin) ou une référence (variante, brouillon, variante@ref, variante/vX.Y)."""
    if args.target.lower().endswith(".pdf"):
        pdf, doc, max_pages = Path(args.target), None, None
        if args.against:
            asm = A.assemble(root, A.load_spec(root, args.against))
            doc, max_pages = asm.doc, asm.spec.max_pages
        out = pdf.parent / f"{pdf.stem}_ats"
    else:
        r = R.resolve(root, args.target)
        pdf, doc, max_pages, out = r.pdf, r.doc, (r.meta or {}).get("max_pages"), r.dir
    rep = T.check_pdf(pdf, doc, max_pages=args.max_pages or max_pages, text_dir=out / "ats")
    T.write(rep, out, args.target)
    _out(args, rep.to_dict(), T.to_text(rep, args.target) + f"\nRapport : {out / 'ats-report.md'}")
    return 1 if rep.errors else 0


def cmd_check_pii(args, root):
    hits = P.scan(root, staged=args.staged)
    lines = [f"  {h.path}:{h.line}  {h.kind}  {h.excerpt}" for h in hits]
    _out(args, [h.__dict__ for h in hits],
         ("Données personnelles détectées (commit refusé) :\n" + "\n".join(lines) +
          f"\nPlacez-les dans {A.CONTACT_FILE} (ignoré par Git), ou ajoutez « pii: ok » sur la ligne "
          "si c'est volontaire.") if hits else "Aucune donnée personnelle détectée.")
    return 1 if hits else 0


def cmd_hooks(args, root):
    path = P.install_hook(root)
    _out(args, {"hook": str(path)}, f"Hook pre-commit installé : {path}")


def cmd_init(args, _root):
    from .scaffold import init
    res = init(Path(args.dir), force=args.force)
    _out(args, res, f"Projet de CV créé dans {res['dir']} ({len(res['files'])} fichiers).\n"
                    "Étapes suivantes :\n  1. renseigner private/contact.yaml (jamais commité)\n"
                    "  2. écrire content/master.fr.yaml\n  3. cv draft exemple-fr\n  4. cv hooks install")


def cmd_prune(args, root):
    removed = D.prune(root, args.older, everything=args.all)
    _out(args, removed, f"{len(removed)} brouillon(s) supprimé(s)" + (f" : {', '.join(removed)}" if removed else ""))


# --------------------------------------------------------------------------- parseur

def build_parser() -> argparse.ArgumentParser:
    p = argparse.ArgumentParser(prog="cv", description="CV as code : brouillons, comparaisons, vérification ATS, "
                                                         "publications.")
    p.add_argument("--json", action="store_true", help="sortie JSON (pour les agents)")
    p.add_argument("--version", action="version", version=f"cvtool {__version__}")
    sub = p.add_subparsers(dest="cmd", required=True)

    i = sub.add_parser("init", help="créer un nouveau dépôt de CV (exemple fictif à adapter)")
    i.add_argument("dir", nargs="?", default=".")
    i.add_argument("--force", action="store_true", help="écraser les fichiers existants")
    i.set_defaults(fn=cmd_init)

    sub.add_parser("list", help="variantes, designs, palettes, brouillons").set_defaults(fn=cmd_list)

    d = sub.add_parser("draft", help="générer un brouillon local (drafts/<nom>/)")
    d.add_argument("variant")
    d.add_argument("--design", help="nom d'un design de config/designs/")
    d.add_argument("--colors", help="nom d'une palette de config/palettes.yaml")
    d.add_argument("--tags", help="remplace les tags de la variante (ex. core,ch)")
    d.add_argument("--add-tags", help="ajoute des tags (ex. detail)")
    d.add_argument("--photo", help="chemin d'une photo (ex. assets/photo.jpg)")
    d.add_argument("--no-photo", action="store_true")
    d.add_argument("--theme", help="thème RenderCV brut (classic, ink, harvard…) à la place du design")
    d.add_argument("--name", help="nom du brouillon (défaut : déduit des réglages)")
    d.add_argument("--public", action="store_true", help="coordonnées remplacées par le bloc public")
    d.set_defaults(fn=cmd_draft)

    c = sub.add_parser("compare", help="comparer 2 à 4 rendus (brouillon, variante, variante@ref, variante/vX.Y)")
    c.add_argument("refs", nargs="+")
    c.add_argument("--name", help="nom du dossier de comparaison")
    c.add_argument("--pages", type=int, help="limiter la planche aux N premières pages")
    c.set_defaults(fn=cmd_compare)

    a = sub.add_parser("ats", help="vérifier ce qu'un ATS lit dans le PDF (référence ou fichier .pdf)")
    a.add_argument("target", help="variante, brouillon, variante@ref, variante/vX.Y ou chemin d'un PDF")
    a.add_argument("--against", help="pour un fichier PDF : variante dont le contenu est attendu")
    a.add_argument("--max-pages", type=int)
    a.set_defaults(fn=cmd_ats)

    s = sub.add_parser("status", help="variantes modifiées depuis leur dernière publication")
    s.add_argument("variants", nargs="*")
    s.add_argument("-v", "--verbose", action="store_true", help="détailler les changements")
    s.add_argument("--no-fetch", action="store_true", help="ne pas récupérer les tags distants")
    s.set_defaults(fn=cmd_status)

    b = sub.add_parser("bump", help="préparer une publication (version + CHANGELOG), sans pousser")
    b.add_argument("variant")
    b.add_argument("-m", "--message", required=True)
    b.add_argument("--major", action="store_true")
    b.add_argument("--allow-dirty", action="store_true", help=argparse.SUPPRESS)
    b.set_defaults(fn=cmd_bump)

    bl = sub.add_parser("build", help="construction propre dans build/ (utilisée par la CI)")
    bl.add_argument("variants", nargs="*")
    bl.add_argument("--all", action="store_true")
    bl.add_argument("--no-docx", action="store_true")
    bl.add_argument("--public", action="store_true", help="coordonnées remplacées par le bloc public")
    bl.add_argument("--no-ats", action="store_true", help="ne pas lancer la vérification ATS")
    bl.add_argument("--ats-warn-only", action="store_true", help="erreurs ATS signalées sans échec")
    bl.set_defaults(fn=cmd_build)

    pr = sub.add_parser("prune", help="supprimer des brouillons")
    pr.add_argument("--older", type=int, default=14, help="plus vieux que N jours (défaut 14)")
    pr.add_argument("--all", action="store_true")
    pr.set_defaults(fn=cmd_prune)

    k = sub.add_parser("check-pii", help="détecter téléphone, e-mail, coordonnées privées dans les fichiers suivis")
    k.add_argument("--staged", action="store_true", help="seulement les fichiers indexés (hook pre-commit)")
    k.set_defaults(fn=cmd_check_pii)

    h = sub.add_parser("hooks", help="installer le hook pre-commit (check-pii)")
    h.add_argument("action", choices=["install"])
    h.set_defaults(fn=cmd_hooks)
    for sp in sub.choices.values():  # --json accepté aussi après la sous-commande
        sp.add_argument("--json", action="store_true", default=argparse.SUPPRESS, help="sortie JSON")
    return p


def main(argv=None) -> int:
    args = build_parser().parse_args(argv)
    root = None if args.cmd == "init" else A.find_root()
    rc = args.fn(args, root)
    return rc or 0


if __name__ == "__main__":
    sys.exit(main())
