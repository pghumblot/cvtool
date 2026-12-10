# AGENTS.md — développement de cvtool

Langue du projet : **français** (code commenté, messages de la CLI, commits, CHANGELOG).

## Organisation

| Fichier | Rôle |
|---|---|
| `cvtool/assemble.py` | master + variante + design + palette + contact → document RenderCV ; résolution dépôt → défauts |
| `cvtool/render.py` | RenderCV, Typst, Pandoc, aperçus PNG |
| `cvtool/ats.py` | vérification ATS (extraction multi-moteurs, contrôles, rapport) |
| `cvtool/pii.py` | détection de données personnelles, hook pre-commit |
| `cvtool/drafts.py`, `compare.py`, `refs.py`, `status.py` | brouillons, planches, références git, publication |
| `cvtool/scaffold.py` + `cvtool/defaults/project/` | `cv init` (fichiers renommés : `gitignore`, `_private`, `_github`) |
| `cvtool/defaults/config/` | designs, palettes, locale fournis |
| `.github/workflows/build-cv.yml` | workflow réutilisable appelé par les dépôts de CV |

## Règles

- Aucune donnée personnelle réelle dans ce dépôt : l'exemple est fictif, `cv check-pii` tourne en CI.
- Modifier un design fourni de façon visible = incrémenter `meta.version` + ligne dans `DESIGNS.md`
  (les Releases des utilisateurs citent le design et sa version).
- Toute nouvelle règle ATS : un test dans `tests/test_ats.py` avec un texte bien lu et un texte mal lu.
- `uv run --group dev pytest -q` doit passer ; le job `example` de la CI rend l'exemple sans erreur ATS.
- Version : `pyproject.toml` et `cvtool/__init__.py`, puis tag `vX.Y.Z` (référencé par les dépôts de CV).
