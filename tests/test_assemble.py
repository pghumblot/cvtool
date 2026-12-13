from cvtool import assemble as A


def test_tags_filtrent_sections_et_puces(project):
    core = A.assemble(project, A.load_spec(project, "exemple-fr")).doc["cv"]
    full = A.assemble(project, A.load_spec(project, "exemple-fr-remote")).doc["cv"]
    exp_core = core["sections"]["Expérience professionnelle"][0]["highlights"]
    exp_full = full["sections"]["Expérience professionnelle"][0]["highlights"]
    assert len(exp_full) == len(exp_core) + 1                     # puce `detail`
    assert len(full["sections"]["Profil"]) == 2                   # paragraphe `remote`
    assert "custom_connections" not in core and full["custom_connections"]
    assert all("tags" not in str(e) for e in core["sections"].values())


def test_contact_prive_fusionne(project):
    asm = A.assemble(project, A.load_spec(project, "exemple-fr"))
    assert asm.doc["cv"]["email"] == "camille.martin@example.com"
    assert asm.doc["cv"]["phone"].startswith("+33")
    assert asm.meta["contact"] == "private"


def test_mode_public_remplace_et_retire(project):
    spec = A.load_spec(project, "exemple-fr")
    spec.public = True
    cv = A.assemble(project, spec).doc["cv"]
    assert cv["email"] == "contact@example.com"
    assert "phone" not in cv
    assert A.assemble(project, spec).meta["contact"] == "public"


def test_overrides_apres_contact_null_retire(project):
    spec = A.load_spec(project, "exemple-fr")
    spec.overrides = {"location": None, "headline": "Titre remplacé"}
    cv = A.assemble(project, spec).doc["cv"]
    assert "location" not in cv                                   # retiré malgré private/contact.yaml
    assert cv["headline"] == "Titre remplacé"
    assert A.assemble(project, A.load_spec(project, "exemple-fr")).doc["cv"].get("location")  # témoin


def test_sans_fichier_contact_le_master_fait_foi(project):
    (project / "private" / "contact.yaml").unlink()
    asm = A.assemble(project, A.load_spec(project, "exemple-fr"))
    assert "phone" not in asm.doc["cv"] and asm.meta["contact"] == "master"


def test_designs_et_palettes_fournis_puis_surcharges(project):
    names = {d["name"]: d for d in A.list_designs(project)}
    assert {"classic", "encre", "hybride-gauche"} <= set(names)
    assert names["classic"]["source"] == "outil"
    (project / "config" / "designs").mkdir(parents=True)
    (project / "config" / "designs" / "classic.yaml").write_text("meta: {version: 7}\ndesign: {theme: classic}\n")
    (project / "config" / "palettes.yaml").write_text("palettes: {ardoise: 'rgb(1, 2, 3)'}\n")
    names = {d["name"]: d for d in A.list_designs(project)}
    assert names["classic"]["source"] == "dépôt" and names["classic"]["version"] == 7
    assert A.list_palettes(project)["ardoise"] == "rgb(1, 2, 3)"
    assert "nuit" in A.list_palettes(project)                     # les autres restent disponibles
