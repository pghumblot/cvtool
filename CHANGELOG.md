# Journal des versions de cvtool

## v1.0.3 — 2026-12-13

- **Design `hybride-gauche` v3** : espace sous le nom porté de 0,3 à 0,5 cm.
- **Nouveau design `hybride-gauche-justifie` v1** : hybride-gauche v3 avec texte justifié sans césure.
- **`overrides` d'une variante** : appliqués après les coordonnées de `private/contact.yaml`, ils l'emportent
  désormais sur elles. Une valeur `null` retire le champ (ex. `overrides: {location: null}` pour masquer la ville).

## v1.0.2 — 2026-12-13

- **Design `hybride-gauche` v2** : URL LinkedIn et GitHub en clair à côté des icônes, dates en gras
  après le poste ou le diplôme au lieu d'une colonne à droite (mieux lues par les ATS).

## v1.0.1 — 2026-12-13

- **Repères de gabarit** `⟦accent⟧…⟦/⟧` et `⟦muted⟧…⟦/⟧` : la compilation Typst ne plante plus
  (« unclosed delimiter ») quand une entrée n'a pas un champ du gabarit (SUMMARY, LOCATION…).
  RenderCV retirait alors le `⟦/⟧` placé en fin de ligne, ou tronquait un repère collé au champ absent.
  Un repère ouvert est maintenant fermé en fin de sa ligne ; un repère vide, orphelin ou tronqué est retiré.
- Export Word et texte comparé par la vérification ATS : les débris de repères sont aussi retirés.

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
