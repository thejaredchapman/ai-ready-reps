import copy
import json
import unittest
from types import SimpleNamespace as NS

from drive_times.adapters import claude, gemini, openai
from drive_times.adapters.common import TurnLimitError, UnexpectedModelResponse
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

    def test_tool_use_stop_without_a_tool_use_block_raises(self):
        client = FakeClaude([NS(stop_reason="tool_use", content=[NS(type="text", text="let me check")])])
        with self.assertRaises(UnexpectedModelResponse) as ctx:
            claude.run(make_tool(), client, "m", "q")
        self.assertIn("tool_use", str(ctx.exception))
        self.assertEqual(len(client.requests), 1)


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

    def test_tool_calls_finish_without_tool_calls_raises(self):
        for empty in (None, []):
            reply = NS(choices=[NS(finish_reason="tool_calls", message=NS(content="hm", tool_calls=empty))])
            client = FakeOpenAI([reply])
            with self.assertRaises(UnexpectedModelResponse) as ctx:
                openai.run(make_tool(), client, "m", "q")
            self.assertIn("tool_calls", str(ctx.exception))
            self.assertEqual(len(client.requests), 1)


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

    def test_replies_without_usable_content_raise(self):
        cases = {
            "candidates None": NS(candidates=None),
            "candidates empty": NS(candidates=[]),
            "content None": NS(candidates=[NS(content=None)]),
            "parts None": NS(candidates=[NS(content=NS(role="model", parts=None))]),
        }
        for label, reply in cases.items():
            with self.subTest(label):
                client = FakeGemini([reply])
                with self.assertRaises(UnexpectedModelResponse):
                    gemini.run(make_tool(), client, "m", "q")
                self.assertEqual(len(client.requests), 1)

    def test_finish_reason_is_named_in_the_error(self):
        client = FakeGemini([NS(candidates=[NS(finish_reason="SAFETY", content=None)])])
        with self.assertRaises(UnexpectedModelResponse) as ctx:
            gemini.run(make_tool(), client, "m", "q")
        self.assertIn("SAFETY", str(ctx.exception))
        self.assertEqual(len(client.requests), 1)


if __name__ == "__main__":
    unittest.main()
