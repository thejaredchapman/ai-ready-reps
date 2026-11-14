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


class UnexpectedModelResponse(Exception):
    """The model's reply did not follow the tool-use protocol."""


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
