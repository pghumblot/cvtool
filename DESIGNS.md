# Journal des designs

Chaque design (`config/designs/<nom>.yaml`) porte un numéro dans `meta.version`.
Toute modification visible d'un design existant incrémente ce numéro et ajoute une ligne ici.
Une Release indique toujours le design et sa version utilisés.

## classic
- **v1** — 2026-12-09 — Thème classic retouché (A4, marges 1,4/1,6 cm, alignement à gauche, libellés « : »).

## encre (A)
- **v1** — 2026-12-09 — ink × classic : EB Garamond petites capitales pour nom et titres, Source Sans 3 pour le texte,
  en-tête à gauche, photo à droite, titres avec trait plein fin, icônes de contact, entreprises en couleur d'accent,
  contexte en gris.

## hybride (C)
- **v1** — 2026-12-09 — ink × harvard : EB Garamond petites capitales, titres centrés entre deux traits,
  en-tête centré, icônes de contact, entreprises en couleur d'accent, contexte en gris.

## hybride-gauche (C, en-tête à gauche)
- **v1** — 2026-12-09 — hybride avec en-tête aligné à gauche et photo à droite.
- **v2** — 2026-12-13 — lisibilité ATS : URL LinkedIn et GitHub en clair à côté des icônes,
  dates en gras écrites après le poste ou le diplôme au lieu d'une colonne à droite.
- **v3** — 2026-12-13 — espace sous le nom porté de 0,3 à 0,5 cm : le « g » du nom ne touche plus le titre.

## hybride-gauche-justifie (C, en-tête à gauche, texte justifié)
- **v1** — 2026-12-13 — hybride-gauche v3 avec texte justifié sans césure : les mots ne sont pas coupés,
  la lecture ATS reste identique à l'alignement à gauche.

## harvard-couleur (B)
- **v1** — 2026-12-09 — harvard en couleur : XCharter partout, titres centrés entre deux traits.

# Palettes (`config/palettes.yaml`)

- 2026-12-09 — bleu-nuit, ardoise, bleu-vif (#2471F5), indigo (#4124F5), violet (#A824F5), nuit (#040070),
  petrole, graphite ; multi-tons nuit-indigo, nuit-bleu, nuit-trio.
