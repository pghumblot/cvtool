import subprocess

from cvtool import pii


def _add(project, rel, text):
    p = project / rel
    p.parent.mkdir(parents=True, exist_ok=True)
    p.write_text(text)
    subprocess.run(["git", "add", "-f", rel], cwd=project, check=True)


def test_exemple_propre(project):
    assert pii.scan(project) == []


def test_telephone_prive_detecte_quel_que_soit_le_format(project):
    _add(project, "notes.md", "Appelez le 06.00.00.00.00 ou +33600000000\n")
    kinds = {h.kind for h in pii.scan(project)}
    assert kinds == {"téléphone privé"}


def test_numero_et_email_generiques(project):
    _add(project, "content/x.yaml", "phone: 04 72 11 22 33\nemail: jean.dupont@gmail.com\nwhen: 2024-05\n")
    kinds = sorted(h.kind for h in pii.scan(project))
    assert kinds == ["adresse e-mail", "numéro de téléphone"]


def test_marqueur_et_domaines_exemple_ignores(project):
    _add(project, "doc.md", "tel 04 72 11 22 33  # pii: ok\nmail x@example.com, y@users.noreply.github.com\n")
    assert pii.scan(project) == []


def test_pdf_suivi_signale(project):
    _add(project, "cv.pdf", "%PDF-1.7")
    assert [h.kind for h in pii.scan(project)] == ["document généré"]


def test_staged_et_hook(project):
    _add(project, "a.md", "06 11 22 33 44\n")
    assert pii.scan(project, staged=True)
    hook = pii.install_hook(project)
    assert hook.exists() and "check-pii --staged" in hook.read_text()


def test_fichier_pii_ignore(project):
    _add(project, "tests/fixture.md", "06 11 22 33 44\n")
    assert pii.scan(project)
    (project / ".pii-ignore").write_text("# fixtures de test\ntests/*\n")
    assert pii.scan(project) == []
