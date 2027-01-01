"""Three made-up decisions to try. Every number here is invented."""

from __future__ import annotations

from dataclasses import dataclass
from datetime import UTC, datetime

from grounded_debate.debate import Analyst
from grounded_debate.facts import Fact, FactSheet


@dataclass(frozen=True)
class Example:
    question: str
    subject: str
    facts: dict[str, Fact]
    panel: tuple[Analyst, ...]

    def sheet(self, as_of: datetime | None = None) -> FactSheet:
        return FactSheet(self.subject, as_of or datetime.now(UTC), self.facts)


ROLLBACK = Example(
    question="Should we roll back release 42?",
    subject="an online shop, one hour after release 42",
    facts={
        "error_rate_before": Fact(0.41, "% of requests"),
        "error_rate_now": Fact(2.31, "% of requests"),
        "p95_latency_before": Fact(310, "ms"),
        "p95_latency_now": Fact(842, "ms"),
        "checkout_rate_before": Fact(3.9, "% of visits"),
        "checkout_rate_now": Fact(3.6, "% of visits"),
        "support_tickets": Fact(57, "in the last hour"),
        "rollback_time": Fact(12, "minutes"),
    },
    panel=(
        Analyst(
            "reliability",
            "You run the servers. Judge errors and speed.",
            ("error_rate_before", "error_rate_now", "p95_latency_before", "p95_latency_now"),
        ),
        Analyst(
            "product",
            "You own the shop's sales. Judge what shoppers do.",
            ("checkout_rate_before", "checkout_rate_now"),
        ),
        Analyst(
            "operations",
            "You would carry out the rollback. Judge the cost of acting and of waiting.",
            ("support_tickets", "rollback_time", "error_rate_now"),
        ),
    ),
)

LIBRARY = Example(
    question="Should the town library stay open until 10 pm?",
    subject="a town library that now closes at 7 pm",
    facts={
        "visits_per_day": Fact(1250, "people"),
        "visits_last_hour": Fact(184, "people"),
        "extra_staff_cost": Fact(6400, "dollars a month"),
        "budget_left": Fact(21500, "dollars this year"),
        "survey_in_favor": Fact(61, "% of members"),
        "survey_answers": Fact(312, "members"),
    },
    panel=(
        Analyst(
            "visitors",
            "You speak for the people who use the library.",
            ("visits_per_day", "visits_last_hour", "survey_in_favor", "survey_answers"),
        ),
        Analyst(
            "finance",
            "You look after the library's money.",
            ("extra_staff_cost", "budget_left"),
        ),
        Analyst(
            "staff",
            "You speak for the people who would work the late shift.",
            ("visits_last_hour", "extra_staff_cost"),
        ),
    ),
)

SMALLER_MODEL = Example(
    question="Should the support bot move to the smaller model?",
    subject="a customer support bot, tested on both models",
    facts={
        "rating_large": Fact(4.4, "out of five"),
        "rating_small": Fact(4.1, "out of five"),
        "cost_large": Fact(11.5, "dollars per thousand chats"),
        "cost_small": Fact(3.2, "dollars per thousand chats"),
        "handoff_large": Fact(14, "% of chats passed to a person"),
        "handoff_small": Fact(19, "% of chats passed to a person"),
        "chats_per_month": Fact(86000, "chats"),
    },
    panel=(
        Analyst(
            "quality",
            "You answer for how well customers are helped.",
            ("rating_large", "rating_small", "handoff_large", "handoff_small"),
        ),
        Analyst(
            "cost",
            "You answer for what the bot costs to run.",
            ("cost_large", "cost_small", "chats_per_month"),
        ),
        Analyst(
            "support",
            "You lead the people who take over when the bot can't help.",
            ("handoff_large", "handoff_small", "chats_per_month"),
        ),
    ),
)

EXAMPLES = {"rollback": ROLLBACK, "library": LIBRARY, "smaller-model": SMALLER_MODEL}
