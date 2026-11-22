"""Money is stored in integer micro-euros and rounded upward per charge."""

from dataclasses import dataclass
from decimal import Decimal, ROUND_CEILING
from typing import Literal

from pydantic import BaseModel, Field, model_validator


MAX_INPUT_TOKENS = 8192
MAX_OUTPUT_TOKENS = 128


class Inference(BaseModel):
    prompt: str = Field(min_length=1, max_length=4096)
    complexity: Literal["simple", "complex"] = "simple"

    @model_validator(mode="after")
    def check_byte_length(self):
        if len(self.prompt.encode()) > 7900:
            raise ValueError("prompt exceeds the upstream token reservation envelope")
        return self


class Usage(BaseModel):
    input: int = Field(ge=0)
    cached: int = Field(ge=0)
    output: int = Field(ge=0)

    @model_validator(mode="after")
    def check_cached(self):
        if self.cached > self.input:
            raise ValueError("cached tokens exceed input tokens")
        return self


@dataclass(frozen=True)
class Price:
    input: Decimal
    cached: Decimal
    output: Decimal

    def cost(self, usage: Usage) -> int:
        cost = (
            (usage.input - usage.cached) * self.input
            + usage.cached * self.cached
            + usage.output * self.output
        )
        return int(cost.to_integral_value(rounding=ROUND_CEILING))

    def reserve(self) -> int:
        return self.cost(Usage(input=MAX_INPUT_TOKENS, cached=0, output=MAX_OUTPUT_TOKENS))


@dataclass(frozen=True)
class Result:
    text: str
    model: str
    usage: Usage


@dataclass(frozen=True)
class Identity:
    team: str
    service: str
    env: str
    ai_workload_type: str
