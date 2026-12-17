
"""Optional live integration test for Groq.

Run from the PracticeDesk project root:
python -m pytest -v -s tests/test_groq_live.py
"""

import os

import pytest
from dotenv import load_dotenv

load_dotenv()


def test_live_groq_gpt_oss_20b_answers_from_supplied_evidence():
    if not os.getenv("GROQ_API_KEY"):
        pytest.skip("GROQ_API_KEY is not configured")

    from backend.rag_routes import generate_llm_answer

    evidence = [
        {
            "filename": "integration-test-agreement.pdf",
            "page_number": 4,
            "content": (
                "The customer must submit a written payment dispute "
                "within 30 calendar days after receiving the invoice."
            ),
        }
    ]

    result, provider_status = generate_llm_answer(
        "What is the deadline for submitting a written payment dispute?",
        evidence,
    )

    assert provider_status == "available", (
        "Groq did not return a usable response. Check the API key, "
        "account quota and model configuration. "
        "The API key is never printed."
    )

    assert result is not None
    assert result["model"] == os.getenv(
        "GROQ_MODEL", "openai/gpt-oss-20b"
    )
    assert result["has_answer"] is True
    assert isinstance(result["answer"], str)
    assert result["answer"].strip()
    assert "30" in result["answer"]
