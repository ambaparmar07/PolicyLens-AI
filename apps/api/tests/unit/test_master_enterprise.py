import pytest
from app.core.security_kms import PIIMasker
from app.services.agent_framework import ResearchAgent, ToolRegistry


def test_pii_masker_redacts_sensitive_information() -> None:
    raw_text = "Contact user john.doe@example.com or call 555-123-4567 regarding SSN 000-12-3456."
    masked = PIIMasker.mask_pii(raw_text)
    assert "john.doe@example.com" not in masked
    assert "[MASKED_EMAIL]" in masked
    assert "[MASKED_SSN]" in masked
    assert "[MASKED_PHONE]" in masked


def test_tool_registry_and_agent_execution() -> None:
    registry = ToolRegistry()
    registry.register("calc", lambda a, b: a + b)
    res = registry.execute("calc", a=10, b=20)
    assert res == 30

    agent = ResearchAgent(registry)
    result = agent.run("Enterprise compliance framework")
    assert result["status"] == "completed"
