import pytest

from cvtool.scaffold import init


def test_init_cree_un_depot_complet(tmp_path):
    res = init(tmp_path)
    for f in (".gitignore", "private/contact.yaml", ".github/workflows/cv.yml", "content/master.fr.yaml",
              "variants/exemple-fr.yaml", "AGENTS.md", "CHANGELOG.md", "pyproject.toml"):
        assert f in res["files"], f
    assert "private/" in (tmp_path / ".gitignore").read_text()


def test_init_refuse_d_ecraser(tmp_path):
    init(tmp_path)
    with pytest.raises(SystemExit):
        init(tmp_path)
    init(tmp_path, force=True)
