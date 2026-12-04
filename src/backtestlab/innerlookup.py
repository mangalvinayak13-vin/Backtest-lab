from dataclasses import fields
from typing import Any

from backtestlab.errors import SettingsError
from backtestlab.parametertext import convertValue
from backtestlab.vectorstrategy import VectorStrategy

VECTORREGISTRY: dict[str, Any] = {}


# the parameters written as name=value,name=value, as a dictionary of converted values
def readInnerParameters(name: str, text: str) -> dict[str, Any]:
    types = {field.name: field.type for field in fields(VECTORREGISTRY[name])}
    values: dict[str, Any] = {}
    for pair in [part for part in text.split(",") if part.strip()]:
        key, separator, value = pair.partition("=")
        if not separator or key.strip() not in types:
            valid = ", ".join(types) or "none"
            raise SettingsError(
                f"innerParams '{pair}' for {name} should look like name=value, "
                f"with a name from: {valid}."
            )
        values[key.strip()] = convertValue(key.strip(), types[key.strip()], value)
    return values


# build the strategy that an overlay wraps, from its registry name and its parameters
def makeVector(name: str, text: str) -> VectorStrategy:
    if name not in VECTORREGISTRY:
        valid = ", ".join(VECTORREGISTRY)
        raise SettingsError(f"Unknown inner strategy '{name}'. Valid strategies: {valid}.")
    strategy: VectorStrategy = VECTORREGISTRY[name](**readInnerParameters(name, text))
    strategy.check()
    return strategy
