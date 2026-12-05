import pytest

from app.core.config import Settings
from app.core.errors import AIProviderNotConfiguredError
from app.schemas.contracts import ClauseComparisonRequest, ClauseInput, RiskLevel
from app.services.ai import ContractAIService


@pytest.mark.asyncio
async def test_ai_service_routes_structured_calls_to_ollama_by_default(tmp_path, monkeypatch):
    settings = Settings(
        chroma_persist_directory=tmp_path / "chroma",
        llm_provider="ollama",
        ollama_chat_model="llama3.1:8b",
    )
    service = ContractAIService(settings)

    async def fake_ollama(schema, messages, model_name):
        assert schema.__name__ == "ClauseComparisonResponse"
        assert messages
        assert model_name == "llama3.1:8b"
        return schema(
            alignment_score=0.82,
            risk_delta=RiskLevel.LOW,
            summary="The clauses are aligned.",
            missing_terms=[],
            material_deviations=[],
            negotiation_points=["Keep the current position."],
        )

    monkeypatch.setattr(service, "_invoke_ollama_structured", fake_ollama)

    response = await service.compare_clauses(
        ClauseComparisonRequest(
            source_clause=ClauseInput(
                text="Customer may terminate after a thirty day cure period."
            ),
            counterparty_clause=ClauseInput(
                text="Customer may terminate after thirty days notice."
            ),
            use_llm=True,
        )
    )

    assert response.alignment_score == 0.82
    assert response.risk_delta == RiskLevel.LOW


@pytest.mark.asyncio
async def test_ai_service_can_override_provider_per_request(tmp_path, monkeypatch):
    settings = Settings(
        chroma_persist_directory=tmp_path / "chroma",
        llm_provider="ollama",
        ollama_chat_model="llama3.1:8b",
        openai_model="gpt-5",
    )
    service = ContractAIService(settings)

    async def fake_openai(schema, messages, model_name):
        assert schema.__name__ == "ClauseComparisonResponse"
        assert messages
        assert model_name == "gpt-5"
        return schema(
            alignment_score=0.91,
            risk_delta=RiskLevel.LOW,
            summary="OpenAI was selected for this request.",
            missing_terms=[],
            material_deviations=[],
            negotiation_points=[],
        )

    monkeypatch.setattr(service, "_invoke_openai_structured", fake_openai)

    response = await service.compare_clauses(
        ClauseComparisonRequest(
            source_clause=ClauseInput(text="Either party may terminate with notice."),
            counterparty_clause=ClauseInput(text="Either party may terminate with notice."),
            use_llm=True,
            llm_provider="openai",
            llm_model="gpt-5",
        )
    )

    assert response.summary == "OpenAI was selected for this request."


def test_provider_model_resolution_uses_configured_model_ids(tmp_path):
    service = ContractAIService(
        Settings(
            chroma_persist_directory=tmp_path / "chroma",
            ai_provider_models={"anthropic": "claude-test"},
        )
    )

    assert service._resolve_chat_model("anthropic") == "claude-test"
    assert service._resolve_chat_model("ollama") == "llama3.1:8b"


def test_provider_without_model_id_has_clear_configuration_error(tmp_path):
    service = ContractAIService(Settings(chroma_persist_directory=tmp_path / "chroma"))

    with pytest.raises(AIProviderNotConfiguredError, match="AI_PROVIDER_MODELS"):
        service._resolve_chat_model("google")


def test_provider_enum_exposes_supported_hosted_options():
    from app.core.ai_providers import PROVIDER_LABELS

    assert len(PROVIDER_LABELS) == 12
    assert PROVIDER_LABELS["bedrock"] == "Amazon Bedrock"
    assert PROVIDER_LABELS["xai"] == "xAI Grok"
