"""Generate a clean JSONL instruction-tuning dataset for a lightweight Architect AI model.

Works offline (0 API tokens) using `app.services.decision_graph`, producing structured
`analyze`, `next_question`, and `category_selection` training examples validated with Pydantic.
"""

from __future__ import annotations

import argparse
import json
import sys
from pathlib import Path
from typing import Any

_BACKEND_DIR = Path(__file__).resolve().parent.parent
if str(_BACKEND_DIR) not in sys.path:
    sys.path.insert(0, str(_BACKEND_DIR))

from app.schemas.architect import MCQuestion  # noqa: E402
from app.services.decision_graph import (  # noqa: E402
    DECISION_GRAPH,
    build_question_payload,
    lookup_selection_details,
    suggest_categories_for_idea,
)

SEED_IDEAS: tuple[str, ...] = (
    "A food delivery app for local restaurants",
    "A platform where students share notes and PDFs",
    "An AI-powered resume builder SaaS",
    "A marketplace for freelance designers with payments",
    "A mobile fitness tracker with push notifications",
    "A real-time team chat app for remote startups",
    "A booking platform for local clinics and dentists",
    "An e-commerce store for handmade jewelry with search",
    "A SaaS analytics dashboard for indie hackers",
    "A developer desktop app for offline Markdown notes",
    "A social photo sharing mobile app with media uploads",
    "A B2B invoicing and subscription billing platform",
    "An online learning portal with video courses and certificates",
    "A job board with smart search filters and email alerts",
    "An AI customer support copilot integrated with docs",
    "A local event discovery PWA with RSVP notifications",
)


def _format_record(system: str, user: str, assistant_obj: dict[str, Any]) -> dict[str, Any]:
    return {
        "messages": [
            {"role": "system", "content": system},
            {"role": "user", "content": user},
            {"role": "assistant", "content": json.dumps(assistant_obj, separators=(",", ":"))},
        ]
    }


def build_examples() -> list[dict[str, Any]]:
    records: list[dict[str, Any]] = []
    known_names = ", ".join(c.name for c in DECISION_GRAPH)

    # 1. Category selection (`analyze` hybrid mode)
    analyze_sys = (
        f"Pick 5-9 relevant architecture categories (prefer from: {known_names}) "
        "and up to 4 optional feature suggestions. Return raw JSON."
    )
    for idea in SEED_IDEAS:
        cats, suggestions, _confident = suggest_categories_for_idea(idea)
        records.append(
            _format_record(
                analyze_sys,
                f"Idea: {idea}",
                {"categories": cats, "suggestions": suggestions[:4]},
            )
        )

    # 2. Next-question + details generation across categories & representative priors
    for idea in SEED_IDEAS:
        cats, _suggestions, _confident = suggest_categories_for_idea(idea)
        decisions: list[dict[str, Any]] = []
        for idx in range(len(cats) - 1):
            prev_cat = cats[idx]
            next_cat = cats[idx + 1]
            prev_q = build_question_payload(prev_cat, idea, decisions, remaining_categories=cats[idx + 1 :])
            if not prev_q or not prev_q["options"]:
                continue
            chosen = prev_q["options"][0]["label"]
            decisions.append({"category": prev_cat, "selection": chosen})
            details = lookup_selection_details(prev_cat, chosen, idea, decisions) or {
                "credentials": [],
                "apis": [],
                "libraries": [],
                "services": [],
            }
            next_q = build_question_payload(
                next_cat,
                idea,
                decisions,
                remaining_categories=cats[idx + 2 :],
            )
            if not next_q:
                continue
            # Validate output against Pydantic contract before adding to dataset
            validated_q = MCQuestion.model_validate(next_q).model_dump()
            decisions_str = ", ".join(f"{d['category']}: {d['selection']}" for d in decisions)
            records.append(
                _format_record(
                    f'Generate next MCQ (2-6 options) for "{next_cat}", previous details, and suggestions. Raw JSON only.',
                    f"Idea: {idea}\nDecisions: {decisions_str}",
                    {"question": validated_q, "details": details},
                )
            )

    return records


def main() -> None:
    parser = argparse.ArgumentParser(description="Build Architect AI QLoRA dataset JSONL")
    parser.add_argument(
        "--output",
        type=Path,
        default=Path(__file__).resolve().parent / "data" / "architect_train.jsonl",
        help="Destination JSONL path",
    )
    args = parser.parse_args()

    examples = build_examples()
    args.output.parent.mkdir(parents=True, exist_ok=True)
    with args.output.open("w", encoding="utf-8") as fh:
        for row in examples:
            fh.write(json.dumps(row, ensure_ascii=False) + "\n")

    print(f"Wrote {len(examples)} validated training examples to {args.output}")


if __name__ == "__main__":
    main()
