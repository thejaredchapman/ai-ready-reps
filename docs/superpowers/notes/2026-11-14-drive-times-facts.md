# Drive-times tool: verified vendor and API facts

Date checked: 2026-11-14. "how: direct" means the page was fetched and read; "excerpt" means only part was readable.

## Plan corrections

1. **Task 4 (Bedrock adapter): `toolResult.status` is not universal.** The API reference says `status` "is only supported by Amazon Nova and Anthropic Claude 3 and 4 models." The plan's `bedrock.py` always sends `status` ("success"/"error", plan line ~1084). The docs do not say what happens on other models (for example Claude 5.x, Llama, Mistral). Decide in Task 4: keep `status` and document the limitation, send `status` only for Nova/Claude model ids, or always omit it and rely on the `{"error": ...}` text payload (the plan already does that). The plan's tests assert `status` (plan lines 944 to 973), so any change must update those tests too.
2. **Tasks 6/8/9 (docs): WALK and BICYCLE are beta.** The `RouteTravelMode` page says walking, bicycling and two-wheeler routes are in beta and that if an app displays these routes it must show a warning (missing sidewalks or bike paths). The plan's `MODES` includes WALK and BICYCLE. Either surface a warning in `NOTE` for those modes or drop them from `MODES`; at minimum mention it in the README.
3. **Tasks 8/9 (terms wording): no caching of results.** Routes terms 19.3 allow caching only of lat/lng for 30 days. Nothing permits storing durations or distances, so the tool must not cache or persist results beyond the live conversation. Do not claim otherwise in docs.
4. No change needed: `X-Goog-FieldMask`, element field names, `condition`, `routingPreference` only for DRIVE/TWO_WHEELER, `departureTime` rules (past time only for TRANSIT), the 10 x 10 cap (100 elements, within every limit), and `{"text": <json string>}` all match the plan.

## 1. Distance Matrix API legacy status

- The Distance Matrix overview page says: "This product is in Legacy status" and "This API is now in legacy mode."
- Shutdown date: none published. The page says: "As of October 2026, Distance Matrix API (Legacy) can no longer be enabled for new Google Cloud projects." and "Existing projects remain fully supported."
- The migrate-routes page does not label Distance Matrix legacy (it labels only Directions API "Directions API (Legacy)") and gives no end-of-life date.
- Sources: https://developers.google.com/maps/documentation/distance-matrix/overview ; https://developers.google.com/maps/documentation/routes/migrate-routes
- how: direct (both). Checked 2026-11-14.

## 2. computeRouteMatrix request and response

- Endpoint: `POST https://routes.googleapis.com/distanceMatrix/v2:computeRouteMatrix`.
- Body: `origins[]`, `destinations[]` (each `{"waypoint": {...}, "routeModifiers": {...}}`), optional `travelMode`, `routingPreference`, `departureTime`, `arrivalTime`, `trafficModel`.
- Waypoint forms (mutually exclusive; page: "At most one is set"): `location` (shown as `location.latLng.latitude/longitude`), `placeId` (string), `address` (string, "Human readable address or a plus code."), plus `navigationPointToken`.
- `travelMode` values: `TRAVEL_MODE_UNSPECIFIED` (default DRIVE), `DRIVE`, `BICYCLE`, `WALK`, `TWO_WHEELER`, `TRUCK`, `TRANSIT`. Walk, bicycle and two-wheeler are beta.
- `routingPreference` values: `ROUTING_PREFERENCE_UNSPECIFIED` (defaults to `TRAFFIC_UNAWARE`), `TRAFFIC_UNAWARE`, `TRAFFIC_AWARE`, `TRAFFIC_AWARE_OPTIMAL`. Quote: "You can specify this option only when the `travelMode` is `DRIVE` or `TWO_WHEELER`, otherwise the request fails."
- `departureTime`: optional, defaults to request time. Quote: "You can only specify a `departureTime` in the past when" transit travel is set (so non-transit modes need now or future). `arrivalTime` is transit only; set one of departure or arrival, not both. `trafficModel` applies only with `TRAFFIC_AWARE_OPTIMAL` and `DRIVE`.
- Field mask header: `X-Goog-FieldMask`. The page example sends `originIndex,destinationIndex,duration,distanceMeters,status,condition`.
- Response element fields: `originIndex`, `destinationIndex` (zero-based), `status` ("Error status code for this element."), `condition`, `distanceMeters`, `duration`, plus `staticDuration`, `travelAdvisory`, `fallbackInfo`, `localizedValues`. `condition` values: `ROUTE_EXISTS`, `ROUTE_NOT_FOUND` ("Route fields such as distance and duration are left empty"), `ROUTE_MATRIX_ELEMENT_CONDITION_UNSPECIFIED` ("Only used when the `status` of the element is not OK.").
- Sources: https://developers.google.com/maps/documentation/routes/compute_route_matrix ; https://developers.google.com/maps/documentation/routes/reference/rest/v2/TopLevel/computeRouteMatrix ; .../v2/RoutingPreference ; .../v2/RouteTravelMode ; .../v2/Waypoint
- how: direct. Checked 2026-11-14. (The guide page did not state departureTime or waypoint syntax; those come from the REST reference pages.)

## 3. Element limits

- "The number of elements cannot exceed 625 for routes that are not `TRANSIT` routes."
- "If you specify a `TRANSIT` route, the number of elements cannot exceed 100."
- "If you specify `TRAFFIC_AWARE_OPTIMAL`, the number of elements cannot exceed 100."
- Address or placeId waypoints (origins plus destinations): "you specify up to 50 total this way." Elements = origins times destinations.
- Project cap 10 x 10 = 100 elements fits all of these. With addresses, 10 + 10 = 20 waypoints is under 50. The project never uses `TRAFFIC_AWARE_OPTIMAL`.
- Source: https://developers.google.com/maps/documentation/routes/compute_route_matrix ; REST reference as above. how: direct. Checked 2026-11-14.

## 4. Billing

- Tier: the usage-and-billing page does not mention field masks or give a per-field table. It says: "Essentials: Billed for requests that use only basic features with a maximum of 10 intermediate waypoints." With the project's mask (basic output fields only, no traffic-aware routing) the request falls in Compute Route Matrix **Essentials**. This is inferred from the tier definition, not stated for that exact mask.
- Traffic: the page says Pro applies to requests using features "such as the `TRAFFIC_AWARE` or `TRAFFIC_AWARE_OPTIMAL` route modifiers", so `TRAFFIC_AWARE` bills as **Pro**. `TRAFFIC_UNAWARE` is not mentioned on the page (it is the default and a basic feature, so Essentials by the tier definition).
- Pricing page (USD per 1,000 billable events, first tier after the free cap): Essentials $5.00, Pro $10.00, Enterprise $15.00. Monthly free cap: Essentials 10,000, Pro 5,000, Enterprise 1,000. SKU names: "Routes: Compute Route Matrix Essentials / Pro / Enterprise". The pricing page defines price as "cost per billable event"; for matrix calls confirm whether the billable event is the element before quoting costs in the guide.
- The usage-and-billing page states no free allowance; the numbers above come from the pricing page.
- Sources: https://developers.google.com/maps/documentation/routes/usage-and-billing ; https://developers.google.com/maps/billing-and-pricing/pricing ; https://developers.google.com/maps/documentation/routes/choose_fields (only says "Requesting all fields in production results in higher costs and longer response times.")
- how: direct. Checked 2026-11-14.

## 5. Terms

Google Maps Platform Service Specific Terms, "(Last modified October 28, 2026)", read in full via a raw download of https://cloud.google.com/maps-platform/terms/maps-service-terms (the fetch tool truncated it, so the text was read from the downloaded page). how: direct.

- Routes caching (19.3): "Customer may temporarily cache latitude (lat) and longitude (lng) values from the Routes API for up to 30 consecutive calendar days, after which Customer must delete the cached latitude and longitude values." Place IDs: "Customer may cache the Google ID values from the Services that return such field and allow caching, in accordance with its Documentation. For example, Customer may cache (a) place_id from Places API, Directions API, Geolocation API and Routes API". Nothing allows caching durations or distances.
- Non-Google map (19.2): "Customer must not use Google Maps Content from the Routes API in conjunction with a non-Google map." Also (19.1): "Customer may use Google Maps Content from the Routes API in Customer Applications without a corresponding Google Map."
- Third-party AI model: the Routes section has no sentence on this. The only AI language is section 10 (Maps Experience Agent Tools): Google Maps Content in Grounded Output "remains subject to use restrictions applicable to Google Maps Content in the Agreement, including the prohibition on model training." Exception 10.2.1: "to the prohibition on using Google Maps Content to create content, Customer may use Maps Experience Agent Tools to ground a LLM to generate and display Grounded Output to End Users if (i) Customer complies with the Generative AI Prohibited Use Policy ... and (ii) Customer includes associated Google Maps source links with the Grounded Output". 10.3.2: Customer will not "use Grounded Output to train, develop, or improve any machine learning models or artificial intelligence systems". These apply to Maps Experience Agent Tools, not to the Routes API directly. Conclusion for docs: the terms neither explicitly permit nor forbid passing Routes results to a third-party model; say "check your Google Maps Platform agreement" and do not assert permission.
- Policies page (https://developers.google.com/maps/documentation/routes/policies, how: direct): "Cache or store Google Maps Content only as expressly permitted under the Google Maps Platform Service Specific Terms." and "Don't export, extract, or scrape Google Maps Content for use outside the Services." and "You must follow Google Maps attribution requirements when displaying Content from Google Maps Platform APIs". No mention of AI models.
- Also relevant, 18.5.2: use of the Services with third-party routing products is at the Customer's own discretion and responsibility.

## 6. Converse tool field names

- Request: `toolConfig.tools[].toolSpec.name`, `.description`, `.inputSchema.json` (a JSON Schema object). Optional `toolConfig.toolChoice` (`auto` default, supported by every tool-capable model; `any` and `tool` only on some models; unsupported settings fail with `ValidationException`).
- Response: `stopReason` is `"tool_use"` when a tool is requested; the message is `output.message` with `content[]` blocks; the tool request block is `{"toolUse": {"toolUseId", "name", "input"}}`.
- Result: in a `role: "user"` message, content `[{"toolResult": {"toolUseId": ..., "content": [...], "status": "error"}}]`. Docs example: `{"toolUseId": ..., "content": [{"json": {...}}]}` and for errors `{"toolUseId": ..., "content": [{"text": ...}], "status": 'error'}`.
- `toolUseId`: min length 1, max 64, pattern `[a-zA-Z0-9_.:-]+`; Bedrock-generated ids start with `tooluse_`; for some models the provider's id is passed through unchanged.
- Tool use and streaming are independent; some models (Llama 3.1/3.3/4, some Mistral Large/Pixtral, Writer Palmyra X4/X5) accept tools only on non-streaming `Converse`. The plan uses non-streaming `converse`, so this is fine.
- Sources: https://docs.aws.amazon.com/bedrock/latest/userguide/tool-use-client-side.html (direct; the tool-use overview links here for Converse) ; https://docs.aws.amazon.com/bedrock/latest/APIReference/API_runtime_ToolResultBlock.html (direct). The URL named in the task, https://docs.aws.amazon.com/bedrock/latest/userguide/tool-use-inference-call.html, returned only the title "Amazon Bedrock" (content did not render for the fetch tool): how: not readable, content not used.
- Checked 2026-11-14.

## 7. toolResult content block types

- `ToolResultContentBlock` is a union (exactly one member per block): `document`, `image`, `json`, `searchResult`, `text`, `video`. Quote: "This data type is a UNION, so only one of the following members can be specified when used or returned."
- `image`: "This field is only supported by Amazon Nova and Anthropic Claude 3 and 4 models."
- `json`: "A tool result that is JSON format data." with no model restriction listed. `text`: "A tool result that is text." with no restriction.
- `ToolResultBlock.status`: "This field is only supported by Amazon Nova and Anthropic Claude 3 and 4 models." Valid values `success | error`. (See plan correction 1.)
- No page says that some models accept only `text`. The docs do not guarantee `json` works on every model, while `text` has no restriction, so keeping `{"text": <compact json string>}` is the safe choice and matches the plan.
- Sources: https://docs.aws.amazon.com/bedrock/latest/APIReference/API_runtime_ToolResultContentBlock.html ; .../API_runtime_ToolResultBlock.html. how: direct. Checked 2026-11-14.

## 8. Bedrock model feature matrix

- URL: https://docs.aws.amazon.com/bedrock/latest/userguide/conversation-inference-supported-models-features.html . When fetched on 2026-11-14 its page title is "Models at a glance", listing model cards by provider (links to per-model cards). The fetched text showed no tool-use column.
- Per the Anthropic tool-use page, support is listed in the "Capabilities and Features" table of each model's card. A related page, https://docs.aws.amazon.com/bedrock/latest/userguide/models-api-compatibility.html , is the API-compatibility table (Converse supported or not per model; seen only as a search result, how: excerpt).
- A model without tool support fails with: "This model doesn't support tool use."
- Recommendation: link the feature-matrix URL above (and say "check the model's card under Capabilities and Features") and do not copy a model list into the repo. The exact tool-use marking in the table was not verified.
- Checked 2026-11-14.
