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

Difficulty = Literal["beginner", "intermediate", "expert"]

SYSTEM_PROMPT = """\
You write multiple-choice quizzes for self-study. The learner gives a topic, the number of questions and the \
difficulty, and may add instructions.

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
class Generation:
    model: str
    questions: list[GeneratedQuestion]


def api_error(error: anthropic.APIError) -> HTTPException:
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


def request_text(topic: str, question_count: int, difficulty: Difficulty, instructions: str | None) -> str:
    lines = [f"Topic: {topic}", f"Number of questions: {question_count}", f"Difficulty: {difficulty}"]
    if instructions:
        lines.append(f"Instructions: {instructions}")
    return "\n".join(lines)


async def generate_quiz(
    client: AsyncAnthropic,
    topic: str,
    question_count: int,
    language: str,
    difficulty: Difficulty,
    instructions: str | None,
) -> Generation:
    try:
        response = await client.beta.messages.create(
            model=MODEL,
            max_tokens=MAX_TOKENS,
            system=SYSTEM_PROMPT.format(language=LANGUAGE_NAMES[language]),
            thinking={"type": "adaptive"},
            output_config={
                "effort": EFFORT,
                "format": {"type": "json_schema", "schema": transform_schema(GeneratedQuiz)},
            },
            fallbacks="default",
            betas=[FALLBACK_BETA],
            messages=[
                {"role": "user", "content": request_text(topic, question_count, difficulty, instructions)}
            ],
        )
    except anthropic.APIError as error:
        raise api_error(error) from error

    if response.stop_reason == "refusal":
        raise http_error(422, "claude_refused")
    if response.stop_reason != "end_turn":
        raise http_error(502, "claude_invalid_output")
    return Generation(model=response.model, questions=parse_quiz(final_text(response.content), question_count))
