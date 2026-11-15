# Drive-times tool: provider-neutral Google routing for AI models (with Amazon Bedrock)

Date: 2026-11-14
Status: Implemented (see the plan and notes in docs/superpowers/)

## Goal

Give developers a working, tested example of letting an AI model call a real routing API for drive times and distances instead of guessing them. The tool is defined once and works across AI providers, with Amazon Bedrock (Converse API) as the featured integration. The work also adds site and guide content around it.

This is the developer-side fix for an existing red use case in the catalog: "Trust AI-estimated drive times or distances without checking a map".

## API choice

Google's Distance Matrix API is labelled **legacy**. Google's replacement is the Routes API, `POST https://routes.googleapis.com/distanceMatrix/v2:computeRouteMatrix`. This project builds on the Routes API and says so in the README and in the `core.py` module docstring. The legacy endpoint is named only to explain the choice.

Facts to confirm at source before they are written into the site, the guide, or the README:

- Routes API pricing and field-mask billing tiers.
- Whether the legacy Distance Matrix API has a published shutdown date.
- Which Bedrock models support tool use through the Converse API (link AWS's feature matrix instead of copying a list).

## Scope

In scope:

1. `reference-implementation/drive-times/`, a Python package with a stdlib-only core and optional provider adapters.
2. New and updated content in `index.html`, `ai-ready-reps-company-guide.md`, and `README.md`.

Out of scope (see Future work): an MCP server, a CRM or calendar write path, geocoding or place search beyond what the matrix call accepts.

## 1. Guardrails

These follow the guide's own amber guardrails.

- **Business addresses only, never a person's home.** The tool description tells the model so. `core.py` adds a best-effort check; the policy text is the real control.
- **Read-only.** The tool computes times and distances. It never writes to a CRM, calendar, or any other system.
- **Provenance on every result.** Each result carries `source: "Google Routes API"`, `retrieved_at`, `depart_at`, the travel mode, and the traffic model. The README and tool description tell the model to present results as estimates, not promises.
- **Caps.** At most 10 origins by 10 destinations per call, and a per-run call budget held on the `DriveTimesTool` instance (create one instance per run; it is not thread-safe).
- **Key handling.** The Google API key comes from an environment variable or AWS Secrets Manager. It is never put in a prompt and is redacted from logs and error messages.

## 2. Tool contract (`core.py`, standard library only)

Tool name: `drive_times`.

Inputs:

- `origins`: list of waypoints.
- `destinations`: list of waypoints.
- `mode`: `DRIVE` (default), `WALK`, `BICYCLE`, or `TRANSIT`.
- `depart_at`: optional ISO 8601 timestamp.

A waypoint is a free-text address, a Place ID, or a latitude/longitude pair.

Output: a list of `{origin_index, destination_index, duration_seconds, distance_meters, status}` entries, a human-readable line per pair, and the provenance fields from section 1.

Behavior:

- Requests use `computeRouteMatrix` with an explicit field mask so only the needed fields are requested.
- A `Transport` interface (`post(url, headers, body) -> dict`) is injected. Production uses a `urllib` implementation; tests use a fake.
- Per-pair failures (for example `ZERO_RESULTS`) are reported in the `status` field and do not raise.
- Validation and configuration failures raise typed errors. Adapters convert them into a provider-appropriate error result so the model can recover.
- The tool schema is plain JSON Schema, with no provider-specific wrapping.

## 3. Adapters (`adapters/`)

Each adapter does three things:

1. Converts the neutral tool schema to the provider's tool format.
2. Runs the call, tool, result loop with a maximum turn count.
3. Returns the final text.

SDKs are imported lazily inside each adapter, so the core and its tests need none of them. Every adapter accepts an injected client for testing.

- **`bedrock.py` (featured).** Uses `converse` with `toolConfig.tools[].toolSpec.inputSchema.json`. The loop continues while `stopReason == "tool_use"`. For each `toolUse` block it runs the tool and replies with a user message of `toolResult` blocks that carry the matching `toolUseId`, setting `status: "error"` on failure. It works with any model that supports Converse tool use; the README links AWS's model feature matrix.
- **Bedrock error status.** `toolResult.status` is sent only on failure (parameter `error_status`, default True) because it is documented only for Nova and Claude 3/4 models.
- **Protocol errors.** Each adapter raises `UnexpectedModelResponse` when a model's reply does not follow the tool-use protocol.
- **`claude.py`, `openai.py`, `gemini.py`.** Same structure, using each provider's own tool or function-call format.

## 4. Testing

- **Core:** input validation, element caps, request body and field mask, response parsing, per-pair and whole-call error paths.
- **Adapters:** a scripted fake client per provider drives the full loop. Edge cases: unknown tool name, malformed arguments, tool error, and hitting the turn limit.
- **Live example:** `examples/` holds a script that runs only when real credentials are present. It is never part of the automated tests.

## 5. Site and guide content

- **`index.html`:**
  - A developer use case and a short advanced-track entry: give the model a tool instead of letting it guess distances. It links back to the existing red use case.
  - A Google Maps Platform entry in the vendor facts, in the same format as the other vendors (check date, numbered sources, "checked at source" or "excerpt only" label), including the legacy-API note.
  - 2 to 3 new catalog use cases. Candidates: green, plan a day's route using real drive times; amber, estimate territory coverage; red, send customer or home addresses to a mapping API without approval. The catalog count in the page and in `README.md` is updated to match.
- **`ai-ready-reps-company-guide.md`:** mirror the use cases, the vendor note, and the guardrails.
- **`README.md`:** add the new reference implementation to the "Reference implementation and pilot" list and the project structure table, and update the use case count.

## 6. Layout

```
reference-implementation/drive-times/
  README.md
  drive_times/
    __init__.py
    core.py
    keys.py
    adapters/
      __init__.py
      common.py
      bedrock.py
      claude.py
      openai.py
      gemini.py
  examples/
    live_bedrock.py
  tests/
    fakes.py
    test_core.py
    test_keys.py
    test_bedrock.py
    test_adapters.py
```

`keys.py` loads the Google key from the environment or AWS Secrets Manager; it imports `boto3` only when called without a client.

## Future work

- **MCP server (approach B).** Wrap `core.py` as an MCP server so any MCP-capable client can use the tool without a custom adapter. It was set aside for now because Bedrock reaches MCP only through an extra layer, which would hide the Converse tool-use mechanics this example is meant to teach. `core.py` is built so this needs no rework.
- Optional response caching for repeated origin and destination pairs.
