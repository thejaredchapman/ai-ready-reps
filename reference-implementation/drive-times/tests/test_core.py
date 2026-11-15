import io
import json
import traceback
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

    def test_malformed_elements_are_upstream_errors(self):
        for bad in [["x"], [None], [{"originIndex": "a"}], [{"destinationIndex": True}],
                    [{"status": "bad"}], [{"distanceMeters": "far"}], [{"distanceMeters": True}],
                    [{"duration": 5}], [{"duration": None}], [{"duration": ["1s"]}]]:
            with self.assertRaises(UpstreamError, msg=repr(bad)):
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

    def test_key_is_fully_scrubbed_for_any_transport_exception(self):
        for error, expected in [(UpstreamError("HTTP 403 for key " + KEY), UpstreamError),
                                (RuntimeError("boom " + KEY), UpstreamError)]:
            with self.assertRaises(expected) as ctx:
                make_tool(transport=FakeTransport(error=error)).call(GOOD_ARGS)
            exc = ctx.exception
            self.assertNotIn(KEY, str(exc))
            self.assertIn("[redacted]", str(exc))
            self.assertIsNone(exc.__cause__)
            self.assertIsNone(exc.__context__)
            self.assertTrue(exc.__suppress_context__)
            formatted = "".join(traceback.format_exception(type(exc), exc, exc.__traceback__))
            self.assertNotIn(KEY, formatted)

    def test_caller_supplied_key_is_stripped(self):
        transport = FakeTransport(matrix_response())
        make_tool(api_key=KEY + "\n", transport=transport).call(GOOD_ARGS)
        self.assertEqual(transport.calls[0][1]["X-Goog-Api-Key"], KEY)

    def test_key_with_whitespace_or_control_characters_is_a_config_error(self):
        for bad in ["AIza SECRET123", "AIza\tSECRET123", "AIza\x01SECRET123", "AIza\x7fSECRET123", "  \n"]:
            transport = FakeTransport(matrix_response())
            with self.assertRaises(ConfigError, msg=repr(bad)) as ctx:
                make_tool(api_key=bad, transport=transport).call(GOOD_ARGS)
            self.assertNotIn("SECRET123", str(ctx.exception))
            self.assertEqual(transport.calls, [])

    def test_real_transport_error_with_repr_of_key_is_redacted(self):
        key = "AIza'SECRET\\KEY123"
        leaks = [key, repr(key)[1:-1], repr(key.encode())[2:-1], "SECRET"]

        def opener(req, timeout):
            raise ValueError("Invalid header value b'" + repr(key.encode())[2:-1] + "' and " + repr(key))

        tool = make_tool(api_key=key, transport=UrllibTransport(opener=opener))
        with self.assertRaises(UpstreamError) as ctx:
            tool.call(GOOD_ARGS)
        text = str(ctx.exception)
        for leak in leaks[:3]:
            self.assertNotIn(leak, text)
        self.assertIn("[redacted]", text)
        self.assertIsNone(ctx.exception.__cause__)
        self.assertIsNone(ctx.exception.__context__)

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
