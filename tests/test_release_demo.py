"""Private demonstration. Never target an existing owner or configured server."""

import pytest


def test_demo_rejects_network_and_live_parameters():
    import release_demo

    for value in [("192.0.2.1", 443), ("example.invalid", 443), ("127.0.0.1", 11434)]:
        with pytest.raises(PermissionError):
            release_demo.guard(value)
    with pytest.raises(TypeError):
        release_demo.run(database_url="sqlite://")


def test_self_contained_demo(monkeypatch, tmp_path):
    import release_demo

    monkeypatch.setenv("ADA_PROVIDER", "ollama")
    monkeypatch.setenv("ADA_JOURNAL_ROOT", str(tmp_path / "must-not-open"))
    result = release_demo.run()
    assert not (tmp_path / "must-not-open").exists()
    assert list(result) == [
        "isolation",
        "coaching",
        "refusal",
        "evidence",
        "calendar",
        "recovery",
        "privacy",
        "deletion",
        "restore",
        "cleanup",
    ]
    for name, value in result.items():
        print(f"PASS  {name}  {value}")
