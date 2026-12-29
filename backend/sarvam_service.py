
import os
import json
import httpx

from dotenv import load_dotenv

load_dotenv()

SARVAM_URL = "https://api.sarvam.ai/v2/chat/completions"
SARVAM_MODEL = "sarvam-105b"


async def generate_explanation(comparison: dict, language: str):

    api_key = os.getenv("SARVAM_API_KEY")

    if not api_key:
        raise RuntimeError("Sarvam API key is not configured.")

    language_names = {
        "te": "Telugu",
        "hi": "Hindi",
        "en": "English"
    }

    if language not in language_names:
        raise ValueError("Unsupported explanation language.")

    language_name = language_names[language]

    system_prompt = f"""
You are BillTruth, an electricity bill explanation assistant.

Explain the supplied verified electricity bill comparison in {language_name}.

Rules:
- Respond directly with the explanation.
- Never recalculate or modify numerical values.
- Never invent tariff rules, taxes or surcharge explanations.
- Clearly distinguish observed changes from possible causes.
- Mention that tariff details require verification.
- Give two practical questions the consumer can ask their provider.
- Be concise, clear and empathetic.
"""

    payload = {
        "model": SARVAM_MODEL,
        "messages": [
            {
                "role": "system",
                "content": system_prompt
            },
            {
                "role": "user",
                "content": (
                    "Explain these verified BillTruth results:\n"
                    + json.dumps(comparison, ensure_ascii=False)
                )
            }
        ],
        "temperature": 0.3,
        "reasoning_effort": "none",
        "max_tokens": 1000
    }

    async with httpx.AsyncClient(timeout=60.0) as client:

        response = await client.post(
            SARVAM_URL,
            headers={
                "api-subscription-key": api_key,
                "Content-Type": "application/json"
            },
            json=payload
        )

        response.raise_for_status()

        result = response.json()

    choices = result.get("choices", [])

    if not choices:
        raise RuntimeError("Sarvam returned no choices.")

    choice = choices[0]
    message = choice.get("message", {})
    content = message.get("content")

    print("SARVAM DIAGNOSTICS:", {
        "finish_reason": choice.get("finish_reason"),
        "content": repr(content)[:300],
        "reasoning_content_present": bool(
            message.get("reasoning_content")
        ),
        "usage": result.get("usage")
    })

    if not isinstance(content, str) or not content.strip():
        raise RuntimeError(
            "Sarvam returned an empty explanation. "
            f"Finish reason: {choice.get('finish_reason')}"
        )

    return content.strip()
