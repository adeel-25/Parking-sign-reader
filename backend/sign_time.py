"""
Calculates whether a parking sign's restriction is in effect right now.

The days and times are read from the OCR text with simple rules, and the
comparison with the current time is done in code instead of by Gemini.
If the days or times cannot be read with confidence, the result is
"cannot be determined" instead of a guess.
"""

import re

DAY_NAMES = [
    "Monday", "Tuesday", "Wednesday", "Thursday",
    "Friday", "Saturday", "Sunday",
]

# OCR spellings of each day (index 0 = Monday)
DAY_PATTERN = (
    r"(MONDAY|MON|TUESDAY|TUES|TUE|WEDNESDAY|WED|THURSDAY|THURS|THUR|THU|"
    r"FRIDAY|FRI|SATURDAY|SAT|SUNDAY|SUN)"
)

DAY_INDEX = {
    "MON": 0, "MONDAY": 0,
    "TUE": 1, "TUES": 1, "TUESDAY": 1,
    "WED": 2, "WEDNESDAY": 2,
    "THU": 3, "THUR": 3, "THURS": 3, "THURSDAY": 3,
    "FRI": 4, "FRIDAY": 4,
    "SAT": 5, "SATURDAY": 5,
    "SUN": 6, "SUNDAY": 6,
}

DAY_RANGE_RE = re.compile(
    r"\b" + DAY_PATTERN + r"\s*(?:-|–|THRU|THROUGH|TO)\s*" + DAY_PATTERN + r"\b"
)
DAY_RE = re.compile(r"\b" + DAY_PATTERN + r"\b")

TIME = r"(\d{1,2}(?::\d{2})?\s*(?:AM|PM)?|MIDNIGHT|NOON)"
TIME_RANGE_RE = re.compile(TIME + r"\s*(?:-|–|TO|THRU)\s*" + TIME)
TIME_LIMIT_RE = re.compile(r"\b(\d)\s*(?:HOUR|HOURS|HR|HRS)\b")


def _clean(text):
    text = text.upper()
    text = text.replace("A.M.", "AM").replace("P.M.", "PM")
    text = text.replace(".", ":")
    text = re.sub(r"\s+", " ", text)
    return text


def _parse_time(value, default_period=None):
    """Returns (minutes after midnight, period) or None."""
    value = value.strip()
    if value == "MIDNIGHT":
        return 0, "AM"
    if value == "NOON":
        return 12 * 60, "PM"

    match = re.fullmatch(r"(\d{1,2})(?::(\d{2}))?\s*(AM|PM)?", value)
    if not match:
        return None

    hour = int(match.group(1))
    minute = int(match.group(2) or 0)
    period = match.group(3) or default_period

    if period is None or not 1 <= hour <= 12 or minute > 59:
        return None

    if period == "AM":
        hour = 0 if hour == 12 else hour
    else:
        hour = 12 if hour == 12 else hour + 12

    return hour * 60 + minute, period


def _parse_time_ranges(text):
    ranges = []
    for start_text, end_text in TIME_RANGE_RE.findall(text):
        end = _parse_time(end_text)
        if end is None:
            continue
        start = _parse_time(start_text, default_period=end[1])
        if start is None:
            continue

        start_minutes = start[0]
        # "11-1PM" style: a start without AM/PM that lands after the end
        if not re.search(r"AM|PM|MIDNIGHT|NOON", start_text) and start_minutes > end[0]:
            start_minutes -= 12 * 60

        ranges.append((start_minutes, end[0]))
    return ranges


def _parse_days(text):
    """Returns a set of day indexes, or None if no days were found."""
    days = set()

    for first, last in DAY_RANGE_RE.findall(text):
        start, end = DAY_INDEX[first], DAY_INDEX[last]
        day = start
        while True:
            days.add(day)
            if day == end:
                break
            day = (day + 1) % 7

    text_without_ranges = DAY_RANGE_RE.sub(" ", text)

    except_match = re.search(r"\bEXCEPT\b(.*)", text_without_ranges)
    if except_match:
        excluded = {DAY_INDEX[d] for d in DAY_RE.findall(except_match.group(1))}
        if not excluded:
            return None
        before_except = text_without_ranges[:except_match.start()]
        listed = {DAY_INDEX[d] for d in DAY_RE.findall(before_except)}
        base = (listed | days) or set(range(7))
        return base - excluded

    days |= {DAY_INDEX[d] for d in DAY_RE.findall(text_without_ranges)}
    return days or None


def _format_time(minutes):
    minutes %= 24 * 60
    hour, minute = divmod(minutes, 60)
    period = "AM" if hour < 12 else "PM"
    hour = hour % 12 or 12
    return f"{hour}:{minute:02d} {period}"


def parse_current_time(current_time):
    """
    Reads the day and 24-hour time sent by the app, for example
    "Monday, November 30, 2026, 12:21 PM (12:21 in 24-hour time)".
    Returns (day index, minutes after midnight) or None.
    """
    match = re.match(
        r"\s*(MONDAY|TUESDAY|WEDNESDAY|THURSDAY|FRIDAY|SATURDAY|SUNDAY)\b.*"
        r"\((\d{1,2}):(\d{2}) IN 24-HOUR TIME\)",
        current_time.upper(),
    )
    if not match:
        return None
    day = DAY_INDEX[match.group(1)]
    return day, int(match.group(2)) * 60 + int(match.group(3))


VEHICLE_ONLY_RE = re.compile(
    r"\b(COMMERCIAL VEHICLES? ONLY|COMMERCIAL ONLY|TRUCKS? LOADING ONLY|"
    r"TRUCKS? ONLY|TRUCK LOADING)\b"
)


def _split_day_groups(text):
    """
    Splits signs like "MON-FRI 6PM-MIDNIGHT SATURDAY 8AM-MIDNIGHT" into
    separate parts, each with its own days and times.
    """
    times = [m.span() for m in TIME_RANGE_RE.finditer(text)]
    day_spans = [m.span() for m in DAY_RANGE_RE.finditer(text)]
    covered = [range(a, b) for a, b in day_spans]
    for m in DAY_RE.finditer(text):
        if not any(m.start() in r for r in covered):
            day_spans.append(m.span())
    day_spans.sort()

    cuts = []
    for day_start, _ in day_spans:
        time_before = any(end <= day_start for _, end in times)
        time_after = any(start >= day_start for start, _ in times)
        last_cut = cuts[-1] if cuts else 0
        time_since_cut = any(last_cut <= start and end <= day_start for start, end in times)
        if time_before and time_after and time_since_cut:
            cuts.append(day_start)

    parts, previous = [], 0
    for cut in cuts:
        parts.append(text[previous:cut])
        previous = cut
    parts.append(text[previous:])
    return parts


def _sign_type(text, symbols):
    """prohibition, permission (time limit / metered), vehicle_only or unknown."""
    if VEHICLE_ONLY_RE.search(text):
        return "vehicle_only"
    if re.search(r"\bNO (PARKING|STANDING|STOPPING)\b|\bTOW[- ]?AWAY\b", text):
        return "prohibition"
    if "no_parking_cleaning" in symbols:
        return "prohibition"
    if TIME_LIMIT_RE.search(text) or "METER" in text:
        return "permission"
    return "unknown"


def get_sign_status(sign_lines, now, symbols=None):
    """
    sign_lines: OCR text lines for one sign.
    now: (day index, minutes after midnight) from parse_current_time.
    symbols: symbol classes YOLO matched to this sign, if any.
    Returns the full "Right now" sentence for Gemini to copy.
    """
    unknown = (
        "The status cannot be determined because the days or times on "
        "this sign could not be read clearly."
    )
    if now is None:
        return unknown

    symbols = symbols or []
    today, now_minutes = now
    intro = f"Today is {DAY_NAMES[today]}, {_format_time(now_minutes)}. "

    text = _clean(" ".join(str(line) for line in sign_lines))
    sign_type = _sign_type(text, symbols)

    if re.search(r"\bANY\s*TIME\b", text):
        if sign_type == "prohibition":
            return intro + "This restriction applies at all times, so you cannot park here at any time."
        return intro + "This restriction applies at all times."

    # Holidays are covered by the reminder at the end
    text = re.sub(r"\b(EXCEPT )?(NYC )?HOLIDAYS?\b", " ", text)

    notes = []
    if re.search(r"\bSCHOOL ?DAYS?\b", text):
        text = re.sub(r"\bSCHOOL ?DAYS?\b", " MON-FRI ", text)
        notes.append(
            "School days were treated as Monday to Friday; it may not apply "
            "on school holidays."
        )

    every_day = bool(re.search(r"\b(ALL DAYS|DAILY|EVERY ?DAY|7 DAYS)\b", text))

    # Every active window in the week as (start, end) in minutes from Monday 00:00
    windows = []
    for part in _split_day_groups(text):
        ranges = _parse_time_ranges(part)
        days = set(range(7)) if every_day else _parse_days(part)
        if not ranges or days is None:
            return intro + unknown
        for day in days:
            for start, end in ranges:
                window_start = day * 24 * 60 + start
                length = (end - start) % (24 * 60) or 24 * 60
                windows.append((window_start, window_start + length))

    if not windows:
        return intro + unknown

    week = 7 * 24 * 60
    day_minutes = 24 * 60
    now_abs = today * day_minutes + now_minutes
    limit = TIME_LIMIT_RE.search(text)
    hours = int(limit.group(1)) if limit else None
    metered = "METER" in text
    vehicle_only = VEHICLE_ONLY_RE.search(text)
    vehicle = "commercial vehicles" if vehicle_only and "COMMERCIAL" in vehicle_only.group(1) else "trucks"

    def describe(abs_minutes):
        day = (abs_minutes // day_minutes) % 7
        return "today" if day == today and abs_minutes - now_abs < day_minutes else DAY_NAMES[day]

    def at_time(abs_minutes):
        """'6:00 PM today', or 'midnight tonight' for an end at 12:00 AM."""
        if abs_minutes % day_minutes == 0:
            night_of = ((abs_minutes // day_minutes) - 1) % 7
            if night_of == today and abs_minutes - now_abs <= day_minutes:
                return "midnight tonight"
            return f"midnight ({DAY_NAMES[night_of]} night)"
        return f"{_format_time(abs_minutes)} {describe(abs_minutes)}"

    def clock(abs_minutes):
        return "midnight" if abs_minutes % day_minutes == 0 else _format_time(abs_minutes)

    def starts(abs_minutes):
        return f"{describe(abs_minutes)} at {_format_time(abs_minutes)}"

    def limit_text():
        meter = " and must pay the meter" if metered else ""
        if hours:
            return f"for up to {hours} hours{meter}"
        return "if you pay the meter" if metered else ""

    active_end = None
    for start, end in sorted(windows):
        for shift in (-week, 0):
            if start + shift <= now_abs < end + shift:
                active_end = max(active_end or 0, end + shift)

    if active_end is not None:
        # Join windows that touch, so the end time is the real end
        changed = True
        while changed:
            changed = False
            for start, end in windows:
                for shift in (-week, 0, week):
                    if start + shift <= active_end < end + shift:
                        active_end = end + shift
                        changed = True

        until = at_time(active_end)
        limit_reaches_end = bool(hours) and now_abs + hours * 60 >= active_end
        move_by = clock(now_abs + hours * 60) if hours else None

        if sign_type == "prohibition":
            result = f"This restriction is in effect right now until {until}, so you cannot park here until then."
        elif sign_type == "vehicle_only":
            result = f"This restriction is in effect right now until {until}. Only {vehicle} may park here during these hours"
            if hours:
                result += f"; {vehicle} can park {limit_text()}"
                if not limit_reaches_end:
                    result += f", so one parked now must move by {move_by}"
            result += f". Other vehicles cannot park here until {until}."
        elif sign_type == "permission":
            result = f"These parking rules apply right now until {until}. You can park here {limit_text()}"
            if hours and not limit_reaches_end:
                result += f", so a car parked now must move by {move_by}."
            elif hours:
                result += f". This sign's time limit ends at {until}, so a car parked now does not need to move before then."
            else:
                result += "."
        else:
            result = f"This sign's rules are in effect right now until {until}."
            if hours and not limit_reaches_end:
                result += f" With the {hours}-hour limit, a car parked now must move by {move_by}."
    else:
        next_start = now_abs + min((start - now_abs) % week for start, _ in windows)
        when = starts(next_start)

        if sign_type == "prohibition":
            result = (
                f"This restriction is not in effect right now. It starts again {when}, "
                f"so a car parked here must be moved before then."
            )
        elif sign_type == "vehicle_only":
            result = (
                f"This restriction is not in effect right now. Starting {when}, only "
                f"{vehicle} may park here, so other vehicles must be moved before then."
            )
        elif sign_type == "permission":
            result = (
                f"This sign's parking rules do not apply right now. Starting {when}, "
                f"you can park here {limit_text()}. Check the other signs on the "
                f"pole for what applies before then."
            )
        else:
            result = f"This sign's rules are not in effect right now. They start again {when}."

    result += " Holiday rules may differ."
    if notes:
        result += " " + " ".join(notes)
    return intro + result
