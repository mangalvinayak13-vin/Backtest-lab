import inspect
import sys
import types
from dataclasses import fields
from pathlib import Path
from typing import Any

from backtestlab.errors import StrategyError
from backtestlab.strategy import Strategy

MODULENAME = "userstrategyfile"


# the text of the file, or a plain error when it is missing or not readable
def readSource(path: Path) -> str:
    try:
        with path.open(encoding="utf-8") as file:
            return file.read()
    except (OSError, UnicodeDecodeError) as error:
        raise StrategyError(f"can't read the strategy file {path}: {error}") from error


# run the file's code as a module, turning any crash inside it into a plain error
def loadModule(path: Path) -> types.ModuleType:
    module = types.ModuleType(MODULENAME)
    source = readSource(path)
    # dataclasses and getmodule look the module up by name, so it stays registered
    sys.modules[MODULENAME] = module
    try:
        exec(compile(source, str(path), "exec"), vars(module))
    except Exception as error:
        raise StrategyError(f"{path} failed while loading: {error!r}") from error
    return module


# the strategy classes written in the file itself, not the ones it imported
def strategiesIn(module: types.ModuleType) -> dict[str, Any]:
    found = {}
    for name, member in inspect.getmembers(module, inspect.isclass):
        ours = inspect.getmodule(member) is module and issubclass(member, Strategy)
        if ours and not inspect.isabstract(member):
            found[name] = member
    return found


# pick the class to use: the named one, or the only one in the file
def chooseName(path: Path, found: dict[str, Any], className: str | None) -> str:
    if className is not None:
        if className not in found:
            known = ", ".join(found) or "none"
            raise StrategyError(f"{path} has no strategy class '{className}'. Found: {known}.")
        return className
    if not found:
        raise StrategyError(f"{path} has no strategy class. Write a class that extends Strategy.")
    if len(found) > 1:
        names = ", ".join(found)
        raise StrategyError(f"{path} has several strategy classes ({names}). Use --class.")
    return next(iter(found))


# load a strategy class from a python file, running the file's code: its name and the class
def loadStrategyClass(path: str | Path, className: str | None = None) -> tuple[str, Any]:
    filePath = Path(path)
    found = strategiesIn(loadModule(filePath))
    name = chooseName(filePath, found, className)
    try:
        fields(found[name])
    except TypeError:
        raise StrategyError(
            f"{name} should be a dataclass, so its settings can be read. "
            "Put @dataclass(frozen=True) above the class."
        ) from None
    return name, found[name]
