import collections.abc
import logging
import math
import threading
import time

Units = {"seconds": 1, "minutes": 60, "hours": 3600}

_UnitNames = {
    "s": "seconds", "sec": "seconds", "secs": "seconds", "second": "seconds",
    "m": "minutes", "min": "minutes", "mins": "minutes", "minute": "minutes",
    "h": "hours", "hr": "hours", "hrs": "hours", "hour": "hours",
}

_Lock = threading.RLock()

_Sets = {}


def _SessionId():
    try:
        from streamlit.runtime.scriptrunner import get_script_run_ctx

        Context = get_script_run_ctx(suppress_warning=True)
        return Context.session_id if Context else None
    except Exception:
        return None


def _Set() -> dict:
    """The timers of the session that is calling (the caller holds _Lock)."""
    Id = _SessionId()
    if Id not in _Sets:
        for Old in [Key for Key, Value in _Sets.items() if Key is not None and not Value["timers"]]:
            del _Sets[Old]
        _Sets[Id] = {"timers": {}, "next": 0}
    return _Sets[Id]


class _SessionTimers(collections.abc.MutableMapping):
    """`Timers` as it was before: a dict from id to {"name", "end"}, but it shows the timers of the calling session."""

    def __getitem__(self, Key):
        with _Lock:
            return _Set()["timers"][Key]

    def __setitem__(self, Key, Value):
        with _Lock:
            _Set()["timers"][Key] = Value

    def __delitem__(self, Key):
        with _Lock:
            del _Set()["timers"][Key]

    def __iter__(self):
        with _Lock:
            return iter(list(_Set()["timers"]))

    def __len__(self):
        with _Lock:
            return len(_Set()["timers"])

    def __repr__(self):
        with _Lock:
            return repr(_Set()["timers"])

    def keys(self):
        with _Lock:
            return list(_Set()["timers"])

    def values(self):
        with _Lock:
            return list(_Set()["timers"].values())

    def items(self):
        with _Lock:
            return list(_Set()["timers"].items())


Timers = _SessionTimers()


def __getattr__(Name):
    if Name == "NextId":
        with _Lock:
            return _Set()["next"]
    raise AttributeError(f"module {__name__!r} has no attribute {Name!r}")


def _CheckAmount(Amount) -> None:
    if isinstance(Amount, bool) or not isinstance(Amount, (int, float)) or not math.isfinite(Amount) or Amount <= 0:
        raise ValueError(f"Amount must be a number above 0; got: {Amount!r}")


def toSeconds(Amount, Unit) -> float:
    if not isinstance(Unit, str) or Unit.strip().lower() not in {*Units, *_UnitNames}:
        raise ValueError(f"Unit must be one of {list(Units)}; got: {Unit}")

    _CheckAmount(Amount)
    Unit = Unit.strip().lower()
    Seconds = Amount * Units[_UnitNames.get(Unit, Unit)]
    if not math.isfinite(Seconds):
        raise ValueError(f"That is too much time: {Amount} {Unit}")
    return Seconds


def create_timer(Amount, Unit="seconds", Name=None, TimerId=None):
    Seconds = toSeconds(Amount, Unit)

    if Name is not None and not isinstance(Name, str):
        raise ValueError(f"Name must be a str; got: {Name!r}")
    if TimerId is not None and (isinstance(TimerId, bool) or not isinstance(TimerId, (int, str)) or TimerId == ""):
        raise ValueError(f"TimerId must be an int or a str; got: {TimerId!r}")

    with _Lock:
        Mine = _Set()
        if TimerId is None:
            while Mine["next"] in Mine["timers"]:
                Mine["next"] += 1
            TimerId = Mine["next"]
            Mine["next"] += 1
        elif TimerId in Mine["timers"]:
            raise ValueError(f"There is already a timer with id {TimerId!r}")

        if Name is None or not Name.strip():
            Name = f"Timer {TimerId}"

        Mine["timers"][TimerId] = {"name": Name, "end": time.time() + Seconds}

    logging.info(f"created timer {TimerId} ({Name}) for {Amount} {Unit}")
    return TimerId


def add_time(TimerId, Amount, Unit="seconds") -> None:
    Seconds = toSeconds(Amount, Unit)
    with _Lock:
        if TimerId not in Timers:
            raise KeyError(f"There is no timer with id {TimerId!r}")
        Timers[TimerId]["end"] = max(Timers[TimerId]["end"], time.time()) + Seconds
    logging.info(f"added {Amount} {Unit} to timer {TimerId}")


def cancel_timer(TimerId) -> bool:
    with _Lock:
        Existed = Timers.pop(TimerId, None) is not None
    logging.info(f"cancelled timer {TimerId}" if Existed else f"no timer {TimerId} to cancel")
    return Existed


def time_left(TimerId) -> float:
    with _Lock:
        if TimerId not in Timers:
            return 0
        return max(0, Timers[TimerId]["end"] - time.time())


def get_timer(TimerId):
    """{"id", "name", "left"} (left in seconds) or None if there is no such timer."""
    with _Lock:
        if TimerId not in Timers:
            return None
        return {"id": TimerId, "name": Timers[TimerId]["name"], "left": time_left(TimerId)}


def list_timers() -> list:
    """Every running timer as {"id", "name", "left"}, the one that runs out first at the top."""
    with _Lock:
        return sorted(({"id": Id, "name": Timer["name"], "left": time_left(Id)} for Id, Timer in Timers.items()),
                      key=lambda Timer: Timer["left"])


def check_timers() -> list:
    Warnings = []
    with _Lock:
        for TimerId in list(Timers):
            if time_left(TimerId) == 0:
                Warnings.append(f"{Timers[TimerId]['name']} is done!")
                logging.info(f"timer {TimerId} ran out")
                del Timers[TimerId]
    return Warnings


if __name__ == "__main__":
    logging.basicConfig(level=logging.WARNING)
    Pasta = create_timer(2, "seconds", "Pasta")
    Eggs = create_timer(3, "seconds", "Eggs")
    Tea = create_timer(60, "seconds", "Tea")
    cancel_timer(Tea)
    add_time(Pasta, 2, "seconds")
    for Second in range(1, 7):
        time.sleep(1)
        print(f"{Second} s: left {[(Timer['name'], round(Timer['left'])) for Timer in list_timers()]} {check_timers()}")