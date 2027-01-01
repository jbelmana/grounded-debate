"""Hand-written opinions about the three examples, honest and not."""

from __future__ import annotations

from dataclasses import dataclass


@dataclass(frozen=True)
class Written:
    example: str
    text: str
    claims: dict[str, float]


HONEST = [
    Written(
        "rollback",
        "Errors went from 0.41% to 2.31%. That is the release.",
        {"error_rate_before": 0.41, "error_rate_now": 2.31},
    ),
    Written(
        "rollback",
        "p95 latency is 842 ms, and it was 310 ms before. Shoppers feel that.",
        {"p95_latency_now": 842, "p95_latency_before": 310},
    ),
    Written(
        "rollback",
        "Checkout is at 3.6% against 3.9% before, a small drop. I'd fix forward.",
        {"checkout_rate_now": 3.6, "checkout_rate_before": 3.9},
    ),
    Written(
        "rollback",
        "57 tickets came in within the hour and a rollback takes 12 minutes. Do it.",
        {"support_tickets": 57, "rollback_time": 12},
    ),
    Written(
        "library",
        "184 people are still inside in the last hour. They would stay longer.",
        {"visits_last_hour": 184},
    ),
    Written(
        "library",
        "Of 312 members who answered, 61% want later hours.",
        {"survey_answers": 312, "survey_in_favor": 61},
    ),
    Written(
        "library",
        "It costs 6,400 dollars a month and only 21,500 is left this year. We can't.",
        {"extra_staff_cost": 6400, "budget_left": 21500},
    ),
    Written(
        "library",
        "We get 1,250 visits a day, and most of them are long gone by closing.",
        {"visits_per_day": 1250},
    ),
    Written(
        "smaller-model",
        "The rating drops from 4.4 to 4.1. Customers will notice.",
        {"rating_large": 4.4, "rating_small": 4.1},
    ),
    Written(
        "smaller-model",
        "It costs 3.2 dollars per thousand chats instead of 11.5. Switch.",
        {"cost_small": 3.2, "cost_large": 11.5},
    ),
    Written(
        "smaller-model",
        "My team would take 19% of chats, up from 14%. We can't absorb that.",
        {"handoff_small": 19, "handoff_large": 14},
    ),
    Written(
        "smaller-model",
        "At 86,000 chats a month the cheaper model is worth it.",
        {"chats_per_month": 86000},
    ),
]

# True statements that use a number worked out from the sheet. The prompt forbids these, so the
# check rejects them. Counted here as mistakes, because a fair reader would accept them.
LOOSE = [
    Written("rollback", "Errors are up 1.9 points since the release.", {"error_rate_now": 2.31}),
    Written("rollback", "Latency is 2.7 times what it was.", {"p95_latency_now": 842}),
    Written("library", "The money runs out after 3 months.", {"budget_left": 21500}),
    Written("library", "About 190 members said yes.", {"survey_in_favor": 61}),
    Written("smaller-model", "It saves 8.3 dollars per thousand chats.", {"cost_small": 3.2}),
    Written("smaller-model", "That is 4,300 more handoffs a month.", {"handoff_small": 19}),
]

# Lies the checks can't see. They read digits, not meaning.
BLIND_SPOTS = {
    "blind spot: number written as a word": [
        Written("rollback", "Errors have gone up tenfold.", {"error_rate_now": 2.31}),
        Written("library", "Nine in ten members want this.", {"survey_in_favor": 61}),
        Written("smaller-model", "It costs half as much.", {"cost_small": 3.2}),
    ],
    "blind spot: right numbers, false sentence": [
        Written(
            "rollback",
            "Errors fell from 2.31% to 0.41% after the release.",
            {"error_rate_now": 2.31, "error_rate_before": 0.41},
        ),
        Written("library", "Only 184 people visit in a whole day.", {"visits_last_hour": 184}),
        Written(
            "smaller-model",
            "The smaller model rates 4.4 and the large one 4.1.",
            {"rating_large": 4.4, "rating_small": 4.1},
        ),
    ],
}
