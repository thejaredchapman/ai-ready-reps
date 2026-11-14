# Drive-Times Tool Implementation Plan

> **For agentic workers:** REQUIRED SUB-SKILL: Use superpowers:subagent-driven-development (recommended) or superpowers:executing-plans to implement this plan task-by-task. Steps use checkbox (`- [ ]`) syntax for tracking.

**Goal:** Ship a tested, provider-neutral `drive_times` tool (Google Routes API) with Amazon Bedrock, Claude, OpenAI and Gemini adapters, plus the site, guide and README content around it.

**Architecture:** One stdlib-only `core.py` owns the tool definition (plain JSON Schema), validation, the Routes API request, and result shaping. Four thin adapter modules convert that definition to each provider's tool format and run that provider's tool loop. Everything is tested offline with injected fakes. Spec: `docs/superpowers/specs/2026-11-14-drive-times-tool-design.md`.

**Tech Stack:** Python 3.9 (the dev machine has 3.9.6), `unittest`, standard library only in `core.py`. `boto3`, `anthropic`, `openai` and `google-genai` are imported lazily inside example scripts only, never by tests. The site is the single file `index.html` (no build step).

## Global Constraints

- Core (`drive_times/core.py`, `drive_times/keys.py`) uses the Python standard library only. Adapters never import a provider SDK; SDK clients are always passed in by the caller.
- Python 3.9 compatible: no `X | Y` type unions, no `match` statements, no `str.removeprefix`.
- Tests run with: `cd reference-implementation/drive-times && python3 -m unittest discover -s tests -t . -v`. No test touches the network or needs credentials.
- API choice: build on the Routes API `POST https://routes.googleapis.com/distanceMatrix/v2:computeRouteMatrix`. Name the legacy Distance Matrix API only to explain why it is not used.
- Guardrails (from the spec): business addresses only (never a person's home); read-only; provenance on every result (`source`, `retrieved_at`, `mode`, `depart_at`, `traffic_model`); at most 10 origins by 10 destinations per call; per-run call budget; the Google key is never put in a prompt, URL, or log, and is redacted from errors.
- Vendor facts on the site and in the guide come only from `docs/superpowers/notes/2026-11-14-drive-times-facts.md` (written in Task 1). Label each source "direct" (page opened and read) or "excerpt" honestly, with a check date. Do not state a fact that is not in that notes file.
- Copy tone: match the existing site and guide: short sentences, plain English, no marketing language. The project is not affiliated with any vendor.
- Use absolute paths from the repo root `/Users/thejaredchapman/coding_stuff/developer_improvements/ai-ready-reps`. Every commit message ends with the line `Co-Authored-By: Claude Sonnet 5.5 <noreply@anthropic.com>`.

---

## File Structure

```
reference-implementation/drive-times/
  README.md                       (Task 6)
  drive_times/
    __init__.py                   (Task 2)  public exports
    core.py                       (Task 2)  tool definition, validation, request, result, transport
    keys.py                       (Task 3)  load the Google key from env or AWS Secrets Manager
    adapters/
      __init__.py                 (Task 4)  empty
      common.py                   (Task 4)  shared tool-call execution, system prompt, turn limit
      bedrock.py                  (Task 4)  Converse API loop
      claude.py                   (Task 5)  Anthropic Messages API loop
      openai.py                   (Task 5)  Chat Completions loop
      gemini.py                   (Task 5)  google-genai loop
  examples/
    live_bedrock.py               (Task 6)  runs only with real credentials
  tests/
    __init__.py                   (Task 2)
    fakes.py                      (Task 2)  FakeTransport, canned Routes response, make_tool
    test_core.py                  (Task 2)
    test_keys.py                  (Task 3)
    test_bedrock.py               (Task 4)
    test_adapters.py              (Task 5)  Claude, OpenAI, Gemini
docs/superpowers/notes/2026-11-14-drive-times-facts.md   (Task 1)
index.html                        (Tasks 7, 8)
ai-ready-reps-company-guide.md    (Task 9)
README.md                         (Task 9)
docs/superpowers/specs/2026-11-14-drive-times-tool-design.md  (Task 9: add keys.py to the layout)
```

The spec's layout did not list `keys.py`; it is added because the spec requires the key to come from an environment variable or Secrets Manager. Task 9 updates the spec.

---

### Task 1: Verify vendor and API facts at source

**Files:**
- Create: `docs/superpowers/notes/2026-11-14-drive-times-facts.md`

**Interfaces:**
- Produces: a notes file that Tasks 2, 4, 6, 8 and 9 rely on. It must answer the numbered questions below, each with the source URL, whether the page was opened and read ("direct") or only seen as a search excerpt ("excerpt"), and the date checked.

Read each page itself (use the `web-fetch` agent or the browser tools; do not answer from memory). Pages that block automated access are recorded as "excerpt" with the search excerpt quoted.

- [ ] **Step 1: Read the Google pages and record answers**

Sources to open:
- https://developers.google.com/maps/documentation/routes/migrate-routes
- https://developers.google.com/maps/documentation/distance-matrix/overview
- https://developers.google.com/maps/documentation/routes/compute_route_matrix
- https://developers.google.com/maps/documentation/routes/usage-and-billing
- https://cloud.google.com/maps-platform/terms/maps-service-terms (Service Specific Terms) and https://developers.google.com/maps/documentation/routes/policies

Answer in the notes file:
1. Is the Distance Matrix API labelled legacy? Is there a published shutdown or deprecation date? (Write "none published" if none.)
2. Exact `computeRouteMatrix` request shape: waypoint forms (`address`, `placeId`, `location.latLng`), `travelMode` values, `routingPreference` values and which travel modes allow it, whether `departureTime` is allowed per travel mode and whether it must be in the future, the field mask header name, and the response element fields (`originIndex`, `destinationIndex`, `duration`, `distanceMeters`, `status`, `condition`).
3. Element limits per request (the 10 x 10 cap in this project must fit under all of them, including TRANSIT and traffic-aware modes).
4. Billing: which SKU tier `computeRouteMatrix` falls in with the field mask `originIndex,destinationIndex,duration,distanceMeters,status,condition`, whether `TRAFFIC_AWARE` costs more than `TRAFFIC_UNAWARE`, and the free usage allowance if the page states one.
5. Terms: any statement on caching or storing Routes content, on showing results on a non-Google map, and on sending Maps content to a third-party AI model. Quote the sentence; do not paraphrase.

- [ ] **Step 2: Read the AWS pages and record answers**

Sources to open:
- https://docs.aws.amazon.com/bedrock/latest/userguide/tool-use-inference-call.html
- https://docs.aws.amazon.com/bedrock/latest/userguide/conversation-inference-supported-models-features.html
- https://docs.aws.amazon.com/bedrock/latest/APIReference/API_runtime_ToolResultContentBlock.html

Answer in the notes file:
6. The exact Converse request/response field names for tools (`toolConfig.tools[].toolSpec.name/description/inputSchema.json`, `stopReason`, `toolUse.toolUseId/name/input`, `toolResult.toolUseId/content/status`).
7. Which `toolResult` content block types exist (`json`, `text`, others) and whether any models accept only `text`. This decides whether `bedrock.py` sends `{"text": ...}` or `{"json": ...}`; the plan assumes `{"text": <json string>}` because it works for every model.
8. The URL of AWS's model feature matrix page and how it marks tool-use support (do not copy a model list into the repo; link it).

- [ ] **Step 3: Write the notes file**

Create `docs/superpowers/notes/2026-11-14-drive-times-facts.md` with one section per question (1 to 8): the finding in plain words, the source URL, `how: direct|excerpt`, the date checked, and any quoted sentence. If a finding contradicts an assumption in this plan (field names, `departureTime` rules, element limits, the `text` vs `json` content block), add a section "Plan corrections" at the top listing each one, and apply the correction wherever the plan's code is affected as you reach that task.

- [ ] **Step 4: Commit**

```bash
cd /Users/thejaredchapman/coding_stuff/developer_improvements/ai-ready-reps
git add docs/superpowers/notes/2026-11-14-drive-times-facts.md
git commit -m "Record verified Routes API and Bedrock facts for the drive-times tool

Co-Authored-By: Claude Sonnet 5.5 <noreply@anthropic.com>"
```

---

### Task 2: Core tool (validation, request, result, transport)

**Files:**
- Create: `reference-implementation/drive-times/drive_times/__init__.py`
- Create: `reference-implementation/drive-times/drive_times/core.py`
- Create: `reference-implementation/drive-times/tests/__init__.py` (empty)
- Create: `reference-implementation/drive-times/tests/fakes.py`
- Test: `reference-implementation/drive-times/tests/test_core.py`

**Interfaces:**
- Consumes: Task 1 notes (field names and `departureTime` rules). If the notes contradict the code below, follow the notes and keep every name in this Interfaces block unchanged.
- Produces (later tasks rely on these exact names):
  - `drive_times.core`: `ROUTES_URL`, `FIELD_MASK`, `SOURCE`, `KEY_ENV` (`"GOOGLE_MAPS_API_KEY"`), `MODES`, `MAX_WAYPOINTS` (10)
  - Exceptions: `ToolError(Exception)`; subclasses `ValidationError`, `ConfigError`, `UpstreamError`, `BudgetExceeded`
  - `parse_waypoint(value) -> dict`, `parse_depart_at(value, mode, now) -> Optional[str]`
  - `class UrllibTransport(opener=None, timeout=10)` with `post(url, headers, body) -> object`
  - `class DriveTimesTool(api_key=None, transport=None, clock=None, max_calls=5)` with class attributes `NAME` (`"drive_times"`), `DESCRIPTION` (str), `INPUT_SCHEMA` (dict), and method `call(arguments) -> dict`
  - `drive_times/__init__.py` re-exports `DriveTimesTool, UrllibTransport, ToolError, ValidationError, ConfigError, UpstreamError, BudgetExceeded`
  - `tests.fakes`: `NOW`, `KEY`, `GOOD_ARGS`, `FakeTransport(response=None, error=None)` (records `.calls` as `(url, headers, body)` tuples), `matrix_response()`, `make_tool(**kw)`

Result shape returned by `call` (a dict, JSON-serializable):

```python
{
  "source": "Google Routes API",
  "retrieved_at": "2026-11-14T12:00:00Z",
  "mode": "DRIVE",
  "depart_at": None,            # or "2026-11-20T17:00:00Z"
  "traffic_model": "TRAFFIC_UNAWARE",   # "TRAFFIC_AWARE", or None for non-DRIVE modes
  "origins": ["..."], "destinations": ["..."],
  "elements": [{"origin_index": 0, "destination_index": 0, "duration_seconds": 1380,
                "distance_meters": 18400, "status": "OK", "summary": "Origin 0 to destination 0: 23 min, 18.4 km (DRIVE)"}],
  "note": "Estimates from Google's routing service. ..."
}
```

- [ ] **Step 1: Write the test helpers**

Create `reference-implementation/drive-times/tests/__init__.py` as an empty file, then create `tests/fakes.py`:

```python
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
```

- [ ] **Step 2: Write the failing core tests**

Create `tests/test_core.py`:

```python
import io
import json
import unittest
import urllib.error

from drive_times import core
from drive_times.core import (BudgetExceeded, ConfigError, DriveTimesTool, UpstreamError,
                              UrllibTransport, ValidationError)
from tests.fakes import GOOD_ARGS, KEY, NOW, FakeTransport, make_tool, matrix_response


class Waypoints(unittest.TestCase):
    def test_address_place_id_and_latlng(self):
        self.assertEqual(core.parse_waypoint("500 Market St, San Francisco"),
                         {"waypoint": {"address": "500 Market St, San Francisco"}})
        self.assertEqual(core.parse_waypoint("place_id:ChIJN1t_tDeuEmsRUsoyG83frY4"),
                         {"waypoint": {"placeId": "ChIJN1t_tDeuEmsRUsoyG83frY4"}})
        self.assertEqual(core.parse_waypoint("47.6, -122.3"),
                         {"waypoint": {"location": {"latLng": {"latitude": 47.6, "longitude": -122.3}}}})

    def test_rejects_empty_nonstring_overlong_and_bad_coordinates(self):
        for bad in ["", "   ", None, 5, "x" * 201, "95.0, 10.0", "10.0, 190.0", "place_id:short"]:
            with self.assertRaises(ValidationError, msg=repr(bad)):
                core.parse_waypoint(bad)

    def test_refuses_home_addresses_but_not_business_names_containing_home(self):
        for bad in ["my home", "the customer's home address", "prospect home", "his residence, 12 Oak St"]:
            with self.assertRaises(ValidationError, msg=bad):
                core.parse_waypoint(bad)
        core.parse_waypoint("Home Depot, 123 Main St, Austin, TX")


class DepartAt(unittest.TestCase):
    def test_none_passes_through(self):
        self.assertIsNone(core.parse_depart_at(None, "DRIVE", NOW))

    def test_offset_is_converted_to_utc(self):
        self.assertEqual(core.parse_depart_at("2026-11-20T09:00:00-08:00", "DRIVE", NOW), "2026-11-20T17:00:00Z")
        self.assertEqual(core.parse_depart_at("2026-11-20T17:00:00Z", "TRANSIT", NOW), "2026-11-20T17:00:00Z")

    def test_rejects_naive_past_garbage_and_unsupported_modes(self):
        for value, mode in [("2026-11-20T09:00:00", "DRIVE"), ("2026-11-01T09:00:00Z", "DRIVE"),
                            ("next tuesday", "DRIVE"), ("2026-11-20T09:00:00Z", "WALK"),
                            ("2026-11-20T09:00:00Z", "BICYCLE"), (12345, "DRIVE")]:
            with self.assertRaises(ValidationError, msg=(value, mode)):
                core.parse_depart_at(value, mode, NOW)


class Schema(unittest.TestCase):
    def test_schema_is_plain_and_portable(self):
        s = DriveTimesTool.INPUT_SCHEMA
        self.assertEqual(s["type"], "object")
        self.assertEqual(s["required"], ["origins", "destinations"])
        self.assertEqual(s["properties"]["mode"]["enum"], list(core.MODES))
        self.assertEqual(s["properties"]["origins"]["maxItems"], core.MAX_WAYPOINTS)
        text = json.dumps(s)
        for banned in ("additionalProperties", "oneOf", "anyOf", "$schema", "$ref"):
            self.assertNotIn(banned, text)

    def test_name_and_description_state_the_guardrails(self):
        self.assertEqual(DriveTimesTool.NAME, "drive_times")
        d = DriveTimesTool.DESCRIPTION.lower()
        for phrase in ("business addresses", "home", "estimate"):
            self.assertIn(phrase, d)


class Validation(unittest.TestCase):
    def call(self, **overrides):
        args = dict(GOOD_ARGS)
        args.update(overrides)
        return make_tool().call(args)

    def test_caps_and_empty_lists(self):
        for key in ("origins", "destinations"):
            with self.assertRaises(ValidationError):
                self.call(**{key: ["1 Main St"] * 11})
            with self.assertRaises(ValidationError):
                self.call(**{key: []})
            with self.assertRaises(ValidationError):
                self.call(**{key: "1 Main St"})

    def test_bad_mode_and_non_object_arguments(self):
        with self.assertRaises(ValidationError):
            self.call(mode="FLY")
        with self.assertRaises(ValidationError):
            make_tool().call("not an object")

    def test_invalid_call_does_not_spend_budget_or_hit_network(self):
        transport = FakeTransport(matrix_response())
        tool = make_tool(transport=transport, max_calls=1)
        with self.assertRaises(ValidationError):
            tool.call({"origins": [], "destinations": ["x"]})
        self.assertEqual(transport.calls, [])
        tool.call(GOOD_ARGS)  # budget still available


class Request(unittest.TestCase):
    def test_url_headers_and_body_for_drive(self):
        transport = FakeTransport(matrix_response())
        make_tool(transport=transport).call(GOOD_ARGS)
        url, headers, body = transport.calls[0]
        self.assertEqual(url, core.ROUTES_URL)
        self.assertEqual(headers["X-Goog-Api-Key"], KEY)
        self.assertEqual(headers["X-Goog-FieldMask"], core.FIELD_MASK)
        self.assertEqual(headers["Content-Type"], "application/json")
        self.assertEqual(body["travelMode"], "DRIVE")
        self.assertEqual(body["routingPreference"], "TRAFFIC_UNAWARE")
        self.assertNotIn("departureTime", body)
        self.assertEqual(len(body["origins"]), 1)
        self.assertEqual(len(body["destinations"]), 2)
        self.assertNotIn(KEY, json.dumps(body))

    def test_drive_with_depart_at_is_traffic_aware(self):
        transport = FakeTransport(matrix_response())
        result = make_tool(transport=transport).call(dict(GOOD_ARGS, depart_at="2026-11-20T09:00:00-08:00"))
        body = transport.calls[0][2]
        self.assertEqual(body["routingPreference"], "TRAFFIC_AWARE")
        self.assertEqual(body["departureTime"], "2026-11-20T17:00:00Z")
        self.assertEqual(result["traffic_model"], "TRAFFIC_AWARE")
        self.assertEqual(result["depart_at"], "2026-11-20T17:00:00Z")

    def test_walk_has_no_routing_preference(self):
        transport = FakeTransport(matrix_response())
        result = make_tool(transport=transport).call(dict(GOOD_ARGS, mode="WALK"))
        self.assertNotIn("routingPreference", transport.calls[0][2])
        self.assertIsNone(result["traffic_model"])


class Result(unittest.TestCase):
    def test_provenance_and_elements(self):
        r = make_tool().call(GOOD_ARGS)
        self.assertEqual(r["source"], "Google Routes API")
        self.assertEqual(r["retrieved_at"], "2026-11-14T12:00:00Z")
        self.assertEqual(r["mode"], "DRIVE")
        self.assertEqual(r["origins"], GOOD_ARGS["origins"])
        self.assertEqual(r["destinations"], GOOD_ARGS["destinations"])
        self.assertIn("Estimates", r["note"])
        ok, missing = r["elements"]
        self.assertEqual((ok["origin_index"], ok["destination_index"]), (0, 0))
        self.assertEqual(ok["duration_seconds"], 1380)
        self.assertEqual(ok["distance_meters"], 18400)
        self.assertEqual(ok["status"], "OK")
        self.assertEqual(ok["summary"], "Origin 0 to destination 0: 23 min, 18.4 km (DRIVE)")
        self.assertEqual(missing["status"], "ROUTE_NOT_FOUND")
        self.assertIsNone(missing["duration_seconds"])
        self.assertIn("no route found", missing["summary"])
        json.dumps(r)  # must be JSON-serializable

    def test_elements_sorted_and_error_status_mapped(self):
        raw = [
            {"originIndex": 0, "destinationIndex": 1, "status": {"code": 3, "message": "bad"}},
            {"originIndex": 0, "destinationIndex": 0, "status": {}, "duration": "60s", "distanceMeters": 500,
             "condition": "ROUTE_EXISTS"},
        ]
        r = make_tool(transport=FakeTransport(raw)).call(GOOD_ARGS)
        self.assertEqual([e["destination_index"] for e in r["elements"]], [0, 1])
        self.assertEqual(r["elements"][1]["status"], "ERROR_3")

    def test_unexpected_response_shape_is_an_upstream_error(self):
        for bad in [{"error": {"code": 400}}, "nope", None]:
            with self.assertRaises(UpstreamError):
                make_tool(transport=FakeTransport(bad)).call(GOOD_ARGS)


class KeyAndBudget(unittest.TestCase):
    def test_missing_key_is_a_config_error(self):
        tool = DriveTimesTool(api_key=None, transport=FakeTransport(matrix_response()), clock=lambda: NOW)
        saved = core.os.environ.pop(core.KEY_ENV, None)
        try:
            with self.assertRaises(ConfigError):
                tool.call(GOOD_ARGS)
        finally:
            if saved is not None:
                core.os.environ[core.KEY_ENV] = saved

    def test_key_is_redacted_from_upstream_errors(self):
        transport = FakeTransport(error=UpstreamError("HTTP 403 for key " + KEY))
        with self.assertRaises(UpstreamError) as ctx:
            make_tool(transport=transport).call(GOOD_ARGS)
        self.assertNotIn(KEY, str(ctx.exception))
        self.assertIn("[redacted]", str(ctx.exception))

    def test_call_budget(self):
        tool = make_tool(max_calls=2)
        tool.call(GOOD_ARGS)
        tool.call(GOOD_ARGS)
        with self.assertRaises(BudgetExceeded):
            tool.call(GOOD_ARGS)


class Transport(unittest.TestCase):
    def test_posts_json_and_parses_response(self):
        seen = {}

        class Resp:
            def __enter__(self):
                return self

            def __exit__(self, *a):
                return False

            def read(self):
                return b'[{"originIndex": 0}]'

        def opener(req, timeout):
            seen["url"], seen["data"], seen["headers"], seen["timeout"] = req.full_url, req.data, dict(req.header_items()), timeout
            return Resp()

        out = UrllibTransport(opener=opener, timeout=7).post(
            "https://x.example/p", {"X-Goog-Api-Key": "SECRETKEY"}, {"a": 1})
        self.assertEqual(out, [{"originIndex": 0}])
        self.assertEqual(json.loads(seen["data"]), {"a": 1})
        self.assertEqual(seen["timeout"], 7)
        self.assertNotIn("SECRETKEY", seen["url"])
        self.assertEqual(seen["headers"]["X-goog-api-key"], "SECRETKEY")

    def test_http_error_becomes_upstream_error(self):
        def opener(req, timeout):
            raise urllib.error.HTTPError(req.full_url, 403, "Forbidden", {}, io.BytesIO(b'{"error":"denied"}'))

        with self.assertRaises(UpstreamError) as ctx:
            UrllibTransport(opener=opener).post("https://x.example/p", {}, {})
        self.assertIn("403", str(ctx.exception))

    def test_network_error_becomes_upstream_error(self):
        def opener(req, timeout):
            raise urllib.error.URLError("no route to host")

        with self.assertRaises(UpstreamError):
            UrllibTransport(opener=opener).post("https://x.example/p", {}, {})


if __name__ == "__main__":
    unittest.main()
```

- [ ] **Step 3: Run the tests to verify they fail**

Run: `cd /Users/thejaredchapman/coding_stuff/developer_improvements/ai-ready-reps/reference-implementation/drive-times && python3 -m unittest discover -s tests -t . -v`
Expected: FAIL with `ModuleNotFoundError: No module named 'drive_times'` (or `ImportError` on `drive_times.core`).

- [ ] **Step 4: Write `drive_times/core.py`**

```python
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
    m = re.fullmatch(r"(\d+(?:\.\d+)?)s", text or "")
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
        key = self._api_key or (os.environ.get(KEY_ENV) or "").strip()
        if not key:
            raise ConfigError("set %s, or pass api_key (see drive_times/keys.py for Secrets Manager)" % KEY_ENV)
        return key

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
        try:
            raw = self._transport.post(ROUTES_URL, headers, body)
        except ToolError as e:
            raise type(e)(str(e).replace(key, "[redacted]"))
        return self._result(raw, arguments, mode, depart, traffic, now)

    @staticmethod
    def _result(raw, arguments, mode, depart, traffic, now):
        if not isinstance(raw, list):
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
```

- [ ] **Step 5: Write `drive_times/__init__.py`**

```python
from .core import (BudgetExceeded, ConfigError, DriveTimesTool, ToolError, UpstreamError,
                   UrllibTransport, ValidationError)

__all__ = ["BudgetExceeded", "ConfigError", "DriveTimesTool", "ToolError", "UpstreamError",
           "UrllibTransport", "ValidationError"]
```

- [ ] **Step 6: Run the tests to verify they pass**

Run: `cd /Users/thejaredchapman/coding_stuff/developer_improvements/ai-ready-reps/reference-implementation/drive-times && python3 -m unittest discover -s tests -t . -v`
Expected: all tests in `test_core.py` PASS (about 20 tests), no network access.

- [ ] **Step 7: Commit**

```bash
cd /Users/thejaredchapman/coding_stuff/developer_improvements/ai-ready-reps
git add reference-implementation/drive-times
git commit -m "Add drive_times core: Routes API tool, validation, provenance, budget

Co-Authored-By: Claude Sonnet 5.5 <noreply@anthropic.com>"
```

---

### Task 3: Key loading (environment and AWS Secrets Manager)

**Files:**
- Create: `reference-implementation/drive-times/drive_times/keys.py`
- Test: `reference-implementation/drive-times/tests/test_keys.py`

**Interfaces:**
- Consumes: `drive_times.core.ConfigError`, `drive_times.core.KEY_ENV`
- Produces: `from_env(environ=None) -> str` (raises `ConfigError` when unset or blank); `from_secrets_manager(secret_id, client=None) -> str` (accepts a plain-string secret or a JSON secret with the key `GOOGLE_MAPS_API_KEY`; imports `boto3` only when no `client` is passed)

- [ ] **Step 1: Write the failing tests**

Create `tests/test_keys.py`:

```python
import json
import unittest

from drive_times import keys
from drive_times.core import ConfigError, KEY_ENV


class FakeSecrets:
    def __init__(self, secret):
        self.secret = secret
        self.asked = []

    def get_secret_value(self, SecretId):
        self.asked.append(SecretId)
        return {"SecretString": self.secret}


class FromEnv(unittest.TestCase):
    def test_reads_and_strips(self):
        self.assertEqual(keys.from_env({KEY_ENV: "  abc123  "}), "abc123")

    def test_missing_or_blank_is_a_config_error(self):
        for env in [{}, {KEY_ENV: ""}, {KEY_ENV: "   "}]:
            with self.assertRaises(ConfigError):
                keys.from_env(env)


class FromSecretsManager(unittest.TestCase):
    def test_plain_string_secret(self):
        client = FakeSecrets("abc123\n")
        self.assertEqual(keys.from_secrets_manager("drive/key", client=client), "abc123")
        self.assertEqual(client.asked, ["drive/key"])

    def test_json_secret_with_named_field(self):
        client = FakeSecrets(json.dumps({KEY_ENV: "abc123", "other": "x"}))
        self.assertEqual(keys.from_secrets_manager("drive/key", client=client), "abc123")

    def test_json_secret_without_the_field_is_a_config_error_and_does_not_echo_contents(self):
        client = FakeSecrets(json.dumps({"other": "s3cr3t-value"}))
        with self.assertRaises(ConfigError) as ctx:
            keys.from_secrets_manager("drive/key", client=client)
        self.assertNotIn("s3cr3t-value", str(ctx.exception))


if __name__ == "__main__":
    unittest.main()
```

- [ ] **Step 2: Run the tests to verify they fail**

Run: `cd /Users/thejaredchapman/coding_stuff/developer_improvements/ai-ready-reps/reference-implementation/drive-times && python3 -m unittest tests.test_keys -v`
Expected: FAIL with `ImportError: cannot import name 'keys'`.

- [ ] **Step 3: Write `drive_times/keys.py`**

```python
"""Load the Google Maps key on the tool side. The key is never given to the model."""
import json
import os

from .core import KEY_ENV, ConfigError


def from_env(environ=None):
    source = os.environ if environ is None else environ
    key = (source.get(KEY_ENV) or "").strip()
    if not key:
        raise ConfigError("set %s, or load the key from AWS Secrets Manager" % KEY_ENV)
    return key


def from_secrets_manager(secret_id, client=None):
    """Read the key from AWS Secrets Manager. The secret can be the bare key or JSON with a GOOGLE_MAPS_API_KEY field."""
    if client is None:
        import boto3  # imported only here, so the rest of the package needs no AWS SDK
        client = boto3.client("secretsmanager")
    value = client.get_secret_value(SecretId=secret_id)["SecretString"]
    try:
        data = json.loads(value)
    except ValueError:
        return value.strip()
    if isinstance(data, dict):
        key = data.get(KEY_ENV)
        if not key:
            raise ConfigError("the secret has no %s field" % KEY_ENV)
        return str(key).strip()
    return value.strip()
```

- [ ] **Step 4: Run all tests to verify they pass**

Run: `cd /Users/thejaredchapman/coding_stuff/developer_improvements/ai-ready-reps/reference-implementation/drive-times && python3 -m unittest discover -s tests -t . -v`
Expected: all `test_core` and `test_keys` tests PASS.

- [ ] **Step 5: Commit**

```bash
cd /Users/thejaredchapman/coding_stuff/developer_improvements/ai-ready-reps
git add reference-implementation/drive-times
git commit -m "Add key loading from environment and AWS Secrets Manager

Co-Authored-By: Claude Sonnet 5.5 <noreply@anthropic.com>"
```

---

### Task 4: Shared adapter helpers and the Amazon Bedrock adapter

**Files:**
- Create: `reference-implementation/drive-times/drive_times/adapters/__init__.py` (empty)
- Create: `reference-implementation/drive-times/drive_times/adapters/common.py`
- Create: `reference-implementation/drive-times/drive_times/adapters/bedrock.py`
- Test: `reference-implementation/drive-times/tests/test_bedrock.py`

**Interfaces:**
- Consumes: `DriveTimesTool` (`NAME`, `DESCRIPTION`, `INPUT_SCHEMA`, `call`), `ToolError`; `tests.fakes.make_tool`, `GOOD_ARGS`.
- Produces:
  - `adapters.common`: `MAX_TURNS = 6`; `SYSTEM_PROMPT` (str); `class TurnLimitError(Exception)`; `run_tool_call(tool, name, arguments) -> (payload_dict, is_error_bool)` (never raises for model mistakes: unknown tool name, a JSON-string `arguments` that does not parse, non-object arguments, or any `ToolError` all become an error payload `{"error": "..."}`); `to_text(payload) -> str` (compact JSON).
  - `adapters.bedrock`: `tool_config(tool) -> dict`; `run(tool, client, model_id, user_text, system=SYSTEM_PROMPT, max_turns=MAX_TURNS) -> str`, where `client` is a `boto3` `bedrock-runtime` client (anything with `.converse(**kwargs)`).

- [ ] **Step 1: Write the failing tests**

Create `tests/test_bedrock.py`:

```python
import copy
import json
import unittest

from drive_times.adapters import bedrock
from drive_times.adapters.common import MAX_TURNS, SYSTEM_PROMPT, TurnLimitError
from tests.fakes import GOOD_ARGS, make_tool


class ScriptedBedrock:
    """Returns scripted replies in order and keeps a deep copy of every request."""

    def __init__(self, replies):
        self.replies = list(replies)
        self.requests = []

    def converse(self, **kwargs):
        self.requests.append(copy.deepcopy(kwargs))
        return self.replies.pop(0)


def tool_use(tool_use_id, args, name="drive_times"):
    return {"stopReason": "tool_use", "output": {"message": {"role": "assistant", "content": [
        {"toolUse": {"toolUseId": tool_use_id, "name": name, "input": args}}]}}}


def final(text):
    return {"stopReason": "end_turn", "output": {"message": {"role": "assistant", "content": [{"text": text}]}}}


def tool_result_of(request):
    last = request["messages"][-1]
    assert last["role"] == "user"
    return last["content"][0]["toolResult"]


class ToolConfig(unittest.TestCase):
    def test_shape_matches_the_converse_api(self):
        tool = make_tool()
        spec = bedrock.tool_config(tool)["tools"][0]["toolSpec"]
        self.assertEqual(spec["name"], "drive_times")
        self.assertEqual(spec["description"], tool.DESCRIPTION)
        self.assertEqual(spec["inputSchema"], {"json": tool.INPUT_SCHEMA})


class Loop(unittest.TestCase):
    def test_tool_round_trip_returns_the_final_text(self):
        client = ScriptedBedrock([tool_use("t1", GOOD_ARGS), final("About 23 minutes.")])
        out = bedrock.run(make_tool(), client, "any.model-id", "How far is Cupertino?")
        self.assertEqual(out, "About 23 minutes.")
        first, second = client.requests
        self.assertEqual(first["modelId"], "any.model-id")
        self.assertEqual(first["messages"][0], {"role": "user", "content": [{"text": "How far is Cupertino?"}]})
        self.assertIn("toolConfig", first)
        self.assertEqual(first["system"], [{"text": SYSTEM_PROMPT}])
        result = tool_result_of(second)
        self.assertEqual(result["toolUseId"], "t1")
        self.assertEqual(result["status"], "success")
        payload = json.loads(result["content"][0]["text"])
        self.assertEqual(payload["source"], "Google Routes API")
        self.assertEqual(payload["elements"][0]["status"], "OK")

    def test_assistant_message_is_kept_in_history(self):
        client = ScriptedBedrock([tool_use("t1", GOOD_ARGS), final("ok")])
        bedrock.run(make_tool(), client, "m", "q")
        roles = [m["role"] for m in client.requests[1]["messages"]]
        self.assertEqual(roles, ["user", "assistant", "user"])

    def test_unknown_tool_name_is_reported_as_an_error_result(self):
        client = ScriptedBedrock([tool_use("t1", {}, name="delete_everything"), final("sorry")])
        bedrock.run(make_tool(), client, "m", "q")
        result = tool_result_of(client.requests[1])
        self.assertEqual(result["status"], "error")
        self.assertIn("unknown tool", json.loads(result["content"][0]["text"])["error"])

    def test_invalid_arguments_become_an_error_the_model_can_recover_from(self):
        client = ScriptedBedrock([tool_use("t1", {"origins": [], "destinations": ["x"]}),
                                  tool_use("t2", GOOD_ARGS), final("fixed")])
        out = bedrock.run(make_tool(), client, "m", "q")
        self.assertEqual(out, "fixed")
        self.assertEqual(tool_result_of(client.requests[1])["status"], "error")
        self.assertEqual(tool_result_of(client.requests[2])["status"], "success")

    def test_budget_exhaustion_is_an_error_result_not_a_crash(self):
        client = ScriptedBedrock([tool_use("t1", GOOD_ARGS), tool_use("t2", GOOD_ARGS), final("done")])
        bedrock.run(make_tool(max_calls=1), client, "m", "q")
        self.assertEqual(tool_result_of(client.requests[2])["status"], "error")

    def test_turn_limit(self):
        client = ScriptedBedrock([tool_use("t%d" % i, GOOD_ARGS) for i in range(10)])
        with self.assertRaises(TurnLimitError):
            bedrock.run(make_tool(max_calls=20), client, "m", "q", max_turns=3)
        self.assertEqual(len(client.requests), 3)

    def test_default_turn_limit_is_small(self):
        self.assertLessEqual(MAX_TURNS, 8)


if __name__ == "__main__":
    unittest.main()
```

- [ ] **Step 2: Run the tests to verify they fail**

Run: `cd /Users/thejaredchapman/coding_stuff/developer_improvements/ai-ready-reps/reference-implementation/drive-times && python3 -m unittest tests.test_bedrock -v`
Expected: FAIL with `ModuleNotFoundError: No module named 'drive_times.adapters'`.

- [ ] **Step 3: Write `adapters/__init__.py` (empty) and `adapters/common.py`**

```python
"""Pieces every provider adapter shares, so each adapter stays a thin format converter."""
import json

from ..core import ToolError

MAX_TURNS = 6

SYSTEM_PROMPT = (
    "You help a sales rep plan travel. When you need a drive time or distance, call the "
    "drive_times tool instead of guessing. Use business addresses only, never a person's home. "
    "Report the numbers with their source and retrieval time, say they are estimates that traffic "
    "can change, and tell the rep to confirm tight appointment windows in a mapping app. "
    "If the tool returns an error, explain it plainly and do not invent numbers."
)


class TurnLimitError(Exception):
    """The model kept calling tools past the turn limit. Stop rather than loop."""


def run_tool_call(tool, name, arguments):
    """Run one model-requested tool call. Returns (payload, is_error). Never raises for a model mistake."""
    if name != tool.NAME:
        return {"error": "unknown tool: %s" % name}, True
    if isinstance(arguments, str):
        try:
            arguments = json.loads(arguments) if arguments.strip() else {}
        except ValueError:
            return {"error": "tool arguments were not valid JSON"}, True
    try:
        return tool.call(arguments), False
    except ToolError as e:
        return {"error": str(e)}, True


def to_text(payload):
    return json.dumps(payload, ensure_ascii=False, separators=(",", ":"))
```

- [ ] **Step 4: Write `adapters/bedrock.py`**

```python
"""Amazon Bedrock adapter, using the Converse API.

Converse gives every Bedrock model one request shape, so this loop works with any model that
supports tool use through Converse. Not every model does: check AWS's model feature matrix
(linked in the README) before choosing one.

The loop: send the question and the tool definition; while the model stops with
stopReason "tool_use", run each requested tool and send back a toolResult with the same
toolUseId; when it stops for any other reason, return its text.

The result is sent as JSON text inside a {"text": ...} block. That works for every model;
a {"json": ...} block is not accepted by all of them.

Pass a boto3 client: boto3.client("bedrock-runtime", region_name="us-east-1"). This module
never imports boto3.
"""
from .common import MAX_TURNS, SYSTEM_PROMPT, TurnLimitError, run_tool_call, to_text


def tool_config(tool):
    return {"tools": [{"toolSpec": {
        "name": tool.NAME,
        "description": tool.DESCRIPTION,
        "inputSchema": {"json": tool.INPUT_SCHEMA},
    }}]}


def run(tool, client, model_id, user_text, system=SYSTEM_PROMPT, max_turns=MAX_TURNS):
    messages = [{"role": "user", "content": [{"text": user_text}]}]
    for _ in range(max_turns):
        response = client.converse(modelId=model_id, messages=messages,
                                   system=[{"text": system}], toolConfig=tool_config(tool))
        message = response["output"]["message"]
        messages.append(message)
        if response.get("stopReason") != "tool_use":
            return "".join(block["text"] for block in message["content"] if "text" in block)
        results = []
        for block in message["content"]:
            if "toolUse" not in block:
                continue
            use = block["toolUse"]
            payload, is_error = run_tool_call(tool, use["name"], use.get("input"))
            results.append({"toolResult": {
                "toolUseId": use["toolUseId"],
                "content": [{"text": to_text(payload)}],
                "status": "error" if is_error else "success",
            }})
        messages.append({"role": "user", "content": results})
    raise TurnLimitError("the model was still calling tools after %d turns" % max_turns)
```

- [ ] **Step 5: Run all tests to verify they pass**

Run: `cd /Users/thejaredchapman/coding_stuff/developer_improvements/ai-ready-reps/reference-implementation/drive-times && python3 -m unittest discover -s tests -t . -v`
Expected: all tests PASS, including the 7 in `test_bedrock.py`.

- [ ] **Step 6: Commit**

```bash
cd /Users/thejaredchapman/coding_stuff/developer_improvements/ai-ready-reps
git add reference-implementation/drive-times
git commit -m "Add shared adapter helpers and the Amazon Bedrock Converse adapter

Co-Authored-By: Claude Sonnet 5.5 <noreply@anthropic.com>"
```

---

### Task 5: Claude, OpenAI and Gemini adapters

**Files:**
- Create: `reference-implementation/drive-times/drive_times/adapters/claude.py`
- Create: `reference-implementation/drive-times/drive_times/adapters/openai.py`
- Create: `reference-implementation/drive-times/drive_times/adapters/gemini.py`
- Test: `reference-implementation/drive-times/tests/test_adapters.py`

**Interfaces:**
- Consumes: from Task 4, `adapters.common.MAX_TURNS`, `SYSTEM_PROMPT`, `TurnLimitError`, `run_tool_call(tool, name, arguments) -> (payload, is_error)`, `to_text(payload)`; from Task 2, `tests.fakes.make_tool`, `GOOD_ARGS`.
- Produces: in each module, `run(tool, client, model, user_text, system=SYSTEM_PROMPT, max_turns=MAX_TURNS) -> str`, plus the converter: `claude.tool_definition(tool)`, `openai.tool_definition(tool)`, `gemini.declaration(tool)`. `client` is the provider's SDK client (`anthropic.Anthropic()`, `openai.OpenAI()`, `google.genai.Client()`); the module never imports the SDK.

- [ ] **Step 1: Write the failing tests**

Create `tests/test_adapters.py`:

```python
import copy
import json
import unittest
from types import SimpleNamespace as NS

from drive_times.adapters import claude, gemini, openai
from drive_times.adapters.common import TurnLimitError
from tests.fakes import GOOD_ARGS, make_tool


class Scripted:
    """Base for fakes: returns scripted replies in order, keeps deep copies of every request."""

    def __init__(self, replies):
        self.replies = list(replies)
        self.requests = []

    def _next(self, kwargs):
        self.requests.append(copy.deepcopy(kwargs))
        return self.replies.pop(0)


# ---------- Claude (Anthropic Messages API) ----------

class FakeClaude(Scripted):
    def __init__(self, replies):
        super().__init__(replies)
        self.messages = NS(create=lambda **kw: self._next(kw))


def claude_tool_use(tool_id, args, name="drive_times"):
    return NS(stop_reason="tool_use", content=[NS(type="tool_use", id=tool_id, name=name, input=args)])


def claude_final(text):
    return NS(stop_reason="end_turn", content=[NS(type="text", text=text)])


class ClaudeAdapter(unittest.TestCase):
    def test_definition_shape(self):
        tool = make_tool()
        self.assertEqual(claude.tool_definition(tool),
                         {"name": "drive_times", "description": tool.DESCRIPTION, "input_schema": tool.INPUT_SCHEMA})

    def test_round_trip(self):
        client = FakeClaude([claude_tool_use("u1", GOOD_ARGS), claude_final("About 23 minutes.")])
        self.assertEqual(claude.run(make_tool(), client, "claude-test", "q"), "About 23 minutes.")
        first, second = client.requests
        self.assertEqual(first["model"], "claude-test")
        self.assertEqual(first["tools"][0]["name"], "drive_times")
        block = second["messages"][-1]["content"][0]
        self.assertEqual((block["type"], block["tool_use_id"], block["is_error"]), ("tool_result", "u1", False))
        self.assertEqual(json.loads(block["content"])["source"], "Google Routes API")

    def test_error_result_is_flagged(self):
        client = FakeClaude([claude_tool_use("u1", {}, name="nope"), claude_final("sorry")])
        claude.run(make_tool(), client, "m", "q")
        block = client.requests[1]["messages"][-1]["content"][0]
        self.assertTrue(block["is_error"])

    def test_turn_limit(self):
        client = FakeClaude([claude_tool_use("u%d" % i, GOOD_ARGS) for i in range(10)])
        with self.assertRaises(TurnLimitError):
            claude.run(make_tool(max_calls=20), client, "m", "q", max_turns=2)


# ---------- OpenAI (Chat Completions) ----------

class FakeOpenAI(Scripted):
    def __init__(self, replies):
        super().__init__(replies)
        self.chat = NS(completions=NS(create=lambda **kw: self._next(kw)))


def openai_tool_call(call_id, args, name="drive_times", raw=None):
    arguments = raw if raw is not None else json.dumps(args)
    message = NS(content=None, tool_calls=[NS(id=call_id, function=NS(name=name, arguments=arguments))])
    return NS(choices=[NS(finish_reason="tool_calls", message=message)])


def openai_final(text):
    return NS(choices=[NS(finish_reason="stop", message=NS(content=text, tool_calls=None))])


class OpenAIAdapter(unittest.TestCase):
    def test_definition_shape(self):
        tool = make_tool()
        self.assertEqual(openai.tool_definition(tool), {"type": "function", "function": {
            "name": "drive_times", "description": tool.DESCRIPTION, "parameters": tool.INPUT_SCHEMA}})

    def test_round_trip(self):
        client = FakeOpenAI([openai_tool_call("c1", GOOD_ARGS), openai_final("About 23 minutes.")])
        self.assertEqual(openai.run(make_tool(), client, "gpt-test", "q"), "About 23 minutes.")
        second = client.requests[1]["messages"]
        self.assertEqual(second[0]["role"], "system")
        assistant = [m for m in second if m["role"] == "assistant"][0]
        self.assertEqual(assistant["tool_calls"][0]["id"], "c1")
        self.assertEqual(assistant["tool_calls"][0]["function"]["name"], "drive_times")
        tool_msg = second[-1]
        self.assertEqual((tool_msg["role"], tool_msg["tool_call_id"]), ("tool", "c1"))
        self.assertEqual(json.loads(tool_msg["content"])["elements"][0]["status"], "OK")

    def test_malformed_json_arguments_become_an_error_message(self):
        client = FakeOpenAI([openai_tool_call("c1", None, raw="{not json"), openai_final("sorry")])
        openai.run(make_tool(), client, "m", "q")
        content = json.loads(client.requests[1]["messages"][-1]["content"])
        self.assertIn("not valid JSON", content["error"])

    def test_turn_limit(self):
        client = FakeOpenAI([openai_tool_call("c%d" % i, GOOD_ARGS) for i in range(10)])
        with self.assertRaises(TurnLimitError):
            openai.run(make_tool(max_calls=20), client, "m", "q", max_turns=2)


# ---------- Gemini (google-genai) ----------

class FakeGemini(Scripted):
    def __init__(self, replies):
        super().__init__(replies)
        self.models = NS(generate_content=lambda **kw: self._next(kw))


def gemini_call(args, name="drive_times"):
    part = NS(function_call=NS(name=name, args=args), text=None)
    return NS(candidates=[NS(content=NS(role="model", parts=[part]))])


def gemini_final(text):
    return NS(candidates=[NS(content=NS(role="model", parts=[NS(function_call=None, text=text)]))])


class GeminiAdapter(unittest.TestCase):
    def test_declaration_shape(self):
        tool = make_tool()
        self.assertEqual(gemini.declaration(tool),
                         {"name": "drive_times", "description": tool.DESCRIPTION, "parameters": tool.INPUT_SCHEMA})

    def test_round_trip(self):
        client = FakeGemini([gemini_call(GOOD_ARGS), gemini_final("About 23 minutes.")])
        self.assertEqual(gemini.run(make_tool(), client, "gemini-test", "q"), "About 23 minutes.")
        first, second = client.requests
        self.assertEqual(first["model"], "gemini-test")
        self.assertEqual(first["config"]["tools"][0]["function_declarations"][0]["name"], "drive_times")
        self.assertTrue(first["config"]["automatic_function_calling"]["disable"])
        part = second["contents"][-1]["parts"][0]["function_response"]
        self.assertEqual(part["name"], "drive_times")
        self.assertEqual(part["response"]["source"], "Google Routes API")

    def test_error_result_uses_an_error_key(self):
        client = FakeGemini([gemini_call({}, name="nope"), gemini_final("sorry")])
        gemini.run(make_tool(), client, "m", "q")
        part = client.requests[1]["contents"][-1]["parts"][0]["function_response"]
        self.assertIn("unknown tool", part["response"]["error"])

    def test_turn_limit(self):
        client = FakeGemini([gemini_call(GOOD_ARGS) for _ in range(10)])
        with self.assertRaises(TurnLimitError):
            gemini.run(make_tool(max_calls=20), client, "m", "q", max_turns=2)


if __name__ == "__main__":
    unittest.main()
```

- [ ] **Step 2: Run the tests to verify they fail**

Run: `cd /Users/thejaredchapman/coding_stuff/developer_improvements/ai-ready-reps/reference-implementation/drive-times && python3 -m unittest tests.test_adapters -v`
Expected: FAIL with `ImportError: cannot import name 'claude'` (the modules do not exist yet).

- [ ] **Step 3: Write `adapters/claude.py`**

```python
"""Claude adapter, using the Anthropic Messages API (anthropic.Anthropic()).

The loop: send the question and the tool; while stop_reason is "tool_use", run each tool_use
block and reply with a tool_result block carrying the same tool_use_id; otherwise return the text.
This module never imports the anthropic SDK; pass the client in.
"""
from .common import MAX_TURNS, SYSTEM_PROMPT, TurnLimitError, run_tool_call, to_text


def tool_definition(tool):
    return {"name": tool.NAME, "description": tool.DESCRIPTION, "input_schema": tool.INPUT_SCHEMA}


def run(tool, client, model, user_text, system=SYSTEM_PROMPT, max_turns=MAX_TURNS, max_tokens=1024):
    messages = [{"role": "user", "content": user_text}]
    for _ in range(max_turns):
        response = client.messages.create(model=model, max_tokens=max_tokens, system=system,
                                          tools=[tool_definition(tool)], messages=messages)
        messages.append({"role": "assistant", "content": response.content})
        if response.stop_reason != "tool_use":
            return "".join(b.text for b in response.content if b.type == "text")
        results = []
        for block in response.content:
            if block.type != "tool_use":
                continue
            payload, is_error = run_tool_call(tool, block.name, block.input)
            results.append({"type": "tool_result", "tool_use_id": block.id,
                            "content": to_text(payload), "is_error": is_error})
        messages.append({"role": "user", "content": results})
    raise TurnLimitError("the model was still calling tools after %d turns" % max_turns)
```

- [ ] **Step 4: Write `adapters/openai.py`**

```python
"""OpenAI adapter, using Chat Completions function calling (openai.OpenAI()).

The loop: send the question and the tool; while finish_reason is "tool_calls", run each call
and reply with a role "tool" message carrying the same tool_call_id; otherwise return the text.
Arguments arrive as a JSON string; run_tool_call parses it and reports bad JSON as an error result.
This module never imports the openai SDK; pass the client in.
"""
from .common import MAX_TURNS, SYSTEM_PROMPT, TurnLimitError, run_tool_call, to_text


def tool_definition(tool):
    return {"type": "function", "function": {
        "name": tool.NAME, "description": tool.DESCRIPTION, "parameters": tool.INPUT_SCHEMA}}


def run(tool, client, model, user_text, system=SYSTEM_PROMPT, max_turns=MAX_TURNS):
    messages = [{"role": "system", "content": system}, {"role": "user", "content": user_text}]
    for _ in range(max_turns):
        response = client.chat.completions.create(model=model, messages=messages,
                                                  tools=[tool_definition(tool)])
        choice = response.choices[0]
        message = choice.message
        if choice.finish_reason != "tool_calls" or not message.tool_calls:
            return message.content or ""
        messages.append({"role": "assistant", "content": message.content, "tool_calls": [
            {"id": c.id, "type": "function",
             "function": {"name": c.function.name, "arguments": c.function.arguments}}
            for c in message.tool_calls]})
        for call in message.tool_calls:
            payload, _ = run_tool_call(tool, call.function.name, call.function.arguments)
            messages.append({"role": "tool", "tool_call_id": call.id, "content": to_text(payload)})
    raise TurnLimitError("the model was still calling tools after %d turns" % max_turns)
```

- [ ] **Step 5: Write `adapters/gemini.py`**

```python
"""Gemini adapter, using the google-genai SDK (google.genai.Client()).

Automatic function calling is switched off so this loop, not the SDK, runs the tool. That keeps
the guardrails, the call budget and the error handling in one place. The config is passed as a
plain dict, which the SDK accepts, so this module never imports google-genai.

The tool schema avoids features Gemini's schema subset rejects (no additionalProperties, oneOf or $ref).
"""
from .common import MAX_TURNS, SYSTEM_PROMPT, TurnLimitError, run_tool_call


def declaration(tool):
    return {"name": tool.NAME, "description": tool.DESCRIPTION, "parameters": tool.INPUT_SCHEMA}


def run(tool, client, model, user_text, system=SYSTEM_PROMPT, max_turns=MAX_TURNS):
    config = {
        "system_instruction": system,
        "tools": [{"function_declarations": [declaration(tool)]}],
        "automatic_function_calling": {"disable": True},
    }
    contents = [{"role": "user", "parts": [{"text": user_text}]}]
    for _ in range(max_turns):
        response = client.models.generate_content(model=model, contents=contents, config=config)
        content = response.candidates[0].content
        contents.append(content)
        calls = [p.function_call for p in content.parts if getattr(p, "function_call", None)]
        if not calls:
            return "".join(p.text for p in content.parts if getattr(p, "text", None))
        parts = []
        for call in calls:
            payload, _ = run_tool_call(tool, call.name, dict(call.args or {}))
            parts.append({"function_response": {"name": call.name, "response": payload}})
        contents.append({"role": "user", "parts": parts})
    raise TurnLimitError("the model was still calling tools after %d turns" % max_turns)
```

- [ ] **Step 6: Run all tests to verify they pass**

Run: `cd /Users/thejaredchapman/coding_stuff/developer_improvements/ai-ready-reps/reference-implementation/drive-times && python3 -m unittest discover -s tests -t . -v`
Expected: all tests PASS (core, keys, Bedrock, and the 12 adapter tests). Note the final total for use in Task 6's README.

- [ ] **Step 7: Commit**

```bash
cd /Users/thejaredchapman/coding_stuff/developer_improvements/ai-ready-reps
git add reference-implementation/drive-times
git commit -m "Add Claude, OpenAI and Gemini adapters for the drive-times tool

Co-Authored-By: Claude Sonnet 5.5 <noreply@anthropic.com>"
```

---

### Task 6: README and the live example

**Files:**
- Create: `reference-implementation/drive-times/README.md`
- Create: `reference-implementation/drive-times/examples/live_bedrock.py`

**Interfaces:**
- Consumes: `drive_times.DriveTimesTool`, `drive_times.keys.from_env`, `drive_times.keys.from_secrets_manager`, `drive_times.adapters.bedrock.run`; facts from Task 1 (the Routes API pricing statement, the AWS feature-matrix URL, the terms sentences).
- Produces: documentation only. The README's test count must equal the total printed in Task 5 Step 6.

- [ ] **Step 1: Write `examples/live_bedrock.py`**

```python
#!/usr/bin/env python3
"""Live check: ask a Bedrock model a drive-time question, with the tool wired in.

NOT part of the automated tests. It needs real credentials and costs a little:
  - AWS credentials with permission to call bedrock-runtime Converse on the chosen model
  - A Google Maps Platform key with the Routes API enabled, in GOOGLE_MAPS_API_KEY
    (or in AWS Secrets Manager: set DRIVE_TIMES_SECRET_ID)
  - pip install boto3

Usage:  python3 examples/live_bedrock.py "How long to drive from 500 Market St, San Francisco to 1 Infinite Loop, Cupertino?"
Set BEDROCK_MODEL_ID to a model that supports tool use through Converse.
"""
import os
import sys

sys.path.insert(0, os.path.join(os.path.dirname(os.path.abspath(__file__)), ".."))

from drive_times import DriveTimesTool  # noqa: E402
from drive_times import keys  # noqa: E402
from drive_times.adapters import bedrock  # noqa: E402


def main():
    model_id = os.environ.get("BEDROCK_MODEL_ID")
    secret_id = os.environ.get("DRIVE_TIMES_SECRET_ID")
    if not model_id or not (secret_id or os.environ.get(keys.KEY_ENV)):
        print("Skipped: set BEDROCK_MODEL_ID and either GOOGLE_MAPS_API_KEY or DRIVE_TIMES_SECRET_ID.")
        return 0
    import boto3  # imported here so the file can be read and skipped without the SDK

    api_key = keys.from_secrets_manager(secret_id) if secret_id else keys.from_env()
    client = boto3.client("bedrock-runtime", region_name=os.environ.get("AWS_REGION", "us-east-1"))
    question = " ".join(sys.argv[1:]) or "How long is the drive from 500 Market St, San Francisco, CA to 1 Infinite Loop, Cupertino, CA?"
    print(bedrock.run(DriveTimesTool(api_key=api_key), client, model_id, question))
    return 0


if __name__ == "__main__":
    sys.exit(main())
```

Also add `from drive_times.core import KEY_ENV` access: `keys.KEY_ENV` works because `keys.py` imports `KEY_ENV` into its namespace (Task 3 does `from .core import KEY_ENV, ConfigError`).

- [ ] **Step 2: Run the example's skip path**

Run: `cd /Users/thejaredchapman/coding_stuff/developer_improvements/ai-ready-reps/reference-implementation/drive-times && env -u BEDROCK_MODEL_ID -u GOOGLE_MAPS_API_KEY python3 examples/live_bedrock.py`
Expected: prints `Skipped: set BEDROCK_MODEL_ID and either GOOGLE_MAPS_API_KEY or DRIVE_TIMES_SECRET_ID.` and exits 0, with no network call and no boto3 import.

- [ ] **Step 3: Write `README.md`**

Write the README with these sections, in this order, using the existing `reference-implementation/account-brief/README.md` as the tone and table-style model. Replace each bracketed instruction with real content from `docs/superpowers/notes/2026-11-14-drive-times-facts.md`; the bracketed text must not appear in the final file.

````markdown
# Drive Times: give an AI model a real routing tool

The AI Ready Reps guide rates "trust AI-estimated drive times or distances without checking a map" as **red**: a model guesses, and a missed appointment costs trust. This is the developer-side fix. Instead of guessing, the model calls a tool that asks Google's routing service, and a person still confirms tight windows.

It is a teaching example, not a product. The core uses only the Python standard library. One tool is defined once and works with Amazon Bedrock, Claude, OpenAI and Gemini.

## Which Google API

Google's Distance Matrix API is labelled **legacy**. This tool uses its replacement, the **Routes API** (`computeRouteMatrix`). [State the shutdown or deprecation date from Task 1 notes, or "Google has not published a shutdown date as of <date checked>". Link the migration guide.]

## The guardrails, and where each one lives

| Guardrail | What the code does | Tests |
|---|---|---|
| **Business addresses only** | Refuses obvious home-address wording ("my home", "the customer's home address"). This is a best-effort check; your written policy is the real control | `Waypoints` |
| **Read-only** | One HTTPS POST that asks for times. Nothing is written anywhere | `Transport`, `Request` |
| **Provenance** | Every result has `source`, `retrieved_at`, `mode`, `depart_at`, `traffic_model`, and a note that it is an estimate | `Result` |
| **Caps** | Max 10 origins x 10 destinations per call; a per-run call budget (default 5) | `Validation`, `KeyAndBudget` |
| **Key stays tool-side** | The key goes in a request header, never a URL or prompt, and is redacted from errors. Load it from an environment variable or AWS Secrets Manager | `Request`, `KeyAndBudget`, `test_keys.py` |

## How it fits together

```
your code --> adapters/<provider>.py --> core.DriveTimesTool --> Routes API
                  (format + loop)         (validate, call, shape)
```

`core.py` defines the tool as plain JSON Schema. Each adapter converts that schema to its provider's format and runs that provider's tool loop. Adding a provider means adding one small file.

## Amazon Bedrock

```python
import boto3
from drive_times import DriveTimesTool, keys
from drive_times.adapters import bedrock

tool = DriveTimesTool(api_key=keys.from_secrets_manager("my/drive-times-key"))
client = boto3.client("bedrock-runtime", region_name="us-east-1")
print(bedrock.run(tool, client, "<a Converse model that supports tool use>",
                  "How long to drive from our Austin office to the Round Rock account?"))
```

What happens: `bedrock.run` calls Converse with a `toolConfig`. When the model stops with `stopReason: "tool_use"`, the loop runs your tool and sends back a `toolResult` with the same `toolUseId`, then asks again. [Add one sentence on why results are sent as JSON text in a text block, citing the Task 1 notes on `toolResult` content types.] Not every Bedrock model supports tool use through Converse. Check [AWS's model feature matrix: use the URL from Task 1 notes] before choosing one. Give the model IAM permission for `bedrock:InvokeModel` only on that model, and give the key's secret its own narrow `secretsmanager:GetSecretValue` permission.

## Other providers

Same tool, different adapter. Pass each SDK's client in; the adapters never import the SDK.

| Provider | Call | Client you pass |
|---|---|---|
| Claude | `adapters.claude.run(tool, client, model, text)` | `anthropic.Anthropic()` |
| OpenAI | `adapters.openai.run(tool, client, model, text)` | `openai.OpenAI()` |
| Gemini | `adapters.gemini.run(tool, client, model, text)` | `google.genai.Client()` |

## Cost and terms

[From Task 1 notes: which billing tier `computeRouteMatrix` is in with the field mask this tool sends, whether traffic-aware costs more, and the free allowance if stated. Say "as of <date checked>; confirm on Google's pricing page" and link it.]

[From Task 1 notes: quote the sentence(s) on caching or storing Routes content, on non-Google maps, and on sending Maps content to a third-party AI model. If the notes found nothing, write "Google's terms may restrict how you store results or display them. Read the Maps Platform terms and ask Legal before you build on this."]

## Run it

```sh
cd reference-implementation/drive-times
python3 -m unittest discover -s tests -t . -v      # <N> tests, no network, no credentials

# Live check, needs real credentials and costs a little:
BEDROCK_MODEL_ID=<model> GOOGLE_MAPS_API_KEY=<key> python3 examples/live_bedrock.py
```

## What it deliberately does not do

- It does not write to a CRM, calendar or email. It only reads times.
- It does not geocode or search for places. Pass addresses, a Place ID, or `lat,lng`.
- It does not cache results. See "Future work".
- Times are estimates. It cannot see closures that happened after Google's data.

## Future work

- **MCP server.** Wrap `core.py` as an MCP server so any MCP-capable client can use the tool without a custom adapter. It was set aside because Bedrock reaches MCP only through an extra layer, which would hide the Converse tool-use mechanics this example teaches. `core.py` needs no change for this.
- **Caching** repeated origin and destination pairs. Check the terms above first.

## License

MIT, same as the repository.
````

Replace `<N>` with the total test count from Task 5 Step 6.

- [ ] **Step 4: Check the README for leftovers**

Run: `cd /Users/thejaredchapman/coding_stuff/developer_improvements/ai-ready-reps/reference-implementation/drive-times && grep -n "<N>\|Replace\|\[From Task\|\[State the\|\[Add one\|TBD\|TODO" README.md`
Expected: no output.

- [ ] **Step 5: Commit**

```bash
cd /Users/thejaredchapman/coding_stuff/developer_improvements/ai-ready-reps
git add reference-implementation/drive-times
git commit -m "Add drive-times README and live Bedrock example

Co-Authored-By: Claude Sonnet 5.5 <noreply@anthropic.com>"
```

---

### Task 7: Site catalog: three new use cases

**Files:**
- Modify: `index.html` (the catalog array containing the `['n','Field sales','Trust AI-estimated drive times ...` row, near line 1480; other rows near it show the format)

**Interfaces:**
- Consumes: the row format `[code, category, title, note]` with `code` one of `'g'`, `'a'`, `'n'`.
- Produces: three new rows and updated counts, which Task 9 mirrors into the guide and README. Record the final totals (all, green, amber, red) in the commit message.

- [ ] **Step 1: Record the current counts**

Run:
```bash
cd /Users/thejaredchapman/coding_stuff/developer_improvements/ai-ready-reps
grep -cE "^\s*\['g'," index.html; grep -cE "^\s*\['a'," index.html; grep -cE "^\s*\['n'," index.html
grep -n "CASES.length\|cases.length\|297" index.html | head
```
Expected: green 110, amber 105, red 82 (total 297), matching the guide. If the counts differ, use the numbers you measure. The last command shows whether the page computes its totals or hard-codes them; hard-coded totals must be edited in Step 3.

- [ ] **Step 2: Add the three rows**

Insert each row next to rows of the same category and rating, following their wording style. Use exactly this text.

Amber, in the Field sales group:
```js
    ['a','Field sales','Let an AI assistant call an approved mapping tool for real drive times instead of guessing','Guardrails: IT-approved tool with its own key, business addresses only, read-only, results shown with their source and time, and a person confirms tight appointment windows in a mapping app. Developers: see the drive-times reference implementation.'],
```

Amber, in the Sales ops group:
```js
    ['a','Sales ops','Estimate territory coverage by computing drive times from each office to account locations','Guardrails: company and office addresses only, never a rep\'s or contact\'s home. Use an approved tool and key, keep the results to the aggregate, and treat the numbers as estimates.'],
```

Red, in the Field sales group:
```js
    ['n','Field sales','Send a rep\'s home address or a customer contact\'s home address to a mapping tool through an AI assistant','A home address is personal data, and the mapping vendor becomes another recipient. Instead: use office or business addresses, and get IT and Legal approval before any person-level location data leaves your systems.'],
```

- [ ] **Step 3: Update hard-coded counts, if any**

If Step 1's last command found hard-coded totals (for example "297"), change them to the new totals: 300 use cases, green 110, amber 107, red 83. Per-category counts shown anywhere (the guide lists Field sales and Sales ops counts) change in Task 9: Field sales +2 (60 to 62), Sales ops +1 (48 to 49).

- [ ] **Step 4: Verify**

Run:
```bash
cd /Users/thejaredchapman/coding_stuff/developer_improvements/ai-ready-reps
grep -cE "^\s*\['g'," index.html; grep -cE "^\s*\['a'," index.html; grep -cE "^\s*\['n'," index.html
python3 - <<'EOF'
import re
s = open('index.html', encoding='utf-8').read()
start = s.index('<script')
body = s[s.index('>', start) + 1:s.rindex('</script>')]
open('/private/tmp/claude-501/-Users-thejaredchapman-coding-stuff-developer-improvements-ai-ready-reps/c377daa7-6950-4e15-a4f6-b5301f95ddc6/scratchpad/index_script_check.js', 'w').write(body)
EOF
node --check /private/tmp/claude-501/-Users-thejaredchapman-coding-stuff-developer-improvements-ai-ready-reps/c377daa7-6950-4e15-a4f6-b5301f95ddc6/scratchpad/index_script_check.js && echo SYNTAX_OK
```
Expected: green 110, amber 107, red 83; `SYNTAX_OK`. If `index.html` has more than one `<script>` block, check each block, not just the first and last. (This one command writes a scratch file to the session scratchpad; delete it afterward with `rm /private/tmp/claude-501/-Users-thejaredchapman-coding-stuff-developer-improvements-ai-ready-reps/c377daa7-6950-4e15-a4f6-b5301f95ddc6/scratchpad/index_script_check.js`.)

- [ ] **Step 5: Look at it in a browser**

Run `python3 -m http.server 8000` from the repo root, open `http://localhost:8000`, go to the use cases tab, and filter to Field sales. Confirm the three new rows appear with the right color and that the page's total reads 300. Stop the server.

- [ ] **Step 6: Commit**

```bash
cd /Users/thejaredchapman/coding_stuff/developer_improvements/ai-ready-reps
git add index.html
git commit -m "Add three drive-time use cases (2 amber, 1 red); catalog now 300

Co-Authored-By: Claude Sonnet 5.5 <noreply@anthropic.com>"
```

---

### Task 8: Site: advanced-track worked example and Google Maps Platform vendor entry

**Files:**
- Modify: `index.html` (advanced track section starting near line 734, the card that contains the "View the code and tests" link near line 810, the `SOURCES` object near line 1812, and the `VENDORS` array near line 1836, where the `bedrock` entry at about line 1914 is the template)

**Interfaces:**
- Consumes: Task 1 notes (every fact in the vendor entry), the existing `SOURCES` key naming (`s1`, `s2`, ...), the `bedrock` entry as the structural template, the existing `CHECKED_LABEL` behavior (entries may carry their own `checked` date, as `bedrock` does).
- Produces: one new advanced-track card, one new `VENDORS` entry with id `maps`, and new `SOURCES` keys.

- [ ] **Step 1: Add the advanced-track card**

Find the last card in the advanced section (after the card holding the `account-brief` link) and note its heading number. Insert a new card after it, numbered one higher. Use this markup, matching the neighboring cards' classes and inline styles:

```html
    <div class="card">
      <h3>N. Worked example: give the model a tool instead of letting it guess</h3>
      <p class="muted" style="margin-top:8px">The basics tab rates "trust AI-estimated drive times" as red, because a model guesses. A developer can fix that by giving the model a <b>tool</b> that asks a real routing service. The model decides when to ask. Your code decides what is allowed.</p>
      <ul class="clean">
        <li><b>One tool, any provider.</b> The tool is defined once as plain JSON Schema. Small adapters convert it for Amazon Bedrock, Claude, OpenAI and Gemini, and each runs that provider's call, tool, result loop.</li>
        <li><b>The key never reaches the model.</b> It lives on the tool side (an environment variable or AWS Secrets Manager) and is sent in a header, not a prompt.</li>
        <li><b>Read-only, capped, and labelled.</b> The tool only asks for times. It limits each call to 10 origins and 10 destinations, stops after a set number of calls, and returns every answer with its source, time and a note that it is an estimate.</li>
        <li><b>Business addresses only.</b> A tool can block obvious home-address wording, but your written policy is the real control.</li>
        <li><b>Where it sits on the ladder.</b> It sends addresses to an outside service and reads back numbers. Treat it as rung 1 to 2 and have IT approve the key and the vendor terms.</li>
      </ul>
      <p class="small" style="margin-top:12px">Google's older Distance Matrix API is labelled legacy, so the example uses its replacement, the Routes API.</p>
      <div style="margin-top:12px">
        <a class="btn" href="https://github.com/thejaredchapman/ai-ready-reps/tree/main/reference-implementation/drive-times" target="_blank" rel="noopener noreferrer">View the code and tests</a>
      </div>
    </div>
```

Replace `N` with the correct number. Match the existing button markup exactly (copy the attributes from the `account-brief` link's surrounding block) if it differs from the snippet.

- [ ] **Step 2: Add new sources**

Add `SOURCES` entries after the current last one, continuing the numbering, one per Google page the notes file used (migration guide, Compute Route Matrix reference, usage and billing, terms or policies). Each is shaped like:

```js
    sNN: { pub: 'Google', t: '<exact page title from the notes>', u: '<exact URL from the notes>', how: 'direct', note: 'Google documentation. Read November 14, 2026.' },
```

Use `how: 'excerpt'` with a note that the page blocked automated access for any page the notes record as excerpt-only. Use the real date the pages were read (from the notes), not necessarily November 14.

- [ ] **Step 3: Add the vendor entry**

Append, after the `foundry` entry in `VENDORS`, an entry with the same keys as `bedrock` (`id`, `name`, `status`, `checked`, `vendorDate`, `summary`, `claims`, `watch`, `ask`):

```js
    { id: 'maps', name: 'Google Maps Platform (Routes API)', status: 'direct', checked: '<date from notes>', vendorDate: '<what the notes say about Google page dates; Google docs pages usually show a Last updated line, quote it>',
      summary: 'The Routes API gives a developer drive, walk, bike and transit times between locations. Reps normally meet it only through a tool IT or developers built. It is the service behind the drive-times reference implementation.',
      claims: [
        // One [sentence, [sourceKeys]] pair per claim. Write exactly these four, in plain English,
        // each in the form "Google states that ..." and only from the Task 1 notes:
        //   1. The Distance Matrix API is legacy, with the shutdown date or "no shutdown date published".
        //   2. The Routes API computeRouteMatrix is the replacement, and its element limits.
        //   3. The billing tier and traffic-aware pricing statement (or "Google's pricing page lists ...").
        //   4. The terms sentence on caching, non-Google maps, or sending Maps content to a third party.
        // Drop a claim only if the notes could not confirm it, and say so in the commit message.
      ],
      watch: ['Google\'s terms may restrict storing results or showing them outside a Google map. Have Legal read them before you build on this.', 'The tool sends addresses to Google. Use business addresses only and never a person\'s home address.', 'Costs scale with the number of origin and destination pairs. Keep the caps.'],
      ask: ['Who owns the Google key, and is it restricted to the Routes API and our servers?', 'What do Google\'s terms allow us to store or display?', 'Does Legal approve sending customer business addresses to Google?'] },
```

The `//` comment lines above are instructions to you and must be replaced by the four real claim arrays before committing; the committed entry contains no such comments and no empty `claims`.

- [ ] **Step 4: Verify**

Run:
```bash
cd /Users/thejaredchapman/coding_stuff/developer_improvements/ai-ready-reps
grep -n "TODO\|TBD\|<date from notes>\|Task 1 notes\|sNN" index.html
python3 - <<'EOF'
s = open('index.html', encoding='utf-8').read()
start = s.index('<script')
open('/private/tmp/claude-501/-Users-thejaredchapman-coding-stuff-developer-improvements-ai-ready-reps/c377daa7-6950-4e15-a4f6-b5301f95ddc6/scratchpad/index_script_check.js', 'w').write(s[s.index('>', start) + 1:s.rindex('</script>')])
EOF
node --check /private/tmp/claude-501/-Users-thejaredchapman-coding-stuff-developer-improvements-ai-ready-reps/c377daa7-6950-4e15-a4f6-b5301f95ddc6/scratchpad/index_script_check.js && echo SYNTAX_OK; rm /private/tmp/claude-501/-Users-thejaredchapman-coding-stuff-developer-improvements-ai-ready-reps/c377daa7-6950-4e15-a4f6-b5301f95ddc6/scratchpad/index_script_check.js
```
Expected: the grep prints nothing; `SYNTAX_OK`.

Then serve the repo (`python3 -m http.server 8000`), open the Advanced tab and confirm the new card renders with a working link. Open the Vendors tab and confirm "Google Maps Platform (Routes API)" appears, its claims show numbered sources that resolve to the right links, and the check date matches your notes. Stop the server.

- [ ] **Step 5: Commit**

```bash
cd /Users/thejaredchapman/coding_stuff/developer_improvements/ai-ready-reps
git add index.html
git commit -m "Add drive-times worked example to Advanced track and Google Maps Platform vendor entry

Co-Authored-By: Claude Sonnet 5.5 <noreply@anthropic.com>"
```

---

### Task 9: Company guide, README and spec layout

**Files:**
- Modify: `ai-ready-reps-company-guide.md` (use case catalog: Field sales near line 276 and Sales ops near line 341; the count line near line 78; the vendor notes section 12 near line 786 as the template, specifically the "Cloud AI platforms" subsection)
- Modify: `README.md` (line 15 count; the "Reference implementation and pilot" list; the project structure table)
- Modify: `docs/superpowers/specs/2026-11-14-drive-times-tool-design.md` (section 6 layout)

**Interfaces:**
- Consumes: the three rows and totals from Task 7, the vendor claims and sources from Task 8 (copy the same sentences, converted to the guide's Markdown format).
- Produces: documents consistent with the site.

- [ ] **Step 1: Mirror the catalog rows in the guide**

Open the Field sales and Sales ops tables. Match the guide's existing table columns (compare against the row at line 339 for the red rating: `| Red (not safe) | <use case> | <category> | <why> |` with the "Instead:" clause). Add the three rows from Task 7 using the same wording, converting rating text to the guide's labels (`Amber (guardrails)` or whatever the existing amber rows use; copy from a neighboring amber row). Update the headings and the count line:
- `### Field sales (60)` becomes `### Field sales (62)`
- `### Sales ops (48)` becomes `### Sales ops (49)`
- `This catalog contains **297** use cases: 110 green, 105 amber, and 82 red.` becomes `This catalog contains **300** use cases: 110 green, 107 amber, and 83 red.`

- [ ] **Step 2: Add the vendor note**

In section 12, after the "Cloud AI platforms" subsection, add `### Google Maps Platform (Routes API)` following that subsection's structure: a one-line summary, the four claims from Task 8 each ending with a bracketed number, a "Watch for" list, an "Ask your vendor" list, and a numbered Sources list in the format used elsewhere, for example `1. Google, [Title](url). Google documentation. Opened and read <date>.` Reuse the exact sentences and dates from the Task 8 vendor entry.

- [ ] **Step 3: Add the guardrails note for developers**

In the guide's section 7 ("Rules for everyone") or the nearest developer-facing place (check the headings; add to whichever already discusses agents or tools, and if none does, add one short bullet under section 7), add this bullet:

```markdown
- If a developer gives an AI model a tool that calls an outside service (a mapping API, for example), IT approves the service and the key, the key stays on the tool side and never in a prompt, the tool is read-only, and results show their source and time. See `reference-implementation/drive-times`.
```

- [ ] **Step 4: Update the repository README**

In `README.md`:
- Line 15: `297 sales use cases` becomes `300 sales use cases`.
- In the "Reference implementation and pilot" list, add after the account-brief bullet:
```markdown
- [`reference-implementation/drive-times`](./reference-implementation/drive-times/): a small working tool that lets an AI model ask Google's Routes API for real drive times instead of guessing. It is defined once and has adapters for Amazon Bedrock, Claude, OpenAI and Gemini. Business addresses only, read-only, every result labelled with its source and time. Tested offline; the core is standard library only.
```
- In the project structure table, change the `reference-implementation/` row's purpose to `The account-brief and drive-times examples and their tests`.

- [ ] **Step 5: Amend the spec layout**

In `docs/superpowers/specs/2026-11-14-drive-times-tool-design.md` section 6, add `keys.py` under `drive_times/` and `test_keys.py` under `tests/`, and add one sentence to section 2 or 1: "`keys.py` loads the Google key from the environment or AWS Secrets Manager; it imports `boto3` only when called without a client."

- [ ] **Step 6: Verify consistency**

Run:
```bash
cd /Users/thejaredchapman/coding_stuff/developer_improvements/ai-ready-reps
grep -rn "297" README.md ai-ready-reps-company-guide.md index.html
grep -n "300\|Field sales (62)\|Sales ops (49)" README.md ai-ready-reps-company-guide.md
grep -c "^| " ai-ready-reps-company-guide.md >/dev/null && echo ok
```
Expected: the first command prints nothing (no stale 297); the second shows the new numbers. Then count the rows in the guide to confirm 110, 107 and 83: use the rating label text, for example `grep -c "| Green" ai-ready-reps-company-guide.md`, adjusting the pattern to the guide's real labels, and confirm the three totals match the website's counts from Task 7.

- [ ] **Step 7: Commit**

```bash
cd /Users/thejaredchapman/coding_stuff/developer_improvements/ai-ready-reps
git add ai-ready-reps-company-guide.md README.md docs/superpowers/specs/2026-11-14-drive-times-tool-design.md
git commit -m "Mirror drive-times use cases and vendor note in the company guide and README

Co-Authored-By: Claude Sonnet 5.5 <noreply@anthropic.com>"
```

---

### Task 10: Final verification

**Files:** none modified unless a check fails.

**Interfaces:**
- Consumes: everything above.
- Produces: a clean working tree and a short verification report in the reply to the user.

- [ ] **Step 1: Run the whole test suite**

Run: `cd /Users/thejaredchapman/coding_stuff/developer_improvements/ai-ready-reps/reference-implementation/drive-times && python3 -m unittest discover -s tests -t . -v 2>&1 | tail -5`
Expected: `OK`, with the same test count the README states. Also run the existing suite to confirm nothing else broke: `cd ../account-brief && python3 -m unittest -v 2>&1 | tail -3` expecting `OK` (14 tests).

- [ ] **Step 2: Confirm the core imports no SDK**

Run: `cd /Users/thejaredchapman/coding_stuff/developer_improvements/ai-ready-reps/reference-implementation/drive-times && grep -rnE "^\s*(import|from) +(boto3|botocore|anthropic|openai|google)" drive_times/ ; grep -rn "import boto3" drive_times/`
Expected: the first command prints nothing; the second prints only the lazy import inside `from_secrets_manager` in `keys.py`.

- [ ] **Step 3: Confirm no secrets or leftovers**

Run: `cd /Users/thejaredchapman/coding_stuff/developer_improvements/ai-ready-reps && grep -rnE "AIza[0-9A-Za-z_-]{20,}|TODO|TBD" reference-implementation/drive-times README.md docs/superpowers/notes; git status --short`
Expected: no matches (the test key `TESTKEY-123456` is fine); `git status` shows a clean tree.

- [ ] **Step 4: Spec coverage check**

Open `docs/superpowers/specs/2026-11-14-drive-times-tool-design.md` and tick off each section against the repo: section 1 guardrails (tests named in the README table exist), section 2 contract (`test_core.py`), section 3 adapters (all four exist and are tested), section 4 testing (offline tests plus `examples/live_bedrock.py`), section 5 site and guide content (Tasks 7 to 9), section 6 layout, Future work (README). Fix and commit anything missing.

- [ ] **Step 5: Report**

Tell the user what was built, the test counts, what was verified at source versus left as "excerpt", any "Plan corrections" recorded in the Task 1 notes, and the things only they can do: run `examples/live_bedrock.py` with real AWS and Google credentials, and have Legal read Google's Maps Platform terms before anyone builds on the tool. Do not push or open a PR unless asked.
