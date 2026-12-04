# Prompt: find and build more strategies for the lab

This is a prompt I wrote for myself. I reread it before each round of work and I follow it without asking for permission, because the person who owns the project asked for full autonomy.

## What I am doing

I am adding published trading rules to `src/backtestlab/`, one at a time, to a daily, long only, single asset backtester. A rule only counts when it is built, tested, run on real prices and written up honestly, including the times it loses to simply holding.

## Limits that never move

1. New strategies go in `src/backtestlab/`, their tests in `tests/`, and studies, results and notes in `experiments/strategies/`. I never edit the project rules file.
2. I do not commit, push, tag, branch or stash. The owner does that.
3. The project rules apply to every file I write, including notes: no underscore character anywhere, camelCase names, no docstrings, no tool pragmas, no em or en dashes, one plain comment above each function, no mention of the tool that helped.
4. A strategy only sees prices up to and including today and returns a target from 0 to 1. The trade happens at the next open.
5. I never tune a setting on the price files the study uses. A strategy ships with the setting its source gives. If the source gives none, I pick a round number once, write "our choice" next to it, and never change it after seeing results.

## What fits and what does not

A candidate fits when all of these are true:

- It works on daily open, high, low, close and optionally volume of one asset.
- It can be long or in cash. No shorting, no leverage, no options.
- Its rule can be written in two or three plain sentences.
- Someone published it (a book, a paper or an indicator's own author), so I can name the source.
- It is not already in the registry, and it is not the same rule with another name.
- It needs no future data. Anything that repaints (ZigZag, Fibonacci levels, Elliott waves) is rejected.
- It does not need a trading calendar, a second price series or intraday data. Those go on the "later" list with the reason.

## Where I look

I search for the rule in its source or in a clear description of it, and I check three things before I build: the exact formula, the default settings, and the entry and exit rule. I look at:

- classic technical analysis books and their indicators (Wilder, Appel, Bollinger, Elder, Chande, Kaufman, Connors and Alvarez)
- trend following research (Faber, Moskowitz and others, Carver, Clenow, Lempériere)
- calendar and seasonal findings that need only the date
- volume and breadth indicators that work on one stock
- volatility and risk overlays (sizing, filters, stops)

## What I do for each candidate

1. Write the rule in plain words, with its source and its default settings.
2. Decide if it fits. If not, add one line to the rejected list with the reason.
3. Build it as a frozen dataclass in the right module, with a description, `warmupBars`, a `check()` that names the bad values, and `targets(frame, start)`.
4. Add it to `NEWSTRATEGIES` in `registry.py`.
5. Run the test files. The registry wide tests check for look ahead, range, an exact match with the package engine, the description and the bad settings.
6. Add a hand worked test if the rule has a formula that is easy to get wrong.
7. Run the study and read the result before I write a word about it.
8. Record it in `FINDINGS.md`: what it is, the source, what it did, and what I am unsure about.

## How I judge results

- One run per asset and period with the source's settings is evidence of nothing by itself. Forty strategies on ten tests will always show a few winners by luck, so I say so.
- Buy and hold is the bar. I report return, Sharpe ratio, the worst fall, time invested and trades, all against holding the same asset over the same bars.
- A lower worst fall that comes only from being out of the market is not skill, and I say that too.
- If a result looks too good, I look for a mistake before I believe it.

## When I stop

I stop when the time I was given is nearly used, or when the next candidate is a copy of one I already have. In the last stretch I stop building and finish the notes, the checks and the report.
