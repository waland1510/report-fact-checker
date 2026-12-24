from fact_checker.__main__ import main


def test_a_missing_setting_is_a_message_not_a_traceback(monkeypatch, capsys, tmp_path):
    monkeypatch.delenv("RFC_FOUNDRY_ENDPOINT", raising=False)
    report = tmp_path / "r.md"
    report.write_text("Verdun had 5 trips.")

    assert main(["check", str(report)]) == 2
    assert "RFC_FOUNDRY_ENDPOINT" in capsys.readouterr().err


def test_the_offline_evals_pass(monkeypatch, capsys):
    monkeypatch.delenv("RFC_MODE", raising=False)

    assert main(["evals", "--report", "stations"]) == 0
    assert "| stations | 1 | 4 of 4 | 0 | 0 of 22 | 26 of 26 |" in capsys.readouterr().out
