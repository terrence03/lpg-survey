import json

import pytest
import rsa

from server import storage


@pytest.mark.parametrize("encoding", ["utf-8", "utf-8-sig"])
def test_credentials_toml(tmp_path, monkeypatch, encoding):
    path = tmp_path / "credentials.toml"
    path.write_text('[spreadsheet]\ncheck_in = "a"\nresponse = "b"\n', encoding=encoding)
    monkeypatch.setenv("SECRETS_FILE", str(path))
    assert storage._load_secrets()["spreadsheet"] == {"check_in": "a", "response": "b"}


@pytest.fixture
def keys(tmp_path, monkeypatch):
    monkeypatch.setattr(storage, "_KEY_DIR", tmp_path)
    monkeypatch.setattr(storage, "_http", None)
    monkeypatch.setattr(storage, "_key_digest", None)
    monkeypatch.setattr(storage, "OUTPUT_DIR", tmp_path)
    monkeypatch.setattr(storage, "SECRETS", {"spreadsheet": {"response": "test"}})
    return tmp_path


@pytest.fixture(scope="module")
def key():
    _, private = rsa.newkeys(1024)
    return {
        "type": "service_account",
        "private_key": private.save_pkcs1().decode(),
        "private_key_id": "first",
        "client_email": "test@example.com",
        "token_uri": "https://oauth2.googleapis.com/token",
    }


def test_rotate_without_restart(keys, key):
    path = keys / "download-123.json"
    path.write_text(json.dumps(key))
    client = storage._get_http()
    assert storage._get_http() is client
    path.write_text(json.dumps(dict(key, private_key_id="other")))
    assert storage._get_http().credentials.signer.key_id == "other"
    path.unlink()
    with pytest.raises(ValueError, match="removed"):
        storage._get_http()
    (keys / "another.json").write_text(json.dumps(key))
    assert storage._get_http().credentials.signer.key_id == "first"


def test_json_overrides_legacy(keys, key):
    storage.SECRETS["gcp_service_account"] = key
    assert storage._get_http().credentials.signer.key_id == "first"
    (keys / "new.json").write_text(json.dumps(dict(key, private_key_id="other")))
    assert storage._get_http().credentials.signer.key_id == "other"


def test_invalid_and_multiple_keys(keys, key, caplog):
    path = keys / "key.json"
    path.write_text("secret-data")
    assert storage.append("response", ["column"], [["answer"]]) == "csv"
    assert "answer" in (keys / "survey.csv").read_text()
    assert "secret-data" not in caplog.text
    path.write_text(json.dumps(key))
    (keys / "extra.JSON").write_text("{}")
    with pytest.raises(ValueError, match="Multiple"):
        storage._get_http()
    path.unlink()
    with pytest.raises(ValueError, match="Invalid"):
        storage._get_http()
