import datetime

from drive_times.core import DriveTimesTool

NOW = datetime.datetime(2026, 11, 14, 12, 0, 0, tzinfo=datetime.timezone.utc)
KEY = "TESTKEY-123456"
GOOD_ARGS = {
    "origins": ["500 Market St, San Francisco, CA"],
    "destinations": ["1 Infinite Loop, Cupertino, CA", "Nowhere Fake Rd"],
}


class FakeTransport:
    """Records every request and returns a canned response or raises a canned error."""

    def __init__(self, response=None, error=None):
        self.response = response
        self.error = error
        self.calls = []

    def post(self, url, headers, body):
        self.calls.append((url, headers, body))
        if self.error is not None:
            raise self.error
        return self.response


def matrix_response():
    return [
        {"originIndex": 0, "destinationIndex": 0, "status": {}, "distanceMeters": 18400,
         "duration": "1380s", "condition": "ROUTE_EXISTS"},
        {"originIndex": 0, "destinationIndex": 1, "status": {}, "condition": "ROUTE_NOT_FOUND"},
    ]


def make_tool(**kw):
    kw.setdefault("api_key", KEY)
    kw.setdefault("transport", FakeTransport(matrix_response()))
    kw.setdefault("clock", lambda: NOW)
    return DriveTimesTool(**kw)
