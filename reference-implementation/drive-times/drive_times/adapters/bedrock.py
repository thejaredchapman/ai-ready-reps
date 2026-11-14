"""Amazon Bedrock adapter, using the Converse API.

Converse gives every Bedrock model one request shape, so this loop works with any model that
supports tool use through Converse. Not every model does: check AWS's model feature matrix
(linked in the README) before choosing one.

The loop: send the question and the tool definition; while the model stops with
stopReason "tool_use", run each requested tool and send back a toolResult with the same
toolUseId; when it stops for any other reason, return its text.

The result is sent as JSON text inside a {"text": ...} block. That works for every model;
a {"json": ...} block is not accepted by all of them.

toolResult "status" is documented as supported only for Amazon Nova and Anthropic Claude 3/4
models. So a successful result never carries a status key, and a failed call carries
"status": "error" only when error_status is True (the default). For any other model, pass
error_status=False. The failure text is always in the content JSON ({"error": "..."}), so a
model that ignores status still sees the error.

Pass a boto3 client: boto3.client("bedrock-runtime", region_name="us-east-1"). This module
never imports boto3.
"""
from .common import MAX_TURNS, SYSTEM_PROMPT, TurnLimitError, UnexpectedModelResponse, run_tool_call, to_text


def tool_config(tool):
    return {"tools": [{"toolSpec": {
        "name": tool.NAME,
        "description": tool.DESCRIPTION,
        "inputSchema": {"json": tool.INPUT_SCHEMA},
    }}]}


def run(tool, client, model_id, user_text, system=SYSTEM_PROMPT, max_turns=MAX_TURNS, error_status=True):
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
            result = {"toolUseId": use["toolUseId"], "content": [{"text": to_text(payload)}]}
            if is_error and error_status:
                result["status"] = "error"
            results.append({"toolResult": result})
        if not results:
            raise UnexpectedModelResponse(
                "stopReason was 'tool_use' but the reply contained no toolUse block")
        messages.append({"role": "user", "content": results})
    raise TurnLimitError("the model was still calling tools after %d turns" % max_turns)
