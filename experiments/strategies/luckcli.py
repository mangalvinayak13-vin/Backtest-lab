import sys

from backtestlab.csvsource import loadCsv
from backtestlab.errors import SettingsError
from backtestlab.innerlookup import makeVector
from backtestlab.luckcheck import randomRank
from backtestlab.presets import DEFAULT, INDIA


# run from the command line: csv=, strategy=, params=a=1,b=2 (optional), seeds=200, preset=india
def main() -> int:
    values: dict[str, str] = {}
    for word in sys.argv[1:]:
        key, separator, value = word.partition("=")
        if not separator:
            raise SettingsError(f"'{word}' should look like name=value.")
        values[key] = value
    strategy = makeVector(values["strategy"], values.get("params", ""))
    settings = INDIA if values.get("preset") == "india" else DEFAULT
    result = randomRank(
        loadCsv(values["csv"]),
        strategy,
        settings,
        int(values.get("seeds", "200")),
        values.get("start"),
        values.get("end"),
    )
    sys.stdout.write(
        f"{values['strategy']}: total return {100 * result.totalReturn:.1f}%, invested "
        f"{100 * result.timeInvested:.0f}% of the time.\n"
        f"Random entry with the same time invested, {result.runs} seeds: median "
        f"{100 * result.randomMedian:.1f}%. The strategy beat {100 * result.rank:.0f}% of them.\n"
    )
    return 0


sys.exit(main())
