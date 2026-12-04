import itertools
from dataclasses import dataclass, fields
from typing import Any

from backtestlab.errors import SettingsError
from backtestlab.parametertext import convertValue


# one setting to try, with the values it takes in order
@dataclass(frozen=True)
class Axis:
    name: str
    values: tuple[Any, ...]


# read name=value/value/value for one strategy class, with each value in the type of the field
def parseAxis(strategyClass: Any, text: str) -> Axis:
    name, separator, rest = text.partition("=")
    types = {field.name: field.type for field in fields(strategyClass)}
    if not separator or name.strip() not in types:
        valid = ", ".join(types)
        raise SettingsError(
            f"grid '{text}' should look like name=value/value with a name from: {valid}."
        )
    pieces = [piece for piece in rest.split("/") if piece.strip()]
    if not pieces:
        raise SettingsError(f"grid '{text}' has no values.")
    values = tuple(convertValue(name.strip(), types[name.strip()], piece) for piece in pieces)
    return Axis(name.strip(), values)


# every combination of the axes, as a tuple of positions along each axis
def combinations(axes: list[Axis]) -> list[tuple[int, ...]]:
    return list(itertools.product(*[range(len(axis.values)) for axis in axes]))


# the settings a combination stands for
def settingsOf(axes: list[Axis], key: tuple[int, ...]) -> dict[str, Any]:
    return {axis.name: axis.values[place] for axis, place in zip(axes, key, strict=True)}


# the combinations next to this one, one step along one axis
def neighbours(axes: list[Axis], key: tuple[int, ...]) -> list[tuple[int, ...]]:
    found = []
    for number, axis in enumerate(axes):
        for step in (-1, 1):
            place = key[number] + step
            if 0 <= place < len(axis.values):
                found.append((*key[:number], place, *key[number + 1 :]))
    return found
