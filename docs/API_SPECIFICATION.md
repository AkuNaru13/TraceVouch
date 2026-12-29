# Local HTTP API

The running service provides the current schema at GET /openapi.json with X-API-KEY. The older hand-written summary below covers only part of the API.

### v0.3.0 changes

- GET /traces and GET /scenarios accept limit (1–100, default 100) and offset. Omit cursor for a legacy single-page array. Send cursor=0 to start a traversal and pass the returned next_cursor unchanged until it is null. Each cursor response contains items, has_more and next_cursor. Only the first request may use a nonzero offset. GET /traces/my and GET /scenarios/my use the same continuation format by default. Keep the workspace, resource and revision settings unchanged.
- Each page reads older rows than the previous boundary. Later inserts appear on refresh. An unread row deleted before its page is requested disappears, and updates can appear on later pages. This is a stable traversal, not a frozen copy of all data. The SDK follows pages automatically.
- Supply different recording IDs to compare. Identical IDs return 422. With include_trace=true, each timeline position has zero-based finding_indices into trace.result.results.
- DELETE /traces/{id}?revision=… requires a signed-in session. Use trace_revision from GET /traces/by-id/{id}?with_revision=true. A stale revision returns 409.
- POST /auth/delete requires a signed-in session and JSON fields password and confirm. The confirmation must be the literal DELETE. This permanently removes the personal workspace records and revokes the account's sessions.
- Usage limits return 429 with Retry-After. Missing installation configuration returns 503 on protected endpoints.

```yaml
openapi: 3.1.0
info: {title: TraceVouch, version: 0.3.0}
servers: [{url: 'http://127.0.0.1:8000'}]
paths:
  /health:
    get:
      responses:
        '200': {description: Healthy}
  /traces:
    post:
      requestBody:
        required: true
        content:
          application/json:
            schema: {$ref: '#/components/schemas/Trace'}
      responses:
        '201': {description: Stored trace ID}
        '409': {description: Duplicate ID}
        '413': {description: Payload too large}
        '422': {description: Invalid recording}
    get:
      responses:
        '200': {description: Newest first with latest result or null}
  /traces/{id}:
    parameters: [{$ref: '#/components/parameters/Id'}]
    get:
      responses:
        '200': {description: Trace plus latest result or null}
        '404': {description: Unknown trace}
  /traces/{id}/assert:
    parameters: [{$ref: '#/components/parameters/Id'}]
    post:
      requestBody:
        required: true
        content:
          application/json:
            schema:
              type: object
              required: [rules]
              properties:
                rules: {type: array, minItems: 1, maxItems: 32, items: {type: object}}
      responses:
        '200': {description: Stored verdict with results and evidence}
        '404': {description: Unknown trace}
        '422': {description: Invalid rules}
  /traces/{id}/replay:
    parameters: [{$ref: '#/components/parameters/Id'}]
    post:
      responses:
        '200': {description: Ordered recorded steps}
        '404': {description: Unknown trace}
  /scenarios/{id}/run:
    parameters: [{$ref: '#/components/parameters/Id'}]
    post:
      requestBody:
        description: Omit for order-cancel, wrong-owner or missing-owner demos
        content:
          application/json:
            schema: {type: object, required: [id, steps, expected]}
      responses:
        '200': {description: Demo ID and verdict or supplied scenario report}
        '404': {description: Unknown demo}
        '409': {description: Scenario mismatch report}
        '422': {description: Invalid scenario}
components:
  parameters:
    Id: {name: id, in: path, required: true, schema: {type: string}}
  schemas:
    Trace:
      type: object
      required: [id, name, steps, final_response]
      properties:
        id: {type: string, pattern: '^[a-zA-Z0-9_-]{1,100}$'}
        name: {type: string}
        metadata: {type: object}
        final_response: {}
        steps:
          type: array
          minItems: 1
          items:
            type: object
            required: [id, agent_name, action, observation]
            properties:
              id: {type: string}
              agent_name: {type: string}
              action: {}
              observation: {}
              error: {type: [string, 'null']}
```
