"""Draft the reply email. It asks only for what is in missing_info.

This is a plain template, not a second model call: free, predictable and easy to test.
"""

from app.models import BookingRecord


def draft_reply(record: BookingRecord) -> str:
    trip = _describe_trip(record)
    lines = ["Hello,", "", f"Thank you for your enquiry{trip}."]

    if not record.missing_info:
        lines += ["", "We have everything we need and will send you some options shortly."]
    else:
        lines += ["", "To put together the best options for you, could you please let us know:"]
        lines += [f"{n}. {item.question}" for n, item in enumerate(record.missing_info, start=1)]

    lines += ["", "Kind regards,", "The Travel Desk"]
    return "\n".join(lines)


def _describe_trip(record: BookingRecord) -> str:
    cities = [stop.city for stop in record.route]
    if len(cities) < 2:
        return ""
    if cities[0] == cities[-1]:
        cities = cities[:-1]  # a return trip: "London to Tokyo", not "London to Tokyo to London"
    return " about travelling from " + " to ".join(cities)
