"""The last choice, by the rater alone: the finished version or one of the last passes, and how far it leans."""

from __future__ import annotations

import re
from collections.abc import Callable, Sequence
from functools import cmp_to_key, partial

from . import settings as s
from .rater import Kind, Rater, Views

Shown = tuple[str, Views]  # source of a version and its four front views

_BAKE = "  __bake404(THREE, root);\n"
_LEAN = re.compile(r"  root\.rotation\.x = (-?[\d.]+) \* Math\.PI / 180;\n")


def best(
    versions: Sequence[Shown],
    rater: Rater,
    show: Callable[[str], Views | None],
    is_sound: Callable[[str], bool],
    may_go_on: Callable[[], bool],
) -> str:
    """The source to deliver. The first version is the finished one, which stays unless another is clearly better."""
    source, views = _best_version(versions, rater, is_sound)
    now = _lean_of(source)
    if now is None:
        return source
    chosen, chosen_views, paid = source, views, 0.0
    for more, price in _lean_steps():
        lean = round(now) + more
        if not 0 <= lean <= s.STEEPEST_LEAN:
            continue
        if not may_go_on():
            break
        leaned = _with_lean(source, lean)
        seen = show(leaned)
        if seen is None:
            continue
        if rater.above("glance", seen, views, price) and rater.above("rate", seen, chosen_views, price - paid):
            chosen, chosen_views, paid = leaned, seen, price
    return chosen


def _lean_steps() -> list[tuple[int, float]]:
    """How many degrees more or less to try, and by how much each must be better."""
    if not s.LEAN_WIDER:
        return [(more, s.LEAN_PRICE * more * more) for more in s.LEAN_STEPS]
    steeper = [(more, min(s.LEAN_PRICE_MOST, s.LEAN_PRICE * more * more)) for more in s.LEAN_STEPS_WIDER]
    return steeper + [(-less, s.LEAN_PRICE_LESS) for less in s.LEAN_STEPS_LESS]


def _best_version(versions: Sequence[Shown], rater: Rater, is_sound: Callable[[str], bool]) -> Shown:
    finished, *others = versions
    promising = _promising(others, finished, rater)
    better = [one for one in promising if rater.above("rate", one[1], finished[1], s.PASS_LEAST)]
    return next((one for one in _ranked(better, rater, "rate") if is_sound(one[0])), finished)


def _promising(others: Sequence[Shown], finished: Shown, rater: Rater) -> list[Shown]:
    """The versions that are worth asking all networks about, by a glance."""
    most = s.GLANCE_KEPT
    gains = [(rater.glance(one[1]) - rater.glance(finished[1]), one) for one in others]
    gains.sort(key=lambda gain: -gain[0])
    if len(gains) > most and gains[most - 1][0] >= s.RATER_UNSURE + max(0.0, gains[most][0]):
        return [one for _, one in gains[:most]]
    better = [one for one in others if rater.above("glance", one[1], finished[1], 0)]
    return better if len(better) <= most else _ranked(better, rater, "glance")[:most]


def _ranked(versions: Sequence[Shown], rater: Rater, kind: Kind) -> list[Shown]:
    """The best version first."""
    return sorted(versions, key=cmp_to_key(partial(_compared, rater, kind)))


def _compared(rater: Rater, kind: Kind, one: Shown, other: Shown) -> int:
    return rater.above(kind, other[1], one[1], 0) - rater.above(kind, one[1], other[1], 0)


# ---- the lean of a finished source ----


def _entry(source: str) -> int:
    return source.rfind("export default")


def _lean_of(source: str) -> float | None:
    """The degrees by which the wrapper leans the object, None when that is not a fixed number."""
    wrapper = source[_entry(source) :]
    leans = _LEAN.findall(wrapper)
    if wrapper.count(_BAKE) != 1 or wrapper.count("root.rotation.x") != len(leans) or len(leans) > 1:
        return None
    return float(leans[0]) if leans else 0.0


def _with_lean(source: str, lean: int) -> str:
    entry = _entry(source)
    wrapper = _LEAN.sub("", source[entry:])
    if lean:
        wrapper = wrapper.replace(_BAKE, f"  root.rotation.x = {lean} * Math.PI / 180;\n{_BAKE}")
    return source[:entry] + wrapper
