"""drive_times: a provider-neutral tool that gives an AI model real drive times.

A model that guesses drive times is wrong often enough to cost a rep an appointment.
This tool lets the model ASK instead. It is defined once, as plain JSON Schema, and the
adapters in drive_times/adapters/ convert it for Amazon Bedrock, Claude, OpenAI and Gemini.

Google's Distance Matrix API is now labelled "legacy". This tool uses its replacement,
the Routes API (computeRouteMatrix), so new code does not start on an old endpoint.

Guardrails enforced here, in code:
  1. Business addresses only - obvious home-address wording is refused. This check is
     best effort; the written policy is the real control.
  2. Read-only             - one HTTPS POST that asks for times. Nothing is ever written.
  3. Provenance            - every result carries its source, retrieval time, mode,
                             departure time and traffic model, and says it is an estimate.
  4. Caps                  - at most 10 origins x 10 destinations per call, and a per-run
                             call budget.
  5. Key handling          - the Google key stays on this side of the model. It is sent in a
                             header, never in a URL, and is redacted from error messages.

Standard library only. No provider SDK is imported here.
"""
import datetime
import json
import os
import re
import urllib.error
import urllib.request

ROUTES_URL = "https://routes.googleapis.com/distanceMatrix/v2:computeRouteMatrix"
FIELD_MASK = "originIndex,destinationIndex,duration,distanceMeters,status,condition"
SOURCE = "Google Routes API"
KEY_ENV = "GOOGLE_MAPS_API_KEY"
MODES = ("DRIVE", "WALK", "BICYCLE", "TRANSIT")
DEPART_MODES = ("DRIVE", "TRANSIT")
MAX_WAYPOINTS = 10
MAX_TEXT = 200
TIMEOUT = 10
NOTE = ("Estimates from Google's routing service. Traffic can change them. "
        "Confirm tight appointment windows in a mapping app.")

HOME_RE = re.compile(
    r"\b(?:home address|(?:my|his|her|their|customer'?s?|prospect'?s?|contact'?s?|rep'?s?)"
    r"\s+(?:home|house|residence|apartment))\b", re.I)
LATLNG_RE = re.compile(r"^\s*(-?\d{1,3}(?:\.\d+)?)\s*,\s*(-?\d{1,3}(?:\.\d+)?)\s*$")
PLACE_ID_RE = re.compile(r"[A-Za-z0-9_-]{10,200}")


class ToolError(Exception):
    """Base class. Adapters turn these into an error result the model can read."""


class ValidationError(ToolError):
    pass


class ConfigError(ToolError):
    pass


class UpstreamError(ToolError):
    pass


class BudgetExceeded(ToolError):
    pass


# ---------- input parsing ----------

def parse_waypoint(value):
    """Turn a string into a Routes API waypoint. Accepts an address, 'place_id:<id>', or 'lat,lng'."""
    if not isinstance(value, str) or not value.strip():
        raise ValidationError("each origin and destination must be a non-empty string")
    text = value.strip()
    if len(text) > MAX_TEXT:
        raise ValidationError("an address is longer than %d characters" % MAX_TEXT)
    if text.lower().startswith("place_id:"):
        place_id = text[len("place_id:"):].strip()
        if not PLACE_ID_RE.fullmatch(place_id):
            raise ValidationError("place_id is not a valid Place ID")
        return {"waypoint": {"placeId": place_id}}
    m = LATLNG_RE.match(text)
    if m:
        lat, lng = float(m.group(1)), float(m.group(2))
        if not (-90 <= lat <= 90 and -180 <= lng <= 180):
            raise ValidationError("latitude or longitude is out of range")
        return {"waypoint": {"location": {"latLng": {"latitude": lat, "longitude": lng}}}}
    if HOME_RE.search(text):
        raise ValidationError("refused: business addresses only. Do not send a person's home address.")
    return {"waypoint": {"address": text}}


def parse_depart_at(value, mode, now):
    """Return an RFC 3339 UTC string like 2026-11-20T17:00:00Z, or None when no time was given."""
    if value is None:
        return None
    if mode not in DEPART_MODES:
        raise ValidationError("depart_at is only supported for DRIVE and TRANSIT")
    if not isinstance(value, str):
        raise ValidationError("depart_at must be an ISO 8601 string")
    try:
        moment = datetime.datetime.fromisoformat(value.strip().replace("Z", "+00:00"))
    except ValueError:
        raise ValidationError("depart_at must be ISO 8601, for example 2026-11-20T09:00:00-08:00")
    if moment.tzinfo is None:
        raise ValidationError("depart_at needs a time zone offset")
    moment = moment.astimezone(datetime.timezone.utc)
    if moment <= now:
        raise ValidationError("depart_at must be in the future")
    return moment.strftime("%Y-%m-%dT%H:%M:%SZ")


def parse_duration(text):
    """Routes API durations look like '165s' or '165.5s'."""
    if not isinstance(text, str):
        return None
    m = re.fullmatch(r"(\d+(?:\.\d+)?)s", text)
    return int(round(float(m.group(1)))) if m else None


# ---------- transport ----------

class UrllibTransport:
    """The only network code in the package: one HTTPS POST. Swap it for a fake in tests."""

    def __init__(self, opener=None, timeout=TIMEOUT):
        self._open = opener or urllib.request.urlopen
        self._timeout = timeout

    def post(self, url, headers, body):
        request = urllib.request.Request(url, data=json.dumps(body).encode("utf-8"),
                                         headers=headers, method="POST")
        try:
            with self._open(request, timeout=self._timeout) as response:
                return json.loads(response.read().decode("utf-8"))
        except urllib.error.HTTPError as e:
            detail = e.read().decode("utf-8", "replace")[:300] if hasattr(e, "read") else ""
            raise UpstreamError("routing service returned HTTP %s: %s" % (e.code, detail))
        except (urllib.error.URLError, OSError, ValueError) as e:
            raise UpstreamError("could not reach the routing service: %s" % e)


# ---------- the tool ----------

class DriveTimesTool:
    NAME = "drive_times"
    DESCRIPTION = (
        "Get real drive, walk, bike or transit times and distances between business locations, "
        "using Google's routing service. Use it instead of guessing. "
        "Use business addresses only, never a person's home address. "
        "Results are estimates: report them with their source and time, say they can change with "
        "traffic, and tell the user to confirm tight appointment windows in a mapping app. "
        "Each origin or destination is a string: a street address, 'place_id:<Google Place ID>', "
        "or 'latitude,longitude'. At most 10 origins and 10 destinations per call."
    )
    INPUT_SCHEMA = {
        "type": "object",
        "properties": {
            "origins": {
                "type": "array",
                "description": "Where trips start. Business addresses, 'place_id:<id>', or 'lat,lng'.",
                "items": {"type": "string"},
                "minItems": 1,
                "maxItems": MAX_WAYPOINTS,
            },
            "destinations": {
                "type": "array",
                "description": "Where trips end. Business addresses, 'place_id:<id>', or 'lat,lng'.",
                "items": {"type": "string"},
                "minItems": 1,
                "maxItems": MAX_WAYPOINTS,
            },
            "mode": {
                "type": "string",
                "description": "Travel mode. Defaults to DRIVE.",
                "enum": list(MODES),
            },
            "depart_at": {
                "type": "string",
                "description": "Optional future departure time, ISO 8601 with a time zone offset. "
                               "Only for DRIVE and TRANSIT. For DRIVE it turns on traffic-aware estimates.",
            },
        },
        "required": ["origins", "destinations"],
    }

    def __init__(self, api_key=None, transport=None, clock=None, max_calls=5):
        self._api_key = api_key
        self._transport = transport or UrllibTransport()
        self._clock = clock or (lambda: datetime.datetime.now(datetime.timezone.utc))
        self._calls_left = max_calls

    def _key(self):
        key = (self._api_key or os.environ.get(KEY_ENV) or "").strip()
        if not key:
            raise ConfigError("set %s, or pass api_key (see drive_times/keys.py for Secrets Manager)" % KEY_ENV)
        # A key with whitespace or control characters cannot be a real key, and http.client would
        # echo it (as a repr) in its error text. Refuse it here without quoting it.
        if any(c.isspace() or ord(c) < 32 or ord(c) == 127 for c in key):
            raise ConfigError("the API key contains whitespace or control characters; check how it was loaded")
        return key

    @staticmethod
    def _redact(text, key):
        # Cover the plain key plus the repr forms that http.client puts in header errors.
        for form in (key, repr(key)[1:-1], repr(key.encode())[2:-1]):
            if form:
                text = text.replace(form, "[redacted]")
        return text

    @staticmethod
    def _waypoints(value, label):
        if not isinstance(value, list) or not value:
            raise ValidationError("%s must be a non-empty list" % label)
        if len(value) > MAX_WAYPOINTS:
            raise ValidationError("%s has more than %d entries" % (label, MAX_WAYPOINTS))
        return [parse_waypoint(v) for v in value]

    def call(self, arguments):
        if not isinstance(arguments, dict):
            raise ValidationError("arguments must be a JSON object")
        now = self._clock()
        mode = arguments.get("mode", "DRIVE")
        if mode not in MODES:
            raise ValidationError("mode must be one of: " + ", ".join(MODES))
        origins = self._waypoints(arguments.get("origins"), "origins")
        destinations = self._waypoints(arguments.get("destinations"), "destinations")
        depart = parse_depart_at(arguments.get("depart_at"), mode, now)
        key = self._key()
        if self._calls_left <= 0:
            raise BudgetExceeded("the call budget for this run is used up")
        self._calls_left -= 1

        body = {"origins": origins, "destinations": destinations, "travelMode": mode}
        traffic = None
        if mode == "DRIVE":
            traffic = "TRAFFIC_AWARE" if depart else "TRAFFIC_UNAWARE"
            body["routingPreference"] = traffic
        if depart:
            body["departureTime"] = depart
        headers = {"Content-Type": "application/json", "X-Goog-Api-Key": key, "X-Goog-FieldMask": FIELD_MASK}
        failure = None
        try:
            raw = self._transport.post(ROUTES_URL, headers, body)
        except ToolError as e:
            failure = type(e)(self._redact(str(e), key))
        except Exception as e:
            failure = UpstreamError("routing service call failed: " + self._redact(str(e), key))
        if failure is not None:
            # Raised outside the except block so the key-bearing original is not kept as __context__.
            raise failure from None
        return self._result(raw, arguments, mode, depart, traffic, now)

    @staticmethod
    def _result(raw, arguments, mode, depart, traffic, now):
        if not isinstance(raw, list):
            raise UpstreamError("unexpected response from the routing service")
        for item in raw:
            if not isinstance(item, dict):
                raise UpstreamError("unexpected response from the routing service")
            for field in ("originIndex", "destinationIndex"):
                if field in item and (not isinstance(item[field], int) or isinstance(item[field], bool)):
                    raise UpstreamError("unexpected response from the routing service")
            # Rule: a present "duration" must be a string, so an explicit null is malformed;
            # a missing key is fine (no duration for that element).
            if "duration" in item and not isinstance(item["duration"], str):
                raise UpstreamError("unexpected response from the routing service")
            if "status" in item and not isinstance(item["status"], dict):
                raise UpstreamError("unexpected response from the routing service")
            if "distanceMeters" in item and (not isinstance(item["distanceMeters"], (int, float))
                                             or isinstance(item["distanceMeters"], bool)):
                raise UpstreamError("unexpected response from the routing service")
        elements = []
        for item in sorted(raw, key=lambda e: (e.get("originIndex", 0), e.get("destinationIndex", 0))):
            o, d = item.get("originIndex", 0), item.get("destinationIndex", 0)
            seconds = parse_duration(item.get("duration"))
            meters = item.get("distanceMeters")
            code = (item.get("status") or {}).get("code", 0)
            if code:
                status = "ERROR_%s" % code
            elif item.get("condition") == "ROUTE_NOT_FOUND":
                status = "ROUTE_NOT_FOUND"
            elif seconds is not None:
                status = "OK"
            else:
                status = "UNKNOWN"
            if status == "OK":
                summary = "Origin %d to destination %d: %d min, %.1f km (%s)" % (
                    o, d, round(seconds / 60.0), (meters or 0) / 1000.0, mode)
            elif status == "ROUTE_NOT_FOUND":
                summary = "Origin %d to destination %d: no route found (%s)" % (o, d, mode)
            else:
                summary = "Origin %d to destination %d: could not be computed (%s)" % (o, d, status)
            elements.append({"origin_index": o, "destination_index": d, "duration_seconds": seconds,
                             "distance_meters": meters, "status": status, "summary": summary})
        return {
            "source": SOURCE,
            "retrieved_at": now.strftime("%Y-%m-%dT%H:%M:%SZ"),
            "mode": mode,
            "depart_at": depart,
            "traffic_model": traffic,
            "origins": list(arguments["origins"]),
            "destinations": list(arguments["destinations"]),
            "elements": elements,
            "note": NOTE,
        }
