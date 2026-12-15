# ADR 0003: Same-origin API proxy in Next.js
Status: accepted
Context: The browser must never hold API tokens, yet the backend needs to know who is calling (signed-in GitHub user or anonymous visitor) for budgets, rate limits and conversation ownership. SSE must stream.
Decision: All browser calls go to `/api/proxy/*` (Next.js route handler). It forwards to `API_URL`, attaching either a 10-minute HS256 JWT minted from the Auth.js session with the shared `AUTH_SECRET`, or the anonymous `cv_cid` httpOnly cookie as `X-Client-Id`. BYOK headers are passed through untouched. Response bodies (SSE, downloads) are streamed.
Consequences: No CORS in the browser path, no token in JS, CSP `connect-src 'self'`. One extra hop; the proxy must stay thin.
