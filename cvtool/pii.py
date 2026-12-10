"""Détection de données personnelles avant commit (téléphone, e-mail, coordonnées privées).

Cherche dans les fichiers suivis (ou indexés, avec --staged) :
  - les valeurs exactes de private/contact.yaml (téléphone comparé chiffre à chiffre) ;
  - tout numéro de téléphone et toute adresse e-mail hors domaines d'exemple ;
  - des documents générés (PDF, Word) suivis par erreur.

Une ligne contenant `pii: ok` est ignorée (exemple volontaire) ; un fichier `.pii-ignore` à la racine liste
des motifs de chemins à ignorer (un par ligne, syntaxe fnmatch, ex. `tests/*`).
"""
from __future__ import annotations

import fnmatch
import re
import subprocess
from dataclasses import dataclass
from pathlib import Path

from .assemble import CONTACT_FILE, load_yaml

PHONE = re.compile(r"(?<![\w+])(?:(?:\+|00)\d{1,3}[ .\-]?(?:\(0\))?[ .\-]?\d(?:[ .\-]?\d){6,12}"
                   r"|0[1-9](?:[ .\-]?\d{2}){4})(?![\w])")
EMAIL = re.compile(r"(?<![\w/.+-])[\w.+-]+@((?:[\w-]+\.)+[A-Za-z]{2,})(?![\w.-]*\w)")
SAFE_DOMAINS = re.compile(r"(^|\.)(example\.(com|org|net)|exemple\.(fr|com)|users\.noreply\.github\.com|"
                          r"anthropic\.com)$", re.I)
SKIP_PARTS = ("private/", ".cv-cache/", "drafts/", "build/")
SKIP_SUFFIXES = (".lock", ".png", ".jpg", ".jpeg", ".gif", ".ttf", ".otf", ".woff", ".woff2", ".ico", ".docx")
GENERATED = (".pdf",)
ALLOW = "pii: ok"


@dataclass
class Hit:
    path: str
    line: int
    kind: str
    excerpt: str


def _git_files(root: Path, staged: bool) -> list[str]:
    args = ["diff", "--cached", "--name-only", "--diff-filter=ACMR"] if staged else ["ls-files"]
    r = subprocess.run(["git", *args], cwd=root, capture_output=True, text=True)
    return [f for f in r.stdout.splitlines() if f]


def _read(root: Path, rel: str, staged: bool) -> str | None:
    if staged:
        r = subprocess.run(["git", "show", f":{rel}"], cwd=root, capture_output=True)
        data = r.stdout if r.returncode == 0 else b""
    else:
        p = root / rel
        data = p.read_bytes() if p.is_file() else b""
    if b"\0" in data[:4096]:
        return None
    return data.decode("utf-8", errors="replace")


def _mask(s: str) -> str:
    return s[:3] + "…" + s[-2:] if len(s) > 6 else "…"


def scan(root: Path, staged: bool = False, files: list[str] | None = None) -> list[Hit]:
    contact = load_yaml(root / CONTACT_FILE) if (root / CONTACT_FILE).exists() else {}
    contact = contact or {}
    secret_digits = re.sub(r"\D", "", str(contact.get("phone") or ""))[-9:]
    secret_strings = [str(contact["email"])] if contact.get("email") else []
    ignore_file = root / ".pii-ignore"
    ignored = [ln.strip() for ln in ignore_file.read_text().splitlines()
               if ln.strip() and not ln.startswith("#")] if ignore_file.exists() else []
    hits: list[Hit] = []
    for rel in files if files is not None else _git_files(root, staged):
        if rel.startswith(SKIP_PARTS) or rel.endswith(SKIP_SUFFIXES):
            continue
        if any(fnmatch.fnmatch(rel, pat) for pat in ignored):
            continue
        if rel.endswith(GENERATED):
            hits.append(Hit(rel, 0, "document généré", "PDF suivi par Git : il contient vos coordonnées"))
            continue
        text = _read(root, rel, staged)
        if text is None:
            continue
        for n, line in enumerate(text.splitlines(), 1):
            if ALLOW in line:
                continue
            for s in secret_strings:
                if s.lower() in line.lower():
                    hits.append(Hit(rel, n, "coordonnée privée", _mask(s)))
            if secret_digits and len(secret_digits) >= 8:
                for m in PHONE.finditer(line):
                    if re.sub(r"\D", "", m[0]).endswith(secret_digits):
                        hits.append(Hit(rel, n, "téléphone privé", _mask(m[0])))
            for m in PHONE.finditer(line):
                if secret_digits and re.sub(r"\D", "", m[0]).endswith(secret_digits):
                    continue
                if re.fullmatch(r"\d{4}[-.]\d{2}([-.]\d{2})?", m[0].strip()):  # dates
                    continue
                hits.append(Hit(rel, n, "numéro de téléphone", _mask(m[0])))
            for m in EMAIL.finditer(line):
                if SAFE_DOMAINS.search(m[1]) or any(m[0].lower() == s.lower() for s in secret_strings):
                    continue
                hits.append(Hit(rel, n, "adresse e-mail", _mask(m[0])))
    return hits


HOOK = """#!/bin/sh
# Installé par `cv hooks install` : bloque un commit contenant des données personnelles.
if command -v cv >/dev/null 2>&1; then exec cv check-pii --staged; fi
exec uv run --quiet cv check-pii --staged
"""


def install_hook(root: Path) -> Path:
    hooks = Path(subprocess.run(["git", "rev-parse", "--git-path", "hooks"], cwd=root, capture_output=True,
                                text=True, check=True).stdout.strip())
    hooks = hooks if hooks.is_absolute() else root / hooks
    hooks.mkdir(parents=True, exist_ok=True)
    path = hooks / "pre-commit"
    if path.exists() and "cv check-pii" not in path.read_text():
        raise SystemExit(f"cv : un hook pre-commit existe déjà ({path}). Ajoutez-y : cv check-pii --staged")
    path.write_text(HOOK)
    path.chmod(0o755)
    return path
