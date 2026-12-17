import math

Window = tuple[int, int]
PRIORITIES = {"high": 0, "medium": 1, "low": 2}


def free_windows(length: int, speech: list[Window], before: int, after: int, minimum: int) -> list[Window]:
    cursor = 0
    result = []
    protected = sorted((max(0, start - before), min(length, end + after)) for start, end in speech)
    for start, end in protected:
        if end <= start:
            continue
        if start - cursor >= minimum:
            result.append((cursor, start))
        cursor = max(cursor, end)
    if length - cursor >= minimum:
        result.append((cursor, length))
    return result


def overlap(left: Window, right: Window) -> int:
    return max(0, min(left[1], right[1]) - max(left[0], right[0]))


def estimate(text: str, speed: float) -> int:
    return math.ceil((max(len(text.split()) * 330, len(text) * 56) + 200) / speed)


def eligible(windows: list[Window], source: int, max_delay: int, earliest: int, latest: int) -> list[Window]:
    positions = []
    for left, right in windows:
        start = max(left, source, earliest)
        end = min(right, latest)
        if start <= source + max_delay and end > start:
            positions.append((start, end))
    return positions


def placement(windows: list[Window], duration: int) -> Window | None:
    return next(((start, start + duration) for start, end in windows if 0 < duration <= end - start), None)


def chronology(description):
    return description.source_start_ms, description.id


def narration_bounds(description, scheduled, length: int) -> Window:
    key = chronology(description)
    earlier = [item.playback_end_ms for item in scheduled if chronology(item) < key]
    later = [item.playback_start_ms for item in scheduled if chronology(item) > key]
    return max(earlier, default=0), min(later, default=length)
