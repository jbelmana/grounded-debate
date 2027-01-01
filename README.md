# grounded-debate

[![tests](https://github.com/jbelmana/grounded-debate/actions/workflows/tests.yml/badge.svg)](https://github.com/jbelmana/grounded-debate/actions/workflows/tests.yml)

AI agents debate a decision. Every number they use is checked against a fact sheet, and an agent that gets one wrong loses its vote.

```
uv sync
uv run grounded-debate demo
```

The demo is scripted and needs no model. Part of it:

```
First vote
  reliability
    for 0.8  Errors went from 0.41% to 2.31% and p95 latency is at 842 ms. Roll it back.
  product
    against 0.9  Checkout is holding at 3.9%, so shoppers don't care. Keep the release.
    VOTE DROPPED: wrong_value: checkout_rate_now is 3.6, not 3.9
```

The product analyst had the highest confidence and had misread its own number. Counted, that vote would have won the first round.

If you have Claude Code, you can run a real one. It uses your own sign-in and your own usage:

```
uv run grounded-debate live library
```

## Where it comes from

I have a private system where analysts debate crypto markets, on paper only. One of its steps checks their numbers. I pulled that step out, rewrote it around everyday questions and left the trading out. Three things are new here: checking the sentences as well as the listed numbers, the retry after a bad number, and the second vote. The private system runs, but it hasn't shown that it can beat the market.

The analysts-then-debaters setup follows [TradingAgents](https://github.com/TauricResearch/TradingAgents).

## How it works

1. Each analyst gets the facts for its job and votes, listing the numbers it relied on.
2. [`checks.py`](src/grounded_debate/checks.py) compares each listed number with the sheet, then looks for any other number in the text. A number from the question can be repeated next to its own word, so "release 42" is fine and "42%" isn't. "57 million" doesn't pass for 57.
3. If nearly all of them agree, it stops there. A dropped vote counts as not agreeing.
4. Otherwise two debaters argue. A turn with a bad number gets one retry with the reason. If it fails again, nobody else sees it.
5. The analysts vote again. Confidence is added up on each side.

With too few valid votes you get an error that says who was dropped and why. You don't get an answer.

The prompt and the check read the same [`FactSheet`](src/grounded_debate/facts.py). In the private system they once didn't. An analyst cited a real number that the check had no record of, lost its vote, and the whole run failed.

## Does the check work?

On errors I planted, yes, with three holes I know about:

```
$ uv run python -m evals.planted
opinions                                        cases  rejected   should be   right
honest                                             12         0    accepted    100%
honest, with a worked-out number                    6         6    accepted      0%
wrong by 5%                                        21        21    rejected    100%
wrong by 30%                                       21        21    rejected    100%
wrong unit, 1000 times too big                     21        21    rejected    100%
right claim, wrong number in the sentence          21        21    rejected    100%
right digits, then k, million or e3                63        63    rejected    100%
real number, claimed for the wrong fact            21        21    rejected    100%
fact that isn't on the sheet                       12        12    rejected    100%
blind spot: sentence uses another real number     128         0    rejected      0%
blind spot: number written as a word                3         0    rejected      0%
blind spot: right numbers, false sentence           3         0    rejected      0%
```

Those cases were written for this test, so they check the rules and not a model.

On a real model it found nothing to catch. I asked Claude Opus 5.6 for 162 opinions on January 1, 2027:

| Prompt | Answers | Rejected |
|---|---|---|
| Normal | 54 | 0 |
| Without the rules about numbers | 54 | 18 |
| With a fact missing | 54 | 0 |

Every rejected number was a correct sum, like a monthly saving worked out from two prices. Twelve more answers without the rules had a worked-out number in words, such as "one in thirteen", which the check can't read.

Then I ran nine whole debates, three for each example:

| Stage | Answers | Rejected |
|---|---|---|
| First vote | 27 | 0 |
| Debate | 36 | 0 |
| Second vote | 27 | 0 |

The check found no made-up number in any of these answers, even when a fact was missing. So on sheets this small, with this model and the rules in the prompt, it never had to step in. I'd still keep it. It costs nothing to run, and one wrong number can swing a vote. Every answer is in [`evals/results`](evals/results).

An earlier live run, which I didn't keep, found a bug in my check. The prompt said the library closes at 7 pm, and analysts lost their vote for saying 7. There is a test for that now. Two reviews after that found more ways to get a false number through, such as "57 bn" and "42 percent", and the saved answers are judged the same after those fixes. [A test](tests/test_numbers.py) checks that too.

## What it doesn't do

- It reads digits, in English. "Errors went up tenfold" gets through.
- It knows a number is on the sheet. It can't tell that "errors fell from 2.31% to 0.41%" has it backwards.
- If the question says "7 pm", then "at 7" passes even when it isn't about the time.
- It can't tell a unit is wrong. "842 dollars" passes if the sheet says 842 ms.
- It rejects honest arithmetic and harmless numbers such as "in 1 hour", or "out of 5" when the sheet says "out of five". The next step would be to let an agent show its sum and check that.
- A vote's weight is the model's own confidence, and nothing checks that. Neutral votes carry no weight.
- I haven't shown that debating gives better decisions than one vote. In the nine debates, three of the 27 votes changed stance and the verdict never did.

## Tests

```
uv run pytest
uv run mypy
uv run ruff check .
```

Built with Claude Code. MIT licence.
