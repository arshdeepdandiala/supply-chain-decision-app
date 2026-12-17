import decision_app


def test_package_imports() -> None:
    assert decision_app.__version__ == "0.1.0"
