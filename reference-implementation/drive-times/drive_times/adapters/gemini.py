"""Gemini adapter, using the google-genai SDK (google.genai.Client()).

Automatic function calling is switched off so this loop, not the SDK, runs the tool. That keeps
the guardrails, the call budget and the error handling in one place. The config is passed as a
plain dict, which the SDK accepts, so this module never imports google-genai.

The tool schema avoids features Gemini's schema subset rejects (no additionalProperties, oneOf or $ref).
"""
from .common import MAX_TURNS, SYSTEM_PROMPT, TurnLimitError, UnexpectedModelResponse, run_tool_call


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
        candidates = getattr(response, "candidates", None)
        candidate = candidates[0] if candidates else None
        content = getattr(candidate, "content", None)
        if not getattr(content, "parts", None):
            raise UnexpectedModelResponse(
                "the reply had no usable content (finish_reason: %s)"
                % getattr(candidate, "finish_reason", "none"))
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
