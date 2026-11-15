# Drive Times: give an AI model a real routing tool

The AI Ready Reps guide rates "trust AI-estimated drive times or distances without checking a map" as **red**: a model guesses, and a missed appointment costs trust. This is the developer-side fix. Instead of guessing, the model calls a tool that asks Google's routing service, and a person still confirms tight windows.

It is a teaching example, not a product. The core uses only the Python standard library. One tool is defined once and works with Amazon Bedrock, Claude, OpenAI and Gemini. This project is not affiliated with Google, AWS or any model vendor.

## Which Google API

Google's Distance Matrix API is labelled **legacy**. This tool uses its replacement, the **Routes API** (`computeRouteMatrix`). Google's Distance Matrix overview says "This product is in Legacy status" and that as of October 2026 it "can no longer be enabled for new Google Cloud projects"; existing projects remain supported. Google has published no shutdown date (checked 2026-11-14). Source: [Distance Matrix overview](https://developers.google.com/maps/documentation/distance-matrix/overview). Migration help: [Migrate to the Routes API](https://developers.google.com/maps/documentation/routes/migrate-routes).

## The guardrails, and where each one lives

| Guardrail | What the code does | Tests |
|---|---|---|
| **Business addresses only** | Refuses obvious home-address wording ("my home", "the customer's home address"). This is a best-effort check; your written policy is the real control | `Waypoints` |
| **Read-only** | One HTTPS POST that asks for times. Nothing is written anywhere | `Transport`, `Request` |
| **Provenance** | Every result has `source`, `retrieved_at`, `mode`, `depart_at`, `traffic_model`, and a note that it is an estimate | `Result` |
| **Caps** | Max 10 origins x 10 destinations per call; a per-run call budget (default 5) | `Validation`, `KeyAndBudget` |
| **Key stays tool-side** | The key goes in a request header, never a URL or prompt, and is redacted from errors. Load it from an environment variable or AWS Secrets Manager | `Request`, `KeyAndBudget`, `test_keys.py` |

Failures the model could cause become readable error results, not crashes. A `ToolError` (bad input, a refused address, an exhausted budget, a Google error) is sent back to the model as an error result. `UnexpectedModelResponse` is raised when a model says it wants tools but sends none. `TurnLimitError` is raised when the tool loop hits its turn limit and stops.

The call budget lives on the `DriveTimesTool` instance and is not thread-safe. Create one instance per run.

## How it fits together

```
your code --> adapters/<provider>.py --> core.DriveTimesTool --> Routes API
                  (format + loop)         (validate, call, shape)
```

`core.py` defines the tool as plain JSON Schema. Each adapter converts that schema to its provider's format and runs that provider's tool loop. Adding a provider means adding one small file.

## Amazon Bedrock

The package has no installer, so run the sample from `reference-implementation/drive-times` or put that folder on `PYTHONPATH`.

```python
import boto3
from drive_times import DriveTimesTool, keys
from drive_times.adapters import bedrock

tool = DriveTimesTool(api_key=keys.from_secrets_manager("my/drive-times-key"))
client = boto3.client("bedrock-runtime", region_name="us-east-1")
print(bedrock.run(tool, client, "<a Converse model that supports tool use>",
                  "How long to drive from our Austin office to the Round Rock account?"))
```

What happens: `bedrock.run` calls Converse with a `toolConfig`. When the model stops with `stopReason: "tool_use"`, the loop runs your tool and sends back a `toolResult` with the same `toolUseId`, then asks again. Results are sent as JSON text in a `text` block. AWS documents `text` for tool results with no model restriction, and does not guarantee that a `json` block works on every model.

Not every Bedrock model supports tool use through Converse. Check [AWS's model feature matrix](https://docs.aws.amazon.com/bedrock/latest/userguide/conversation-inference-supported-models-features.html) and each model's own "Capabilities and Features" table before choosing one. This README lists no models. A model without tool support fails with "This model doesn't support tool use."

One more model difference. AWS documents the `toolResult` `status` field as supported only for Amazon Nova and Anthropic Claude 3 and 4 models. So `bedrock.run` sends no `status` on success. On failure it sends `status: "error"` only when `error_status=True`, which is the default. The error text is always in the content JSON, so a model that ignores `status` still sees it. If you use any other model, pass `error_status=False`.

General AWS least-privilege guidance (not a statement from AWS documentation read for this project): give the role that runs this code `bedrock:InvokeModel` only on the chosen model, and `secretsmanager:GetSecretValue` only on the key's secret. If the secret uses a customer-managed KMS key, that role also needs `kms:Decrypt` on that key.

## Other providers

Same tool, different adapter. Pass each SDK's client in; the adapters never import the SDK.

| Provider | Call | Client you pass |
|---|---|---|
| Claude | `adapters.claude.run(tool, client, model, text)` | `anthropic.Anthropic()` |
| OpenAI | `adapters.openai.run(tool, client, model, text)` | `openai.OpenAI()` |
| Gemini | `adapters.gemini.run(tool, client, model, text)` | `google.genai.Client()` |

## Cost and terms

As of 2026-11-14, cost depends on the number of origin and destination pairs and on the options used. Traffic-aware routing is documented as a higher billing tier than the basic request. Google's own pages are the source for prices and free allowances, and this README states none. Confirm them on Google's [Routes usage and billing](https://developers.google.com/maps/documentation/routes/usage-and-billing) and [pricing](https://developers.google.com/maps/billing-and-pricing/pricing) pages before you run this at volume. Also confirm how Google counts a billable event for matrix calls.

**Caching.** Google's Maps Platform Service Specific Terms (last modified October 28, 2026), section 19.3, say: "Customer may temporarily cache latitude (lat) and longitude (lng) values from the Routes API for up to 30 consecutive calendar days, after which Customer must delete the cached latitude and longitude values." Nothing in those terms permits caching durations or distances. This tool does not cache or store results.

**Non-Google maps.** Section 19.2 says: "Customer must not use Google Maps Content from the Routes API in conjunction with a non-Google map." Section 19.1 allows using Routes content in your application without a Google map.

**Walking and cycling.** Google marks `WALK` and `BICYCLE` routes as beta. Google requires a warning when an app displays those routes (for example, about missing sidewalks or bike paths). If your app shows `WALK` or `BICYCLE` routes to people, it must show Google's required warning.

**Third-party AI models.** Research for this guide found nothing in the Routes terms about sending Routes results to a third-party AI model. The only AI language is in a different section, for Maps Experience Agent Tools, and it does not cover the Routes API directly. So this README does not say it is allowed or forbidden. Ask Legal, and check your Google Maps Platform agreement, before you build on this.

## Run it

```sh
cd reference-implementation/drive-times
python3 -m unittest discover -s tests -t . -v      # 60 tests, no network, no credentials

# Live check, needs real credentials and costs a little:
BEDROCK_MODEL_ID=<model> GOOGLE_MAPS_API_KEY=<key> python3 examples/live_bedrock.py
```

## What it deliberately does not do

- It does not write to a CRM, calendar or email. It only reads times.
- It does not geocode or search for places. Pass addresses, a Place ID, or `lat,lng`.
- It does not cache results. See "Future work".
- It does not hide that `WALK` and `BICYCLE` are beta. See "Cost and terms".
- Times are estimates. It cannot see closures that happened after Google's data.
- When Google returns an error, the first 300 characters of its response text are passed to the model inside the error result (the key is redacted from it).

## Future work

- **MCP server.** Wrap `core.py` as an MCP server so any MCP-capable client can use the tool without a custom adapter. It was set aside because Bedrock reaches MCP only through an extra layer, which would hide the Converse tool-use mechanics this example teaches. `core.py` needs no change for this.
- **Optional response caching** of repeated origin and destination pairs is blocked by the terms above, which permit caching only lat/lng for 30 days and not durations or distances. It stays out unless Google's terms change.

## License

MIT, same as the repository.
