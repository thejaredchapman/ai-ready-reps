"""OpenAI adapter, using Chat Completions function calling (openai.OpenAI()).

The loop: send the question and the tool; while finish_reason is "tool_calls", run each call
and reply with a role "tool" message carrying the same tool_call_id; otherwise return the text.
Arguments arrive as a JSON string; run_tool_call parses it and reports bad JSON as an error result.
This module never imports the openai SDK; pass the client in.
"""
from .common import MAX_TURNS, SYSTEM_PROMPT, TurnLimitError, UnexpectedModelResponse, run_tool_call, to_text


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
        if choice.finish_reason != "tool_calls":
            return message.content or ""
        if not message.tool_calls:
            raise UnexpectedModelResponse("finish_reason was 'tool_calls' but the reply contained no tool calls")
        messages.append({"role": "assistant", "content": message.content, "tool_calls": [
            {"id": c.id, "type": "function",
             "function": {"name": c.function.name, "arguments": c.function.arguments}}
            for c in message.tool_calls]})
        for call in message.tool_calls:
            payload, _ = run_tool_call(tool, call.function.name, call.function.arguments)
            messages.append({"role": "tool", "tool_call_id": call.id, "content": to_text(payload)})
    raise TurnLimitError("the model was still calling tools after %d turns" % max_turns)
