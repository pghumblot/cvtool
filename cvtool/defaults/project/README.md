# Mon CV

CV géré « as code » avec [cvtool](https://github.com/pghumblot/cvtool).

```bash
uv sync                 # installe cvtool (version figée par uv.lock)
uv run cv hooks install # bloque tout commit contenant des données personnelles
uv run cv draft exemple-fr
```

Voir la documentation de cvtool pour le détail des commandes.
