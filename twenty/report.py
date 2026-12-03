import argparse
import csv
import math
import statistics
import time
from dataclasses import dataclass
from datetime import datetime

from twenty import rules
from twenty.game import Store
from twenty.meter import Call, meter
from twenty.settings import ROOT, openai_settings, prices

QUESTIONS = [
    "Is it alive?",
    "Is it bigger than a person?",
    "Can you hold it in one hand?",
    "Is it made by people?",
    "Can you eat it?",
    "Is it found indoors?",
    "Does it have legs?",
    "Is it used for fun?",
    "Is it older than 100 years?",
    "Is it found in many countries?",
    "Is it heavier than a bicycle?",
    "Is it usually one colour?",
    "Does it make a sound?",
    "Can it move by itself?",
    "Is it found in nature?",
    "Is it something you can buy?",
    "Is it round?",
    "Does it need electricity?",
]
BEFORE_HINT = 10


@dataclass
class Move:
    action: str
    seconds: float
    calls: list[Call]


@dataclass
class Run:
    secret: str
    status: str
    moves: list[Move]

    @property
    def calls(self) -> list[Call]:
        return [call for move in self.moves for call in move.calls]

    @property
    def seconds(self) -> float:
        return sum(move.seconds for move in self.moves)


def script(secret_name: str) -> list[dict]:
    asks = [{"action": "ask", "text": text} for text in QUESTIONS]
    return asks[:BEFORE_HINT] + [{"action": "hint"}] + asks[BEFORE_HINT:] + [{"action": "guess", "text": secret_name}]


def play_game(store: Store, secret_id: str) -> Run:
    game_id = store.create(secret_id)
    moves = []
    view: dict = {}
    for turn in script(rules.BY_ID[secret_id]["name"]):
        first = len(meter.calls)
        started = time.perf_counter()
        view = store.play(game_id, turn)
        moves.append(Move(turn["action"], time.perf_counter() - started, meter.calls[first:]))
    return Run(secret_id, view["status"], moves)


def cost(calls: list[Call], price: dict | None) -> float | None:
    if price is None:
        return None
    return (sum(call.input_tokens for call in calls) * price["input"]
            + sum(call.output_tokens for call in calls) * price["output"]) / 1_000_000


def percentile(values: list[float], share: int) -> float:
    ordered = sorted(values)
    return ordered[max(math.ceil(share / 100 * len(ordered)), 1) - 1]


def spread(values: list[float]) -> dict:
    return {"average": statistics.mean(values), "p50": percentile(values, 50),
            "p95": percentile(values, 95), "max": max(values)}


def summarize(runs: list[Run], price: dict | None) -> dict:
    calls = [call for run in runs for call in run.calls]
    model_moves = [move for run in runs for move in run.moves if move.calls]
    costs = [cost(run.calls, price) for run in runs]
    return {
        "games": len(runs),
        "won": sum(run.status == "won" for run in runs),
        "game_seconds": spread([run.seconds for run in runs]),
        "move_seconds": spread([move.seconds for move in model_moves]),
        "call_seconds": spread([call.seconds for call in calls]),
        "calls_per_game": statistics.mean(len(run.calls) for run in runs),
        "retries": sum(max(len(move.calls) - 1, 0) for move in model_moves),
        "input_tokens": statistics.mean(sum(call.input_tokens for call in run.calls) for run in runs),
        "output_tokens": statistics.mean(sum(call.output_tokens for call in run.calls) for run in runs),
        "game_cost": None if price is None else spread(costs),
        "total_cost": None if price is None else sum(costs),
    }


def money(value: float | None) -> str:
    return "n/a" if value is None else f"${value:.5f}"


def render(summary: dict, price: dict | None, model: str) -> str:
    rows = [("Game (20 moves)", "game_seconds"), ("Model move", "move_seconds"), ("Model call", "call_seconds")]
    lines = [
        "# Twenty Questions: cost and speed report",
        "",
        f"Model: {model}. Games played: {summary['games']} ({summary['won']} won). "
        "Each game is a fixed script: 18 questions, 1 hint and a final correct guess (20 moves).",
        "",
        "## Latency (seconds)",
        "",
        "| What | Average | Median | 95th percentile | Slowest |",
        "|---|---|---|---|---|",
    ]
    for label, key in rows:
        item = summary[key]
        lines.append(f"| {label} | {item['average']:.2f} | {item['p50']:.2f} | {item['p95']:.2f} | {item['max']:.2f} |")
    lines += [
        "",
        "## Tokens and calls (average per game)",
        "",
        f"- Model calls: {summary['calls_per_game']:.1f}",
        f"- Input tokens: {summary['input_tokens']:.0f}",
        f"- Output tokens: {summary['output_tokens']:.0f}",
        f"- Retries after an unreadable reply (all games): {summary['retries']}",
        "",
        "## Cost (USD)",
        "",
    ]
    if price is None:
        lines.append("Cost not calculated: set OPENAI_PRICE_INPUT_PER_M and OPENAI_PRICE_OUTPUT_PER_M in .env "
                     "(dollars per million tokens, from OpenAI's pricing page).")
    else:
        item = summary["game_cost"]
        lines += [
            f"Prices used: ${price['input']} per million input tokens, ${price['output']} per million output tokens.",
            "",
            "| What | Average | Median | 95th percentile | Most expensive |",
            "|---|---|---|---|---|",
            f"| One game | {money(item['average'])} | {money(item['p50'])} | {money(item['p95'])} | {money(item['max'])} |",
            "",
            f"Total for {summary['games']} games: {money(summary['total_cost'])}",
        ]
    return "\n".join(lines) + "\n"


def write_csv(path, runs: list[Run], price: dict | None) -> None:
    with open(path, "w", newline="", encoding="utf-8") as handle:
        writer = csv.writer(handle)
        writer.writerow(["game", "secret", "status", "moves", "calls", "input_tokens", "output_tokens",
                         "seconds", "cost_usd"])
        for number, run in enumerate(runs, 1):
            calls = run.calls
            spent = cost(calls, price)
            writer.writerow([number, run.secret, run.status, len(run.moves), len(calls),
                             sum(call.input_tokens for call in calls), sum(call.output_tokens for call in calls),
                             f"{run.seconds:.2f}", "" if spent is None else f"{spent:.6f}"])


def runs_arg(text: str) -> int:
    value = int(text)
    if not 1 <= value <= 100:
        raise argparse.ArgumentTypeError("--runs must be from 1 to 100")
    return value


def main(argv: list[str] | None = None) -> None:
    parser = argparse.ArgumentParser(prog="python -m twenty.report")
    parser.add_argument("--runs", type=runs_arg, default=20)
    parser.add_argument("--yes", action="store_true")
    options = parser.parse_args(argv)
    model = openai_settings()["model"]
    price = prices()
    print(f"This plays {options.runs} full games with {model}: about {options.runs * 19} paid model calls.")
    if not options.yes and input("Continue? (y/n) ").strip().lower() != "y":
        return
    store = Store()
    runs: list[Run] = []
    for number in range(1, options.runs + 1):
        secret_id = rules.SECRETS[(number - 1) % len(rules.SECRETS)]["id"]
        try:
            run = play_game(store, secret_id)
        except Exception as error:
            print(f"Game {number} stopped: {error}")
            break
        runs.append(run)
        print(f"Game {number}/{options.runs} ({secret_id}): {run.status}, {len(run.calls)} calls, {run.seconds:.1f}s")
    if not runs:
        return
    text = render(summarize(runs, price), price, model)
    folder = ROOT / "reports"
    folder.mkdir(exist_ok=True)
    stamp = datetime.now().strftime("%Y%m%d_%H%M%S")
    (folder / f"cost_report_{stamp}.md").write_text(text, encoding="utf-8", newline="\n")
    write_csv(folder / f"cost_report_{stamp}.csv", runs, price)
    print("\n" + text)
    print(f"Saved in {folder}")


def run() -> None:
    try:
        main()
    except RuntimeError as error:
        print(error)
    except (KeyboardInterrupt, EOFError):
        print("\nStopped.")


if __name__ == "__main__":
    run()
