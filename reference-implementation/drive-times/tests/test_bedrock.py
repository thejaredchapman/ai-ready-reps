import copy
import json
import unittest

from drive_times.adapters import bedrock
from drive_times.adapters.common import MAX_TURNS, SYSTEM_PROMPT, TurnLimitError, UnexpectedModelResponse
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

    def test_input_schema_is_not_mutated(self):
        tool = make_tool()
        before = copy.deepcopy(tool.INPUT_SCHEMA)
        bedrock.tool_config(tool)
        self.assertEqual(tool.INPUT_SCHEMA, before)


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
        self.assertNotIn("status", result)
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
        self.assertNotIn("status", tool_result_of(client.requests[2]))

    def test_budget_exhaustion_is_an_error_result_not_a_crash(self):
        client = ScriptedBedrock([tool_use("t1", GOOD_ARGS), tool_use("t2", GOOD_ARGS), final("done")])
        bedrock.run(make_tool(max_calls=1), client, "m", "q")
        self.assertEqual(tool_result_of(client.requests[2])["status"], "error")

    def test_error_status_false_omits_status_but_keeps_the_error_text(self):
        client = ScriptedBedrock([tool_use("t1", {}, name="delete_everything"), final("sorry")])
        bedrock.run(make_tool(), client, "m", "q", error_status=False)
        result = tool_result_of(client.requests[1])
        self.assertNotIn("status", result)
        self.assertIn("unknown tool", json.loads(result["content"][0]["text"])["error"])

    def test_tool_use_stop_without_a_tool_use_block_is_a_readable_failure(self):
        reply = {"stopReason": "tool_use", "output": {"message": {
            "role": "assistant", "content": [{"text": "let me check"}]}}}
        client = ScriptedBedrock([reply, final("unreachable")])
        with self.assertRaises(UnexpectedModelResponse):
            bedrock.run(make_tool(), client, "m", "q")
        self.assertEqual(len(client.requests), 1)

    def test_turn_limit(self):
        client = ScriptedBedrock([tool_use("t%d" % i, GOOD_ARGS) for i in range(10)])
        with self.assertRaises(TurnLimitError):
            bedrock.run(make_tool(max_calls=20), client, "m", "q", max_turns=3)
        self.assertEqual(len(client.requests), 3)

    def test_default_turn_limit_is_small(self):
        self.assertLessEqual(MAX_TURNS, 8)


if __name__ == "__main__":
    unittest.main()
