from StreamMind.core.groq_service import GroqService


def test_clean_title_limits_words_and_punctuation():
    service = GroqService.__new__(GroqService)

    title = service._clean_title('"Title: Streaming Groq Chat API Today."')

    assert title == "Streaming Groq Chat API Today"


def test_configure_updates_runtime_settings():
    service = GroqService.__new__(GroqService)
    service.model = "old-model"
    service.temperature = 1
    service.max_tokens = 1024
    service.max_history_messages = 20

    service.configure(
        model="new-model",
        temperature=0.3,
        max_tokens=256,
        max_history_messages=8,
    )

    assert service.model == "new-model"
    assert service.temperature == 0.3
    assert service.max_tokens == 256
    assert service.max_history_messages == 8
