"""Connections to OpenAI and Claude. Each reply has a fixed shape and a known price."""

from dataclasses import dataclass
from decimal import Decimal
from typing import Literal

import anthropic
import openai
from langsmith import traceable
from pydantic import BaseModel, ValidationError

from app.ai import OutOfCredit, TemporaryFailure
from app.config import Settings


@dataclass(frozen=True)
class Price:
    """US dollars for a million tokens."""

    input: Decimal
    output: Decimal

    def cost(self, input_tokens: int, output_tokens: int) -> Decimal:
        return (self.input * input_tokens + self.output * output_tokens) / 1_000_000


# Checked on 2026-12-27. Claude's price holds for prompts of up to 100,000 tokens; ours are shorter.
PRICES = {
    "gpt-6-luna": Price(Decimal("0.10"), Decimal("0.50")),
    "claude-haiku-5-5": Price(Decimal("0.10"), Decimal("0.50")),
}


@dataclass(frozen=True)
class Request[T: BaseModel]:
    model: str
    instructions: str
    text: str
    answer_type: type[T]
    max_tokens: int  # thinking included
    effort: Literal["low", "medium", "high"] = "low"

    @property
    def max_cost_usd(self) -> Decimal:
        # A token is about 4 characters of English. Counting 3 bytes leaves room for other languages
        # and for the answer's shape, which is sent along.
        size = len((self.instructions + self.text).encode()) // 3 + 1000
        return PRICES[self.model].cost(size, self.max_tokens)


@dataclass(frozen=True)
class ModelReply[T: BaseModel]:
    answer: T
    cost_usd: Decimal
    input_tokens: int
    output_tokens: int


class Models:
    def __init__(self, settings: Settings) -> None:
        # Their own retries are off: the budget would not see them.
        timeout = settings.call_timeout_seconds
        self._openai = openai.AsyncOpenAI(
            api_key=settings.openai_api_key.get_secret_value(), max_retries=0, timeout=timeout
        )
        self._claude = anthropic.AsyncAnthropic(
            api_key=settings.anthropic_api_key.get_secret_value(), max_retries=0, timeout=timeout
        )

    async def reply[T: BaseModel](self, request: Request[T]) -> ModelReply[T]:
        send = self._ask_claude if request.model.startswith("claude") else self._ask_openai
        try:
            return await _traced(send, request)
        except ValidationError as error:
            raise TemporaryFailure("the reply did not have the right shape") from error

    async def _ask_openai[T: BaseModel](self, request: Request[T]) -> ModelReply[T]:
        try:
            response = await self._openai.responses.parse(
                model=request.model,
                instructions=request.instructions,
                input=request.text,
                text_format=request.answer_type,
                max_output_tokens=request.max_tokens,
                reasoning={"effort": request.effort},
                store=False,
            )
        except openai.RateLimitError as error:
            if error.code in ("insufficient_quota", "billing_hard_limit_reached"):
                raise OutOfCredit("OpenAI") from error
            raise TemporaryFailure("OpenAI is busy", Decimal(0)) from error
        except openai.APITimeoutError as error:
            raise TemporaryFailure("OpenAI was too slow") from error
        except (openai.APIConnectionError, openai.InternalServerError) as error:
            raise TemporaryFailure("OpenAI is not working", Decimal(0)) from error
        used = response.usage
        tokens = (used.input_tokens, used.output_tokens) if used else (0, request.max_tokens)
        return _reply(request, response.output_parsed, *tokens)

    async def _ask_claude[T: BaseModel](self, request: Request[T]) -> ModelReply[T]:
        try:
            message = await self._claude.messages.parse(
                model=request.model,
                system=request.instructions,
                messages=[{"role": "user", "content": request.text}],
                output_format=request.answer_type,
                output_config={"effort": request.effort},
                thinking={"type": "adaptive"},
                max_tokens=request.max_tokens,
            )
        except anthropic.APITimeoutError as error:
            raise TemporaryFailure("Claude was too slow") from error
        except anthropic.APIConnectionError as error:
            raise TemporaryFailure("Claude is not working", Decimal(0)) from error
        except anthropic.APIStatusError as error:
            if error.status_code == 402 or "credit balance" in str(error).lower():
                raise OutOfCredit("Anthropic") from error
            if error.status_code in (408, 409, 429) or error.status_code >= 500:
                raise TemporaryFailure("Claude is busy", Decimal(0)) from error
            raise
        used = message.usage
        return _reply(request, message.parsed_output, used.input_tokens, used.output_tokens)


def _reply[T: BaseModel](
    request: Request[T], answer: T | None, input_tokens: int, output_tokens: int
) -> ModelReply[T]:
    cost = PRICES[request.model].cost(input_tokens, output_tokens)
    if answer is None:  # refused, or cut off before the end
        raise TemporaryFailure("the reply had no usable answer", cost)
    return ModelReply(answer, cost, input_tokens, output_tokens)


async def _traced[T: BaseModel](send, request: Request[T]) -> ModelReply[T]:
    @traceable(
        run_type="llm",
        name=request.answer_type.__name__,
        metadata={
            "ls_provider": "anthropic" if request.model.startswith("claude") else "openai",
            "ls_model_name": request.model,
        },
        process_outputs=lambda reply: {
            "answer": reply.answer.model_dump(),
            "usage_metadata": {
                "input_tokens": reply.input_tokens,
                "output_tokens": reply.output_tokens,
                "total_tokens": reply.input_tokens + reply.output_tokens,
            },
        },
    )
    async def call(instructions: str, text: str) -> ModelReply[T]:
        return await send(request)

    return await call(request.instructions, request.text)
