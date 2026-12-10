# AGENTS.md — conventions pour les agents IA

Dépôt de CV « as code », construit avec [cvtool](https://github.com/pghumblot/cvtool) au-dessus de RenderCV.

## En 30 secondes

```bash
uv run cv list --json            # variantes, designs, palettes, brouillons
uv run cv status -v              # variantes modifiées depuis leur dernière publication
uv run cv draft <variante> [--design D] [--colors P] [--add-tags T] [--name N]
uv run cv compare <ref> <ref> [--pages 1]
uv run cv ats <variante|brouillon|fichier.pdf>
```

## Axes

- **Contenu** : `content/master.<langue>.yaml`, éléments tagués. Tout texte se modifie ici.
- **Coordonnées** : `private/contact.yaml`, ignoré par Git. Ne jamais écrire téléphone ou e-mail ailleurs.
- **Forme** : `config/designs/*.yaml` et `config/palettes.yaml` du dépôt, sinon ceux de l'outil.
- **Cible** : `variants/*.yaml` (tags, design, palette, photo, `max_pages`, `version`).

## Règles fermes

- Ne jamais modifier `version:` ni lancer `cv bump` sans validation explicite de l'utilisateur.
- Ne jamais créer de tag à la main : la CI publie.
- Explorations = brouillons (`drafts/`) ou branches `explore/…`.
- Tout brouillon et tout build passent la vérification ATS : signaler les erreurs, ne pas les ignorer.
- `cv check-pii` doit rester propre avant tout commit (`cv hooks install` l'automatise).
