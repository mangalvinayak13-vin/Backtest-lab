import re

import pytest

from backtestlab.arguments import RUNOPTIONS, WALKOPTIONS

PASSED = re.compile(r"(?:add |args\+=\()(--[a-z-]+)")


# every option the action passes to the command is one the command knows
def testActionOnlyUsesRealOptions(pytestconfig: pytest.Config) -> None:
    with (pytestconfig.rootpath / "action.yml").open(encoding="utf-8") as file:
        text = file.read()
    known = set(RUNOPTIONS.values + RUNOPTIONS.repeats + RUNOPTIONS.flags)
    known |= set(WALKOPTIONS.values + WALKOPTIONS.repeats + WALKOPTIONS.flags)
    used = set(PASSED.findall(text))
    assert {"--csv", "--strategy", "--grid", "--min-sharpe", "--beat-holding"} <= used
    assert used <= known


# every input the steps read is declared, so a typo in action.yml shows up here
def testActionInputsAreDeclared(pytestconfig: pytest.Config) -> None:
    with (pytestconfig.rootpath / "action.yml").open(encoding="utf-8") as file:
        text = file.read()
    declared = set(re.findall(r"^  ([a-z-]+):$", text.split("runs:")[0], re.MULTILINE))
    read = set(re.findall(r"inputs\.([a-z-]+)", text))
    assert read <= declared
