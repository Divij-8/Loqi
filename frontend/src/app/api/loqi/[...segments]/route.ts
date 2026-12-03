const UUID_PATTERN =
  "[0-9a-f]{8}-[0-9a-f]{4}-[1-8][0-9a-f]{3}-[89ab][0-9a-f]{3}-[0-9a-f]{12}";
const KEY_ID_PATTERN = "[0-9a-f]{32}";

const routes: Array<{ pattern: RegExp; methods: string[] }> = [
  { pattern: /^workspaces\/me$/, methods: ["GET"] },
  { pattern: /^workspaces\/me\/api-keys$/, methods: ["GET", "POST"] },
  {
    pattern: new RegExp(
      `^workspaces/me/api-keys/${KEY_ID_PATTERN}/rotate$`,
      "i",
    ),
    methods: ["POST"],
  },
  {
    pattern: new RegExp(`^workspaces/me/api-keys/${KEY_ID_PATTERN}$`, "i"),
    methods: ["DELETE"],
  },
  { pattern: /^imports$/, methods: ["POST"] },
  {
    pattern: new RegExp(`^imports/${UUID_PATTERN}$`, "i"),
    methods: ["GET"],
  },
  { pattern: /^leads$/, methods: ["GET"] },
  {
    pattern: new RegExp(`^leads/${UUID_PATTERN}/score$`, "i"),
    methods: ["GET", "POST"],
  },
  { pattern: /^scoring\/rules$/, methods: ["GET", "POST"] },
  {
    pattern: new RegExp(`^scoring/rules/${UUID_PATTERN}$`, "i"),
    methods: ["PATCH", "DELETE"],
  },
  {
    pattern: new RegExp(
      `^scoring/rules/${UUID_PATTERN}/(?:activate|deactivate)$`,
      "i",
    ),
    methods: ["POST"],
  },
  { pattern: /^scoring\/configuration$/, methods: ["GET", "PUT"] },
  { pattern: /^scoring\/rescore-batch$/, methods: ["POST"] },
];

type ProxyRouteContext = RouteContext<"/api/loqi/[...segments]">;

function jsonError(status: number, detail: string): Response {
  return Response.json(
    { detail },
    {
      status,
      headers: { "Cache-Control": "no-store" },
    },
  );
}

function configuredKeyId(apiKey: string): string | undefined {
  const parts = apiKey.split("_");
  return parts.length === 4 && parts[0] === "lq" && parts[1] === "live"
    ? parts[2]
    : undefined;
}

function isAllowed(path: string, method: string): boolean {
  return routes.some(
    (route) => route.pattern.test(path) && route.methods.includes(method),
  );
}

async function proxy(request: Request, context: ProxyRouteContext): Promise<Response> {
  const { segments } = await context.params;
  const requestUrl = new URL(request.url);
  if (segments.some((segment) => segment === "." || segment === "..")) {
    return jsonError(404, "API route not found");
  }

  const path = segments.join("/");
  const method = request.method.toUpperCase();
  if (!isAllowed(path, method)) {
    return jsonError(404, "API route not found");
  }
  if (!["127.0.0.1", "localhost"].includes(requestUrl.hostname)) {
    return jsonError(403, "The local workspace proxy only accepts localhost requests");
  }
  if (
    !["GET", "HEAD"].includes(method) &&
    request.headers.get("origin") !== requestUrl.origin
  ) {
    return jsonError(403, "Cross-origin workspace requests are not allowed");
  }

  if (
    process.env.NODE_ENV !== "development" ||
    process.env.LOQI_ENABLE_LOCAL_SINGLE_WORKSPACE !== "true"
  ) {
    return jsonError(
      503,
      "Browser API access is disabled outside the documented local-development mode",
    );
  }

  const apiKey = process.env.LOQI_API_KEY;
  const apiBase = process.env.LOQI_DJANGO_API_URL;
  if (!apiKey || !apiBase) {
    return jsonError(503, "Configure the server-side Django URL and workspace API key");
  }

  const keyAction = /^workspaces\/me\/api-keys\/([0-9a-f]{32})(?:\/rotate)?$/i.exec(
    path,
  );
  const activeKeyId = configuredKeyId(apiKey);
  if (
    keyAction &&
    activeKeyId &&
    keyAction[1].toLowerCase() === activeKeyId.toLowerCase()
  ) {
    return jsonError(
      409,
      "This key is currently used by the local frontend. Configure a replacement key before rotating or revoking it.",
    );
  }

  let upstreamUrl: URL;
  try {
    upstreamUrl = new URL(apiBase);
  } catch {
    return jsonError(503, "The configured Django API URL is invalid");
  }
  if (
    !["http:", "https:"].includes(upstreamUrl.protocol) ||
    upstreamUrl.username ||
    upstreamUrl.password ||
    upstreamUrl.pathname !== "/" ||
    upstreamUrl.search ||
    upstreamUrl.hash ||
    !["127.0.0.1", "localhost"].includes(upstreamUrl.hostname.toLowerCase())
  ) {
    return jsonError(503, "The configured Django API URL must be a localhost origin");
  }

  const target = new URL(
    `/api/v1/${segments.map(encodeURIComponent).join("/")}${requestUrl.search}`,
    upstreamUrl,
  );
  const headers = new Headers({
    Authorization: `Bearer ${apiKey}`,
    Accept: "application/json",
  });
  for (const name of ["content-type", "idempotency-key"]) {
    const value = request.headers.get(name);
    if (value) {
      headers.set(name, value);
    }
  }

  let upstream: Response;
  try {
    upstream = await fetch(target, {
      method,
      headers,
      body: ["GET", "HEAD"].includes(method)
        ? undefined
        : await request.arrayBuffer(),
      cache: "no-store",
      redirect: "manual",
    });
  } catch {
    return jsonError(502, "The Django API could not be reached");
  }

  const responseHeaders = new Headers({ "Cache-Control": "no-store" });
  for (const name of ["content-type", "www-authenticate", "retry-after"]) {
    const value = upstream.headers.get(name);
    if (value) {
      responseHeaders.set(name, value);
    }
  }
  return new Response(upstream.status === 204 ? null : upstream.body, {
    status: upstream.status,
    headers: responseHeaders,
  });
}

export const GET = proxy;
export const POST = proxy;
export const PATCH = proxy;
export const PUT = proxy;
export const DELETE = proxy;
