from typing import Any

from backtestlab.errors import SettingsError

TRUEWORDS = ("true", "yes", "1")
FALSEWORDS = ("false", "no", "0")
TYPENAMES: dict[Any, str] = {bool: "bool", int: "int", float: "float", str: "str"}


# turn the text of a parameter into the type of the field
def convertValue(name: str, kind: Any, text: str) -> Any:
    word = text.strip()
    try:
        if kind is bool:
            return convertBool(word)
        return kind(word)
    except ValueError:
        typeName = TYPENAMES.get(kind, "value")
        raise SettingsError(
            f"Parameter {name} should be of type {typeName}, but got '{text}'."
        ) from None


# true or false from words such as true, no or 1
def convertBool(word: str) -> bool:
    if word.lower() in TRUEWORDS:
        return True
    if word.lower() in FALSEWORDS:
        return False
    raise ValueError(word)
