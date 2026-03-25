"""Constrained LLM call for hypothesis synthesis."""

import json
import re
from dataclasses import dataclass
from typing import Optional

import structlog

from atl.llm.client import LLMClient

logger = structlog.get_logger()


@dataclass
class SynthesisResult:
    """Container for LLM synthesis output + raw artifacts."""
    parsed: Optional[dict]      # The parsed JSON output (None if JSON extraction failed)
    raw_response: str           # Raw text from the LLM (before JSON extraction)
    system_prompt: str          # The system prompt sent
    user_prompt: str            # The user prompt sent
    model: str                  # Model used
    provider: str               # Provider used
    latency_ms: float           # LLM call latency


class LLMSynthesizer:
    """Step 4: Constrained LLM synthesis with strict output schema."""

    def __init__(self, client: Optional[LLMClient] = None) -> None:
        self.client = client or LLMClient()

    async def synthesize(
        self,
        system_prompt: str,
        user_prompt: str,
        session_id: str,
        turn_number: int,
    ) -> Optional[SynthesisResult]:
        """
        Call LLM with constrained prompt. Returns SynthesisResult or None on failure.
        """
        logger.info("reasoning.llm_called", session_id=session_id, turn=turn_number)

        from atl.llm.errors import LLMError

        try:
            llm_response = await self.client.complete(
                system=system_prompt,
                user=user_prompt,
                max_tokens=4096,
            )
            raw_response = llm_response.text

            # Extract JSON from response
            parsed = self._extract_json(raw_response)
            logger.info(
                "reasoning.llm_response",
                session_id=session_id,
                turn=turn_number,
                success=parsed is not None,
            )
            return SynthesisResult(
                parsed=parsed,
                raw_response=raw_response,
                system_prompt=system_prompt,
                user_prompt=user_prompt,
                model=llm_response.model,
                provider=llm_response.provider,
                latency_ms=llm_response.latency_ms,
            )

        except LLMError:
            # Let structured LLM errors propagate so the engine can surface them
            raise
        except Exception as e:
            logger.error(
                "reasoning.llm_failed",
                session_id=session_id,
                turn=turn_number,
                error=str(e),
            )
            return None

    def _extract_json(self, text: str) -> Optional[dict]:
        """Extract JSON from LLM response, handling common formatting issues."""
        # Try direct parse first
        text = text.strip()
        try:
            return json.loads(text)
        except json.JSONDecodeError:
            pass

        # Try extracting from markdown code block
        json_match = re.search(r"```(?:json)?\s*(\{.*?\})\s*```", text, re.DOTALL)
        if json_match:
            try:
                return json.loads(json_match.group(1))
            except json.JSONDecodeError:
                pass

        # Try finding first { to last }
        start = text.find("{")
        end = text.rfind("}")
        if start != -1 and end != -1:
            try:
                return json.loads(text[start : end + 1])
            except json.JSONDecodeError:
                pass

        return None
