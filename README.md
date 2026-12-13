# cvtool

**Release management pour CV.** Un master YAML, des variantes ciblées, des brouillons comparés côte à côte,
une vérification de ce que lisent réellement les ATS, et des versions publiées immuables par la CI.
Construit au-dessus de [RenderCV](https://github.com/rendercv/rendercv).

> *English: a CV-as-code workflow on top of RenderCV — tag-based variants, visual diffs, multi-engine ATS
> checks, private contact data kept out of Git, and immutable versioned releases from CI. The CLI and
> defaults are French-first (typography, locale, Word export for recruitment agencies).*

```
content/master.fr.yaml ──┐
variants/*.yaml ─────────┼─▶ cv draft / compare ─▶ cv bump ─▶ push ─▶ CI : PDF + Word + rapport ATS ─▶ Release
private/contact.yaml ────┘        (local, jetable)    (version)          <variante>/vX.Y (immuable)
```

## Pourquoi, par rapport à RenderCV seul

RenderCV transforme **un** YAML en **un** CV. cvtool gère le cycle de vie de **plusieurs** CV tirés d'une
même source :

| | RenderCV | cvtool |
|---|---|---|
| Variantes depuis un master (tags sur les entrées **et** les puces) | — | ✓ |
| Designs et palettes nommés, versionnés | thèmes | ✓ `meta.version` |
| Brouillons jetables, planche comparative visuelle | — | `cv draft`, `cv compare` |
| Variantes modifiées depuis leur publication | — | `cv status` |
| Versions publiées immuables, reconstructibles à l'identique | — | `cv bump` + CI |
| Vérification ATS sur plusieurs moteurs d'extraction | — | `cv ats` |
| Coordonnées hors de Git, détection de données personnelles | — | `private/`, `cv check-pii` |
| Export Word sobre pour les cabinets de recrutement | — | ✓ |

Si vous cherchez plutôt l'adaptation d'un CV à chaque offre avec de l'IA, regardez
[cvloom](https://github.com/SWEStash/cvloom).

## Démarrer

Prérequis : [uv](https://docs.astral.sh/uv/), `pandoc`, et de préférence `pdftotext` (poppler) pour l'ATS.

```bash
brew install uv pandoc poppler                # macOS ; Debian/Ubuntu : apt install pandoc poppler-utils
uvx --from git+https://github.com/pghumblot/cvtool cv init mon-cv
cd mon-cv && git init && uv sync
uv run cv hooks install                       # refuse tout commit contenant des données personnelles
uv run cv draft exemple-fr                    # → drafts/exemple-fr__classic__ardoise/ (PDF, Word, aperçus, rapport ATS)
```

`cv init` crée un dépôt complet autour d'une personne fictive : remplacez le contenu, gardez la structure.

## Structure d'un dépôt de CV

```
content/master.fr.yaml   contenu, éléments tagués (format RenderCV + clé `tags`)
variants/*.yaml          une variante = tags + design + palette + photo + max_pages + version
private/contact.yaml     e-mail, téléphone, localisation — ignoré par Git (secret CV_CONTACT en CI)
config/                  facultatif : vos designs, palettes, locale (sinon ceux de l'outil)
CHANGELOG.md             journal des versions publiées (alimenté par cv bump)
.github/workflows/cv.yml appelle le workflow réutilisable de cvtool
```

**Tags** : un élément sans tag est présent partout ; un élément tagué n'apparaît que dans les variantes qui
incluent l'un de ses tags. Une puce peut s'écrire `{text: "…", tags: [detail]}`.

## Commandes

| Commande | Rôle |
|---|---|
| `cv init [dossier]` | nouveau dépôt de CV à partir de l'exemple |
| `cv list` | variantes, designs, palettes, brouillons |
| `cv draft <variante> [--design D] [--colors P] [--add-tags T] [--public] [--name N]` | brouillon local + rapport ATS |
| `cv compare <réf> <réf> […] [--pages 1]` | planche côte à côte + différences de contenu et de forme |
| `cv ats <réf ou fichier.pdf> [--against variante]` | vérification ATS seule |
| `cv status [-v]` | variantes modifiées depuis leur dernière Release |
| `cv bump <variante> -m "…"` | nouvelle version + section de CHANGELOG (arbre propre exigé) |
| `cv build [--all] [--public]` | build propre dans `build/`, utilisé par la CI (échoue sur erreur ATS) |
| `cv check-pii [--staged]`, `cv hooks install` | données personnelles dans les fichiers suivis |
| `cv prune` | supprime les vieux brouillons |

Une **référence** est un brouillon, une variante (état actuel), `variante@<ref git>` ou une version publiée
`variante/vX.Y`. Toutes les commandes acceptent `--json` (pratique pour les agents IA).

## Vérification ATS

Un ATS commence par extraire le texte du PDF. `cv ats` fait de même avec trois moteurs (pdftotext, pdfminer,
pdfium) et compare le résultat au contenu attendu :

- **couche texte** : le PDF n'est pas une image ;
- **coordonnées** : nom, e-mail, téléphone retrouvés, et en début de document ;
- **couverture** : part des mots du CV réellement extraits ;
- **ordre de lecture** : titres de section et entrées lus dans l'ordre (les mises en page en colonnes échouent ici) ;
- **intégrité** : chaque entrée suivie de ses propres puces ;
- **dates** : l'année de chaque entrée lue à proximité ;
- **caractères** : icônes extraites en caractères privés, glyphes illisibles, ligatures ;
- **longueur** : `max_pages` de la variante.

Chaque build écrit `ats-report.md` et les textes extraits (`ats/<moteur>.txt`) : c'est exactement ce que lit
le logiciel du recruteur. La CI échoue sur une erreur (option `ats-warn-only` pour seulement la signaler).

## Données personnelles

- Les coordonnées vivent dans `private/contact.yaml`, ignoré par Git, et sont fusionnées dans l'en-tête au rendu.
- `--public` les remplace par le bloc `public:` de ce fichier (clé absente = retirée) : pour un CV publié en ligne.
- `cv check-pii` cherche dans les fichiers suivis vos coordonnées privées (le téléphone chiffre à chiffre,
  quel que soit son format), tout numéro de téléphone, toute adresse e-mail hors domaines d'exemple et tout PDF
  suivi par erreur. `pii: ok` sur une ligne la marque comme volontaire ; un fichier `.pii-ignore`
  liste des chemins à ignorer (`tests/*`).
- En CI, le contenu de `private/contact.yaml` est fourni par le secret `CV_CONTACT`.

## CI et publication

Dans le dépôt du CV (créé par `cv init`) :

```yaml
jobs:
  cv:
    uses: pghumblot/cvtool/.github/workflows/build-cv.yml@v1.0.0
    secrets:
      CV_CONTACT: ${{ secrets.CV_CONTACT }}
```

À chaque push sur `main`, toutes les variantes sont construites (PDF, Word, YAML assemblé, rapport ATS en
artefacts et dans le résumé du job). Une variante dont `version:` n'a pas encore de tag est publiée en Release
`<variante>/vX.Y`, avec la traçabilité : commit, version de cvtool, design et sa version, palette, tags, pages,
statut ATS. Une version publiée n'est jamais écrasée.

**Numérotation** : la majeure est commune (génération du CV), la mineure propre à chaque variante.

## Designs fournis

`classic`, `encre`, `hybride`, `hybride-gauche`, `hybride-gauche-justifie`, `harvard-couleur` (voir [DESIGNS.md](DESIGNS.md)), et des
palettes nommées. Un fichier du même nom dans `config/` de votre dépôt l'emporte. Repères disponibles dans les
gabarits : `⟦accent⟧…⟦/⟧` (couleur `company` de la palette) et `⟦muted⟧…⟦/⟧` (gris discret).

## Faire évoluer l'outil sans casser son CV

Le dépôt du CV fige la version de cvtool (`uv.lock`) :

```bash
uv lock --upgrade-package cvtool     # monter de version quand vous le décidez
uv pip install -e ../cvtool          # ou développer l'outil en local contre votre vrai CV
```

## Licence

[MIT](LICENSE) © 2026 Pierre-Georges Humblot. RenderCV est distribué sous licence MIT ; les polices fournies
par `rendercv-fonts` gardent leurs licences respectives.
