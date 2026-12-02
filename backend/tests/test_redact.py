from app.security.redact import REDACTED, contains_secret, redact, redact_text


def test_redacts_openai_key_in_text():
    out = redact_text("minha chave é sk-abcdefghijklmnopqrstuvwxyz123456")
    assert "sk-abc" not in out and REDACTED in out


def test_redacts_password_assignment():
    assert "hunter2" not in redact_text("senha: hunter2")


def test_redacts_secret_keys_in_dicts():
    data = {"api_key": "123", "nested": {"password": "x", "path": "C:/a"}, "items": ["token=abc"]}
    out = redact(data)
    assert out["api_key"] == REDACTED
    assert out["nested"]["password"] == REDACTED
    assert out["nested"]["path"] == "C:/a"
    assert "abc" not in out["items"][0]


def test_contains_secret():
    assert contains_secret("Bearer abcdefghijklmnopqrstuvwxyz")
    assert not contains_secret("abra o VS Code")
