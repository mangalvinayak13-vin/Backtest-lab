import sys
from pathlib import Path

from studycore import runStudy, summaryTable, writeRows


# run the study on the price folder given first and write the files into the folder given second
def main() -> int:
    pricesFolder, outFolder = Path(sys.argv[1]), Path(sys.argv[2])
    if not outFolder.exists():
        outFolder.mkdir(parents=True)
    rows = runStudy(pricesFolder)
    writeRows(rows, outFolder / "study.csv")
    with (outFolder / "study-summary.md").open("w", encoding="utf-8") as file:
        file.write("\n".join(summaryTable(rows)) + "\n")
    sys.stdout.write(f"{len(rows)} runs written to {outFolder}\n")
    return 0


sys.exit(main())
