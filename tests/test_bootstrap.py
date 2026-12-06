from steam_recommender import __version__
from steam_recommender.utils.config import load_yaml_config
from steam_recommender.utils.paths import find_project_root


def test_package_bootstrap() -> None:
    root = find_project_root()
    config = load_yaml_config(root / "configs" / "evaluation.yaml")

    assert __version__ == "0.1.0"
    assert (root / "pyproject.toml").is_file()
    assert config["evaluation"]["random_state"] == 42
