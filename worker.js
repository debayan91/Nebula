/**
 * Nebula Spark — Cloudflare Worker
 *
 * Behaviour:
 *   NORMAL STATE    → Transparent reverse proxy to PRIMARY_ORIGIN (refreshed every 5 s).
 *   FAILURE DETECTED→ POST /write is buffered in KV with a 202 response instead of
 *                     propagating the 5xx / timeout to the caller.
 *   POST /nebula-replay → Atomically switches origin to AZURE_ORIGIN, replays all
 *                         buffered writes, returns replay report.
 *   GET  /nebula-status → Returns current origin + buffered write count (no auth).
 *
 * KV bindings  : NEBULA_BUFFER
 * Secret       : NEBULA_REPLAY_TOKEN  (wrangler secret put)
 * Plain vars   : PRIMARY_ORIGIN, AZURE_ORIGIN
 */

// ─── Module-scope origin cache ───────────────────────────────────────────────
let _cachedOrigin = null;
let _cacheRefreshedAt = 0;
const CACHE_TTL_MS = 5_000; // refresh every 5 seconds

/**
 * Returns the current effective origin URL.
 * Reads config:origin from KV if the cache has expired.
 * Falls back to PRIMARY_ORIGIN env var if no KV override is stored.
 */
async function getOrigin(env) {
  const now = Date.now();
  if (_cachedOrigin !== null && now - _cacheRefreshedAt < CACHE_TTL_MS) {
    return _cachedOrigin;
  }
  const stored = await env.NEBULA_BUFFER.get("config:origin");
  _cachedOrigin = stored ?? env.PRIMARY_ORIGIN;
  _cacheRefreshedAt = now;
  return _cachedOrigin;
}

// ─── Helpers ──────────────────────────────────────────────────────────────────

function jsonResponse(body, status = 200) {
  return new Response(JSON.stringify(body), {
    status,
    headers: { "Content-Type": "application/json" },
  });
}

/**
 * Forwards the incoming request to `targetOrigin`, replacing the host but
 * preserving the path, method, headers, and body.
 * Applies an 8-second timeout; throws on timeout or network error.
 */
async function proxyRequest(request, targetOrigin) {
  const url = new URL(request.url);
  const targetUrl = `${targetOrigin}${url.pathname}${url.search}`;

  const upstreamRequest = new Request(targetUrl, {
    method: request.method,
    headers: request.headers,
    body: request.method !== "GET" && request.method !== "HEAD" ? request.body : undefined,
    redirect: "follow",
  });

  const timeout = new Promise((_, reject) =>
    setTimeout(() => reject(new Error("upstream timeout")), 8_000)
  );

  return Promise.race([fetch(upstreamRequest), timeout]);
}

// ─── /nebula-status ───────────────────────────────────────────────────────────

async function handleStatus(env) {
  const [originStored, keys] = await Promise.all([
    env.NEBULA_BUFFER.get("config:origin"),
    env.NEBULA_BUFFER.list({ prefix: "buffer:" }),
  ]);

  return jsonResponse({
    status: "ok",
    buffered_writes: keys.keys.length,
    current_origin: originStored ?? env.PRIMARY_ORIGIN,
  });
}

// ─── /nebula-replay ───────────────────────────────────────────────────────────

async function handleReplay(request, env) {
  // Auth check
  const token = request.headers.get("X-Nebula-Token");
  if (!token || token !== env.NEBULA_REPLAY_TOKEN) {
    return jsonResponse({ error: "Unauthorized" }, 401);
  }

  // Atomically switch origin to Azure
  const newOrigin = env.AZURE_ORIGIN;
  await env.NEBULA_BUFFER.put("config:origin", newOrigin);

  // Invalidate module-scope cache so subsequent requests pick up Azure immediately
  _cachedOrigin = newOrigin;
  _cacheRefreshedAt = Date.now();

  // List all buffered writes
  const listing = await env.NEBULA_BUFFER.list({ prefix: "buffer:" });
  const keys = listing.keys; // Array of { name, expiration, metadata }

  let replayed = 0;
  let failed = 0;
  const errors = [];

  for (const keyMeta of keys) {
    const key = keyMeta.name;
    const raw = await env.NEBULA_BUFFER.get(key);
    if (raw === null) {
      // Entry expired or already deleted by a concurrent replay
      continue;
    }

    let entry;
    try {
      entry = JSON.parse(raw);
    } catch {
      // Malformed entry — skip and clean up
      await env.NEBULA_BUFFER.delete(key);
      failed++;
      errors.push({ key, error: "malformed JSON in KV entry" });
      continue;
    }

    const { body, content_type, timestamp } = entry;

    // Replay as POST /write to Azure
    try {
      const replayUrl = `${newOrigin}/write`;
      const replayRequest = new Request(replayUrl, {
        method: "POST",
        headers: {
          "Content-Type": content_type ?? "application/json",
          "X-Nebula-Replayed": "true",
          "X-Nebula-Buffered-At": String(timestamp),
        },
        body: body,
      });

      const timeoutPromise = new Promise((_, reject) =>
        setTimeout(() => reject(new Error("replay timeout")), 10_000)
      );

      const replayResp = await Promise.race([fetch(replayRequest), timeoutPromise]);

      if (replayResp.status >= 500) {
        failed++;
        if (errors.length < 10) {
          errors.push({ key, status: replayResp.status });
        }
      } else {
        // Success — delete the buffered entry
        await env.NEBULA_BUFFER.delete(key);
        replayed++;
      }
    } catch (err) {
      failed++;
      if (errors.length < 10) {
        errors.push({ key, error: err.message });
      }
    }
  }

  return jsonResponse({
    replayed,
    failed,
    total: keys.length,
    new_origin: newOrigin,
    errors,
  });
}

// ─── Main fetch handler ────────────────────────────────────────────────────────

export default {
  async fetch(request, env) {
    const url = new URL(request.url);
    const pathname = url.pathname;

    // ── Internal endpoints ──────────────────────────────────────────────────
    if (pathname === "/nebula-status" && request.method === "GET") {
      return handleStatus(env);
    }

    if (pathname === "/nebula-replay" && request.method === "POST") {
      return handleReplay(request, env);
    }

    // ── Transparent proxy ───────────────────────────────────────────────────
    const origin = await getOrigin(env);

    let response;
    let proxyError = null;

    try {
      response = await proxyRequest(request, origin);
    } catch (err) {
      proxyError = err;
    }

    // Determine whether the origin is considered failed
    const isFailure =
      proxyError !== null || (response && response.status >= 500);

    // ── Write buffering during failure window ───────────────────────────────
    if (isFailure && request.method === "POST" && pathname === "/write") {
      const timestampMs = Date.now();
      const key = `buffer:${timestampMs}`;

      // Clone the body so we can read it (bodies are single-use streams)
      const bodyText = await request.text();
      const contentType = request.headers.get("Content-Type") ?? "application/octet-stream";

      const entry = JSON.stringify({
        body: bodyText,
        content_type: contentType,
        timestamp: timestampMs,
      });

      await env.NEBULA_BUFFER.put(key, entry, { expirationTtl: 3600 });

      return jsonResponse({ buffered: true }, 202);
    }

    // ── Propagate error for non-write paths ────────────────────────────────
    if (proxyError !== null) {
      return new Response("Bad Gateway", { status: 502 });
    }

    return response;
  },
};
