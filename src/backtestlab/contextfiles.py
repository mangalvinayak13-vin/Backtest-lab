import re
from dataclasses import dataclass
from pathlib import Path

from backtestlab.errors import SettingsError

TEXTSUFFIXES = (".md", ".txt", ".rst", ".py", ".json", ".yml", ".yaml", ".toml")
SKIPWORDS = ("modules", "venv", "packages", "cache", "dist", "build", "data", "results")
SECRETWORDS = ("secret", "credential", "password", "token", "apikey", "privatekey", "idrsa")
SECRETSUFFIXES = (".pem", ".key", ".env")
KEYSHAPES = re.compile(r"AIza[\w-]{30,}|sk-[\w-]{20,}|gh[pous]\w{30,}|AKIA\w{16}")
MAXFILE = 30000
MAXTOTAL = 80000


# the notes gathered from files, with what was read and what was left out
@dataclass(frozen=True)
class Gathered:
    text: str
    files: tuple[tuple[str, int], ...]
    skipped: tuple[str, ...]


# whether a file name looks like it holds a password, key or token
def looksSecret(path: Path) -> bool:
    name = path.name.lower().replace("-", "").replace(" ", "")
    return path.suffix.lower() in SECRETSUFFIXES or any(word in name for word in SECRETWORDS)


# whether a folder on the way to a file should be left alone: hidden, installed packages or data
def skippedFolder(parts: tuple[str, ...]) -> bool:
    return any(
        part.startswith(".") or any(word in part.lower() for word in SKIPWORDS) for part in parts
    )


# the text files under one path, readmes first, then the rest in name order
def candidates(root: Path) -> list[Path]:
    if not root.exists():
        raise SettingsError(f"--context {root} does not exist.")
    try:
        list(root.iterdir())
    except NotADirectoryError:
        return [root]
    found: list[Path] = []
    for entry in root.walk():
        folder, names = entry[0], entry[2]
        if skippedFolder(folder.parts[len(root.parts) :]):
            continue
        found.extend(folder / name for name in names)
    return sorted(found, key=lambda path: (path.suffix != ".md", str(path)))


# read every usable file under the paths, hide anything shaped like a key, and cap the size
def gatherContext(paths: list[str]) -> Gathered:
    parts: list[str] = []
    files: list[tuple[str, int]] = []
    skipped: list[str] = []
    total = 0
    for given in paths:
        for path in candidates(Path(given)):
            if path.suffix.lower() not in TEXTSUFFIXES or looksSecret(path):
                skipped.append(str(path))
                continue
            try:
                with path.open(encoding="utf-8") as file:
                    text = KEYSHAPES.sub("[removed]", file.read(MAXFILE))
            except (OSError, UnicodeDecodeError):
                skipped.append(str(path))
                continue
            if total + len(text) > MAXTOTAL:
                skipped.append(str(path))
                continue
            total += len(text)
            files.append((str(path), len(text)))
            parts.append(f"--- {path} ---\n{text}")
    return Gathered("\n\n".join(parts), tuple(files), tuple(skipped))
