"""Claude adapter, using the Anthropic Messages API (anthropic.Anthropic()).

The loop: send the question and the tool; while stop_reason is "tool_use", run each tool_use
block and reply with a tool_result block carrying the same tool_use_id; otherwise return the text.
This module never imports the anthropic SDK; pass the client in.
"""
from .common import MAX_TURNS, SYSTEM_PROMPT, TurnLimitError, UnexpectedModelResponse, run_tool_call, to_text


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
        if not results:
            raise UnexpectedModelResponse("stop_reason was 'tool_use' but the reply contained no tool_use block")
        messages.append({"role": "user", "content": results})
    raise TurnLimitError("the model was still calling tools after %d turns" % max_turns)
