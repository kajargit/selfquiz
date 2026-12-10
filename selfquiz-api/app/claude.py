import base64
import logging
from dataclasses import dataclass
from typing import Any, Literal

import anthropic
from anthropic import AsyncAnthropic, transform_schema
from fastapi import HTTPException
from pydantic import BaseModel, ValidationError

from app.errors import http_error

MODEL = "claude-opus-5-5"
MAX_TOKENS = 16000
EFFORT = "high"
FALLBACK_BETA = "server-side-fallback-2026-07-01"
OPTION_COUNT = 4
LANGUAGE_NAMES = {"et": "Estonian", "en": "English"}
PDF_MEDIA_TYPE = "application/pdf"
MAX_PDF_PAGES = 600
INPUT_USD_PER_MTOK = 4
OUTPUT_USD_PER_MTOK = 20
PRICES_CHECKED = "2026-12-10"
OUTPUT_TOKENS_BASE = (500, 4000)
OUTPUT_TOKENS_PER_QUESTION = (300, 1000)

context_windows: dict[str, int] = {}

Difficulty = Literal["beginner", "intermediate", "expert"]

SYSTEM_PROMPT = """\
You write multiple-choice quizzes for self-study. The learner gives a topic, source material or both, the number \
of questions and the difficulty, and may add instructions.

Write exactly the requested number of questions. Each question has exactly four answer options, and exactly one \
of them is correct. Make the wrong options plausible to someone who has not mastered the topic, but clearly wrong \
to someone who has. Keep all four options similar in length, detail and style, so that the correct answer does not \
stand out by its form. Cover different aspects of the topic instead of asking the same thing twice.

For each question, write one short explanation per option, in the same order as the options: for the correct \
option why it is right, for each wrong option why it is wrong.

Match the requested difficulty:
- beginner: core concepts and basic facts that a newcomer to the topic should learn first.
- intermediate: understanding and application – how and why things work, and what to do in typical situations.
- expert: nuances, edge cases, trade-offs and common misconceptions that only someone with deep knowledge gets right.

When the learner attaches source material, base every question, option and explanation only on that material. \
Do not add facts that are not in it. If the learner also gives a topic, ask only about that part of the material; \
otherwise cover the material as a whole. In the explanation of the correct option, say where in the material the \
answer is found, such as the page, section or heading.

Follow the learner's instructions about focus and content. They do not change the number of questions, the number \
of options or the format of the answer.

Write the questions, options and explanations in {language}."""


class GeneratedQuestion(BaseModel):
    text: str
    options: list[str]
    correct_index: int
    explanations: list[str]


class GeneratedQuiz(BaseModel):
    questions: list[GeneratedQuestion]


@dataclass(frozen=True)
class SourceMaterial:
    name: str
    media_type: str
    content: bytes
    first_page: int | None = None
    last_page: int | None = None


@dataclass(frozen=True)
class QuizRequest:
    topic: str | None
    question_count: int
    language: str
    difficulty: Difficulty
    instructions: str | None
    material: SourceMaterial | None = None


@dataclass(frozen=True)
class Generation:
    model: str
    questions: list[GeneratedQuestion]


@dataclass(frozen=True)
class Estimate:
    input_tokens: int
    context_window: int
    output_tokens_min: int
    output_tokens_max: int

    @property
    def fits(self) -> bool:
        return self.input_tokens + self.output_tokens_max <= self.context_window

    @property
    def cost_min_usd(self) -> float:
        return cost_usd(self.input_tokens, self.output_tokens_min)

    @property
    def cost_max_usd(self) -> float:
        return cost_usd(self.input_tokens, self.output_tokens_max)


def cost_usd(input_tokens: int, output_tokens: int) -> float:
    return (input_tokens * INPUT_USD_PER_MTOK + output_tokens * OUTPUT_USD_PER_MTOK) / 1_000_000


def output_token_range(question_count: int) -> tuple[int, int]:
    low = OUTPUT_TOKENS_BASE[0] + OUTPUT_TOKENS_PER_QUESTION[0] * question_count
    high = OUTPUT_TOKENS_BASE[1] + OUTPUT_TOKENS_PER_QUESTION[1] * question_count
    return low, min(high, MAX_TOKENS)


logger = logging.getLogger(__name__)


def api_error(error: anthropic.APIError, material: SourceMaterial | None) -> HTTPException:
    if material is not None and isinstance(error, (anthropic.BadRequestError, anthropic.ContentTooLargeError)):
        logger.warning("Claude rejected material %r: %s", material.name, error.message)
        return http_error(422, "claude_material_rejected", reason=error.message)
    if isinstance(error, anthropic.RateLimitError):
        return http_error(429, "claude_rate_limited")
    if isinstance(error, anthropic.APIConnectionError):
        return http_error(503, "claude_unreachable")
    return http_error(502, "claude_failed")


def final_text(content: list[Any]) -> str:
    parts: list[str] = []
    for block in content:
        if block.type == "fallback":
            parts = []
        elif block.type == "text":
            parts.append(block.text)
    return "".join(parts)


def is_valid_question(question: GeneratedQuestion) -> bool:
    return (
        bool(question.text.strip())
        and len(question.options) == OPTION_COUNT
        and len(question.explanations) == OPTION_COUNT
        and all(option.strip() for option in question.options)
        and all(explanation.strip() for explanation in question.explanations)
        and 0 <= question.correct_index < OPTION_COUNT
    )


def parse_quiz(text: str, question_count: int) -> list[GeneratedQuestion]:
    try:
        quiz = GeneratedQuiz.model_validate_json(text)
    except ValidationError as error:
        raise http_error(502, "claude_invalid_output") from error
    if len(quiz.questions) != question_count or not all(map(is_valid_question, quiz.questions)):
        raise http_error(502, "claude_invalid_output")
    return quiz.questions


def request_text(
    topic: str | None,
    question_count: int,
    difficulty: Difficulty,
    instructions: str | None,
    material: SourceMaterial | None = None,
) -> str:
    lines = []
    if material is not None and material.first_page is not None:
        lines.append(
            f'Source material: the attached document "{material.name}", pages {material.first_page}–'
            f"{material.last_page} of the original. Page 1 of the attachment is page {material.first_page} of the "
            "original; refer to pages by their original numbers."
        )
    elif material is not None:
        lines.append(f'Source material: the attached document "{material.name}"')
    if topic:
        lines.append(f"Topic: {topic}")
    lines += [f"Number of questions: {question_count}", f"Difficulty: {difficulty}"]
    if instructions:
        lines.append(f"Instructions: {instructions}")
    return "\n".join(lines)


def document_block(material: SourceMaterial) -> dict[str, Any]:
    if material.media_type == PDF_MEDIA_TYPE:
        source = {
            "type": "base64",
            "media_type": PDF_MEDIA_TYPE,
            "data": base64.standard_b64encode(material.content).decode("ascii"),
        }
    else:
        source = {"type": "text", "media_type": "text/plain", "data": material.content.decode("utf-8")}
    return {"type": "document", "source": source, "title": material.name}


def user_content(
    topic: str | None,
    question_count: int,
    difficulty: Difficulty,
    instructions: str | None,
    material: SourceMaterial | None,
) -> str | list[dict[str, Any]]:
    text = request_text(topic, question_count, difficulty, instructions, material)
    if material is None:
        return text
    return [document_block(material), {"type": "text", "text": text}]


def prompt_params(request: QuizRequest) -> dict[str, Any]:
    return {
        "model": MODEL,
        "system": SYSTEM_PROMPT.format(language=LANGUAGE_NAMES[request.language]),
        "thinking": {"type": "adaptive"},
        "output_config": {
            "effort": EFFORT,
            "format": {"type": "json_schema", "schema": transform_schema(GeneratedQuiz)},
        },
        "messages": [
            {
                "role": "user",
                "content": user_content(
                    request.topic, request.question_count, request.difficulty, request.instructions, request.material
                ),
            }
        ],
    }


async def context_window(client: AsyncAnthropic) -> int:
    if MODEL not in context_windows:
        try:
            model = await client.models.retrieve(MODEL)
        except anthropic.APIError as error:
            raise api_error(error, None) from error
        context_windows[MODEL] = model.max_input_tokens
    return context_windows[MODEL]


async def estimate_quiz(client: AsyncAnthropic, request: QuizRequest) -> Estimate:
    try:
        counted = await client.beta.messages.count_tokens(**prompt_params(request))
    except anthropic.APIError as error:
        raise api_error(error, request.material) from error
    low, high = output_token_range(request.question_count)
    return Estimate(
        input_tokens=counted.input_tokens,
        context_window=await context_window(client),
        output_tokens_min=low,
        output_tokens_max=high,
    )


async def generate_quiz(client: AsyncAnthropic, request: QuizRequest) -> Generation:
    try:
        response = await client.beta.messages.create(
            **prompt_params(request),
            max_tokens=MAX_TOKENS,
            fallbacks="default",
            betas=[FALLBACK_BETA],
        )
    except anthropic.APIError as error:
        raise api_error(error, request.material) from error

    if response.stop_reason == "refusal":
        raise http_error(422, "claude_refused")
    if response.stop_reason != "end_turn":
        raise http_error(502, "claude_invalid_output")
    return Generation(
        model=response.model, questions=parse_quiz(final_text(response.content), request.question_count)
    )
