import setup_telegram


def test_env_keeps_other_lines(tmp_path, monkeypatch):
    env, example = tmp_path / ".env", tmp_path / ".env.example"
    example.write_text("# подсказка\nTELEGRAM_BOT_TOKEN=\nAI_MODEL=x\n", encoding="utf-8")
    monkeypatch.setattr(setup_telegram, "ENV_FILE", env)
    monkeypatch.setattr(setup_telegram, "EXAMPLE_FILE", example)
    setup_telegram.save_setting("TELEGRAM_BOT_TOKEN", "1:abc")
    setup_telegram.save_setting("NEW", "2")
    assert env.read_text(encoding="utf-8") == (
        "# подсказка\nTELEGRAM_BOT_TOKEN=1:abc\nAI_MODEL=x\nNEW=2\n")


def test_only_person_with_code_becomes_owner(telegram):
    telegram.updates = [
        {"update_id": 1, "message": {"chat": {"id": 999}, "text": "/start"}},
        {"update_id": 2, "message": {"chat": {"id": 100}, "text": "/start secret"}},
    ]
    assert setup_telegram.find_chat_id("secret") == "100"


def test_stranger_without_code_is_ignored(telegram):
    telegram.updates = [{"update_id": 1, "message": {"chat": {"id": 999}, "text": "/start"}}]
    assert setup_telegram.find_chat_id("secret", wait_seconds=0.2) is None
