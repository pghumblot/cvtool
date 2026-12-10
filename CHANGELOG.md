# Journal des versions de cvtool

## v1.0.0 — 2026-12-10

Première version publique, extraite d'un dépôt de CV personnel.

- Variantes par tags depuis un master unique, brouillons locaux, comparaison visuelle (`cv draft`, `cv compare`).
- Publication versionnée : `cv status`, `cv bump`, Releases immuables créées par la CI, reconstruction à l'identique
  d'une version publiée (`variante/vX.Y`).
- Export Word sobre (Pandoc) à côté du PDF.
- **Vérification ATS** (`cv ats`, et à chaque `cv draft` / `cv build`) : extraction du texte avec trois moteurs
  (pdftotext, pdfminer, pdfium), contrôle des coordonnées, de la couverture des mots, de l'ordre de lecture,
  de l'intégrité des entrées, des dates, des caractères parasites et du nombre de pages.
- **Coordonnées hors de Git** : `private/contact.yaml`, mode `--public`, détection des données personnelles
  (`cv check-pii`, hook pre-commit via `cv hooks install`).
- Designs, palettes, locale française et modèle Word fournis par défaut, surchargeables par le dépôt du CV.
- `cv init` : dépôt de CV d'exemple (personne fictive) prêt à l'emploi.
- Workflow GitHub Actions réutilisable `build-cv.yml`.
