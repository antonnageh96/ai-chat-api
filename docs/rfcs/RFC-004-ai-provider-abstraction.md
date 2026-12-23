# RFC-004: AI Provider Abstraction

- **Status**: Accepted
- **Date**: 2026-12-23

## Context and Problem

The chatbot backend should not be tightly coupled to one model vendor's SDK, response format, or error types. It must also boot cleanly when AI credentials are absent and run automated tests deterministically with zero API cost.

## Decision

1. Define a vendor-neutral abstract interface `AIProvider` in `app/ai/base.py` with:
   - `provider_name: str`
   - `is_configured: bool`
   - `async def generate_reply(request: AIRequest) -> AIResponse`
   - `def stream_reply(request: AIRequest) -> AsyncIterator[AIStreamEvent]`
2. Implement one real concrete adapter, **`OpenAICompatibleProvider`**, using `httpx.AsyncClient` against `{AI_BASE_URL}/chat/completions`. This works with OpenAI as well as OpenRouter, Groq, vLLM, Ollama, and other OpenAI-compatible gateways.
3. Implement **`UnconfiguredAIProvider`** returned by `build_ai_provider()` when credentials or model configuration are missing. It allows the FastAPI server and all non-AI endpoints to start and operate normally while failing chat requests with `503 AI_PROVIDER_NOT_CONFIGURED`.
4. Translate all transport timeouts into `AIProviderTimeoutError` (`504`) and HTTP/JSON/network failures into `AIProviderError` (`502`) with safe messages that never expose API keys or raw upstream responses.
5. Inject `FakeAIProvider` (`tests/fakes.py`) in automated tests via `create_app(ai_provider=...)`.

## Alternatives Considered

- **Direct vendor SDK imports in `ChatService`**: Rejected because it couples business logic to one vendor and makes swapping or mocking harder.
- **Returning a fake/echo reply when credentials are missing**: Rejected because pretending a real AI reply was generated is misleading and violates the specification.
- **Failing application startup when `AI_API_KEY` is empty**: Rejected because health checks, auth, and conversation browsing should still run without AI credentials.

## Consequences and Trade-offs

- Adding another vendor (e.g., Anthropic native Messages API or Gemini native API) only requires implementing `AIProvider` and registering it in `app/ai/factory.py`.
- Because `OpenAICompatibleProvider` uses `httpx` directly instead of a heavy vendor SDK, dependencies stay slim and unit testing uses `httpx.MockTransport` cleanly.

## Implementation References

- `app/ai/base.py`
- `app/ai/factory.py`
- `app/ai/providers/openai_compatible.py`
- `app/ai/providers/unconfigured.py`
- `tests/fakes.py`
