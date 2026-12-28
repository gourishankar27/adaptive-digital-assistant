from test_journal import change, journal, post, save_entry


def test_global_preview_cannot_bypass_per_file_review(harness, tmp_path, monkeypatch):
    h = harness
    path, _ = journal(h, tmp_path, monkeypatch)
    entry = change()
    f, receipt = save_entry(h, path, entry)
    url = "/v1/security/deletion-previews"
    assert post(h, url, {}).status_code == 409
    assert f.exists()
    removal = change(
        action="delete",
        entry_id=entry["entry_id"],
        expected_hash=receipt["revision"],
        day=None,
        text=None,
    )
    save_entry(h, path, removal)
    assert post(h, url, {}).status_code == 201
