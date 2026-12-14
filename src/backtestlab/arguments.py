from dataclasses import dataclass

from backtestlab.errors import SettingsError


# the options one command knows: the ones with a value, the ones that repeat and the plain flags
@dataclass(frozen=True)
class OptionNames:
    values: tuple[str, ...]
    repeats: tuple[str, ...]
    flags: tuple[str, ...]


STRATEGYSOURCE = ("--strategy", "--strategy-file", "--class", "--strategy-repo")
RUNOPTIONS = OptionNames(
    (
        "--ticker",
        "--csv",
        *STRATEGYSOURCE,
        "--start",
        "--end",
        "--preset",
        "--cash",
        "--benchmark",
        "--simulations",
        "--seed",
        "--output",
        "--save-data",
        "--date-format",
        "--min-sharpe",
    ),
    ("--param",),
    ("--fractional-shares", "--trust", "--beat-holding"),
)
WALKOPTIONS = OptionNames(
    (
        "--csv",
        *STRATEGYSOURCE,
        "--preset",
        "--date-format",
        "--train",
        "--test",
        "--objective",
        "--pick",
        "--holdout",
        "--out",
        "--min-sharpe",
    ),
    ("--grid",),
    ("--anchored", "--trust", "--beat-holding"),
)


# the options given to a command
@dataclass(frozen=True)
class Options:
    values: dict[str, str]
    repeated: dict[str, list[str]]
    flags: frozenset[str]

    # the value of an option, or None when it was not given
    def get(self, name: str) -> str | None:
        return self.values.get(name)


# an error for an option that this command doesn't know
def unknownOption(text: str, names: OptionNames) -> SettingsError:
    valid = ", ".join(names.values + names.repeats + names.flags)
    return SettingsError(f"unknown option '{text}'. Valid options: {valid}.")


# split --name=value into its two parts, or give the name and None
def splitOption(text: str) -> tuple[str, str | None]:
    name, separator, value = text.partition("=")
    return (name, value) if separator else (text, None)


# the value after an option, which must be there and must not be another option
def nextValue(arguments: list[str], position: int, name: str) -> str:
    if position >= len(arguments) or arguments[position].startswith("--"):
        raise SettingsError(f"the option {name} needs a value.")
    return arguments[position]


# read the arguments after the command into options, a short loop over the list
def parseOptions(arguments: list[str], names: OptionNames = RUNOPTIONS) -> Options:
    values: dict[str, str] = {}
    repeated: dict[str, list[str]] = {name: [] for name in names.repeats}
    flags: set[str] = set()
    position = 0
    while position < len(arguments):
        name, value = splitOption(arguments[position])
        position += 1
        if name in names.flags and value is None:
            flags.add(name)
            continue
        if name not in names.values + names.repeats:
            raise unknownOption(arguments[position - 1], names)
        if value is None:
            value = nextValue(arguments, position, name)
            position += 1
        if name in names.repeats:
            repeated[name].append(value)
        elif name in values:
            raise SettingsError(f"the option {name} was given more than once.")
        else:
            values[name] = value
    return Options(values, repeated, frozenset(flags))


CHATOPTIONS = OptionNames(
    (
        "--csv",
        "--ticker",
        "--start",
        "--end",
        "--save-data",
        "--idea",
        "--model",
        "--preset",
        "--date-format",
        "--output",
        "--folder",
    ),
    ("--context",),
    ("--yes",),
)


# a whole number from an option, or None when it was not given
def wholeNumber(options: Options, name: str) -> int | None:
    text = options.get(name)
    if text is None:
        return None
    try:
        return int(text)
    except ValueError:
        raise SettingsError(f"{name} should be a whole number, but got '{text}'.") from None
