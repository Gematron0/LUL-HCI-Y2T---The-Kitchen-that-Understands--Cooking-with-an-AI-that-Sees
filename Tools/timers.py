import logging
import time

Timers = {}
NextId = 0
Units = {"seconds": 1, "minutes": 60, "hours": 3600}


def toSeconds(Amount, Unit) -> float:
    if Unit not in Units:
        raise ValueError(f"Unit must be one of {list(Units)}; got: {Unit}")
    return Amount * Units[Unit]


def create_timer(Amount, Unit="seconds", Name=None, TimerId=None):
    global NextId
    if TimerId is None:
        TimerId = NextId
        NextId += 1
    if Name is None:
        Name = f"Timer {TimerId}"

    Timers[TimerId] = {"name": Name, "end": time.time() + toSeconds(Amount, Unit)}
    logging.info(f"created timer {TimerId} ({Name}) for {Amount} {Unit}")
    return TimerId


def add_time(TimerId, Amount, Unit="seconds") -> None:
    Timers[TimerId]["end"] += toSeconds(Amount, Unit)
    logging.info(f"added {Amount} {Unit} to timer {TimerId}")


def cancel_timer(TimerId) -> None:
    Timers.pop(TimerId, None)
    logging.info(f"cancelled timer {TimerId}")


def time_left(TimerId) -> float:
    return max(0, Timers[TimerId]["end"] - time.time())


def check_timers() -> list:
    # returns a warning for every timer that ran out and removes it
    Warnings = []
    for TimerId in list(Timers):
        if time_left(TimerId) == 0:
            Warnings.append(f"{Timers[TimerId]['name']} is done!")
            logging.info(f"timer {TimerId} ran out")
            del Timers[TimerId]
    return Warnings
