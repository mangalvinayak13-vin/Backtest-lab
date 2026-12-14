import ast
import re

ALLOWEDMODULES = (
    "dataclasses",
    "typing",
    "math",
    "numpy",
    "pandas",
    "backtestlab.api",
    "backtestlab.indicators",
    "backtestlab.vectorstrategy",
)
# a name is letters and digits only, which also leaves out every double underscore trick
PLAINNAME = re.compile(r"^[A-Za-z][A-Za-z0-9]*$")
BANNEDNAMES = frozenset(
    {
        "exec",
        "eval",
        "compile",
        "open",
        "getattr",
        "setattr",
        "delattr",
        "globals",
        "locals",
        "vars",
        "input",
        "breakpoint",
        "help",
        "exit",
        "quit",
        "memoryview",
    }
)
BANNEDATTRIBUTES = frozenset(
    {
        "read",
        "write",
        "readline",
        "readlines",
        "load",
        "loads",
        "dump",
        "dumps",
        "save",
        "savetxt",
        "loadtxt",
        "fromfile",
        "tofile",
        "system",
        "popen",
        "run",
        "walk",
        "mkdir",
        "unlink",
        "remove",
        "rmdir",
        "rename",
        "query",
        "eval",
        "exec",
        "ctypeslib",
        "frombuffer",
    }
)
BANNEDSTATEMENTS = (
    ast.Global,
    ast.Nonlocal,
    ast.With,
    ast.AsyncFunctionDef,
    ast.AsyncFor,
    ast.AsyncWith,
    ast.Await,
)


# why one import is refused, or None when it is allowed
def importProblem(node: ast.Import | ast.ImportFrom) -> str | None:
    if isinstance(node, ast.ImportFrom):
        names = [node.module or ""]
        if node.level or any(alias.name == "*" for alias in node.names):
            return "relative and star imports are not allowed"
    else:
        names = [alias.name for alias in node.names]
    for name in names:
        if name not in ALLOWEDMODULES:
            return f"importing {name} is not allowed"
    return None


# why one identifier is refused, or None when it is plain
def nameProblem(name: str, banned: frozenset[str]) -> str | None:
    if not PLAINNAME.match(name):
        return f"the name {name} must use letters and digits only"
    if name in banned:
        return f"{name} is not allowed"
    return None


# the identifiers one node introduces or uses, each with the set it must stay out of
def identifiers(node: ast.AST) -> list[tuple[str, frozenset[str]]]:
    found: list[tuple[str, frozenset[str]]] = []
    if isinstance(node, ast.Name):
        found.append((node.id, BANNEDNAMES))
    elif isinstance(node, ast.Attribute):
        found.append((node.attr, BANNEDATTRIBUTES))
    elif isinstance(node, ast.FunctionDef | ast.ClassDef):
        found.append((node.name, BANNEDNAMES))
    elif isinstance(node, ast.arg):
        found.append((node.arg, BANNEDNAMES))
    elif isinstance(node, ast.keyword) and node.arg is not None:
        found.append((node.arg, frozenset()))
    elif isinstance(node, ast.alias):
        found.append((node.asname or node.name.split(".")[-1], frozenset()))
    return found


# every reason the code is refused, in the order they appear
def checkCode(text: str) -> list[str]:
    try:
        tree = ast.parse(text)
    except SyntaxError as error:
        return [f"the code has a syntax error on line {error.lineno}: {error.msg}"]
    problems: list[str] = []
    for node in ast.walk(tree):
        if isinstance(node, ast.Import | ast.ImportFrom):
            problems.append(importProblem(node) or "")
        elif isinstance(node, BANNEDSTATEMENTS):
            problems.append(f"line {node.lineno}: this kind of statement is not allowed")
        for name, banned in identifiers(node):
            problems.append(nameProblem(name, banned) or "")
    return list(dict.fromkeys(problem for problem in problems if problem))
