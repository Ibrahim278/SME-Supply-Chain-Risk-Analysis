"""Custom DeepEval judge model backed by OpenRouter via srmf/llm.py."""
from __future__ import annotations

import os

from deepeval.models import DeepEvalBaseLLM
from langchain_core.messages import HumanMessage
from langchain_openai import ChatOpenAI
from pydantic import BaseModel as PydanticBaseModel

from srmf import config


_DEFAULT_JUDGE_MODEL = "openai/gpt-4.1"


def _extract_text(content: str | list) -> str:
    """Normalize AIMessage.content to a plain string.

    LangChain AIMessage.content may be a string or a list of content blocks
    (dicts with ``type`` and ``text`` keys, or plain strings).
    """
    if isinstance(content, list):
        return "".join(
            part.get("text", str(part)) if isinstance(part, dict) else str(part)
            for part in content
        )
    return str(content)


class OpenRouterJudge(DeepEvalBaseLLM):
    """DeepEval judge model routing through OpenRouter.

    Wraps ``ChatOpenAI`` using the same OpenRouter config pattern as
    ``srmf/llm.py``.  Configured via:

    * ``model`` param or ``EVAL_JUDGE_MODEL`` env var
      (default: ``openai/gpt-4.1``)
    * ``api_key`` param or ``OPENROUTER_API_KEY`` env var
    * ``base_url`` param (default: ``https://openrouter.ai/api/v1``)

    The judge model is intentionally separate from the pipeline model
    (requirement D-15) so evaluation uses an independent LLM.
    """

    def __init__(
        self,
        model: str | None = None,
        api_key: str | None = None,
        base_url: str | None = None,
    ) -> None:
        resolved_model = (
            model
            or os.environ.get("EVAL_JUDGE_MODEL")
            or _DEFAULT_JUDGE_MODEL
        )
        resolved_key = api_key or config.OPENROUTER_API_KEY
        resolved_base = base_url or config.OPENROUTER_BASE_URL

        self._model_name = resolved_model
        model_kwargs: dict = {}
        if config.LLM_REASONING_EFFORT:
            model_kwargs["reasoning_effort"] = config.LLM_REASONING_EFFORT
        self._llm = ChatOpenAI(
            model=resolved_model,
            openai_api_key=resolved_key,
            openai_api_base=resolved_base,
            temperature=0.0,
            model_kwargs=model_kwargs,
        )

        # Parent __init__ calls load_model() and sets self.model / self.name.
        # _llm must exist before this call.
        super().__init__(model=resolved_model)

    # ------------------------------------------------------------------
    # Required abstract methods
    # ------------------------------------------------------------------

    def load_model(self) -> ChatOpenAI:
        """Return the underlying ChatOpenAI instance."""
        return self._llm

    def get_model_name(self) -> str:
        return self._model_name

    def generate(self, prompt: str, schema: type[PydanticBaseModel] | None = None) -> str | PydanticBaseModel:
        """Synchronous text generation.

        When *schema* is provided, uses ``with_structured_output`` so the
        LLM returns a validated Pydantic instance directly.
        """
        if schema is not None:
            structured_llm = self._llm.with_structured_output(schema)
            return structured_llm.invoke([HumanMessage(content=prompt)])

        response = self._llm.invoke([HumanMessage(content=prompt)])
        return _extract_text(response.content)

    async def a_generate(self, prompt: str, schema: type[PydanticBaseModel] | None = None) -> str | PydanticBaseModel:
        """Async text generation.

        When *schema* is provided, uses ``with_structured_output`` so the
        LLM returns a validated Pydantic instance directly.
        """
        if schema is not None:
            structured_llm = self._llm.with_structured_output(schema)
            return await structured_llm.ainvoke([HumanMessage(content=prompt)])

        response = await self._llm.ainvoke([HumanMessage(content=prompt)])
        return _extract_text(response.content)


# Alias for backward compatibility with plans referencing the original name.
EvalJudgeLLM = OpenRouterJudge
