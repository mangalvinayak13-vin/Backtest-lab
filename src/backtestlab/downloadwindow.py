from datetime import date, timedelta

from backtestlab.dates import parseDay

TENYEARS = timedelta(days=3652)


# the start and end dates for a download: by default the last ten years up to today
def downloadDates(start: str | None, end: str | None) -> tuple[str, str]:
    last = end or date.today().isoformat()
    tenYearsBefore = (parseDay(last, "end") - TENYEARS).isoformat()
    return start or tenYearsBefore, last
