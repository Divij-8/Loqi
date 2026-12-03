import { afterEach, describe, expect, it, vi } from "vitest";
import { GET, POST } from "./route";

const keyId = "0123456789abcdef0123456789abcdef";

function context(...segments: string[]) {
  return { params: Promise.resolve({ segments }) };
}

function request(path: string, method = "GET", headers: HeadersInit = {}) {
  return new Request(`http://127.0.0.1:3000/api/loqi/${path}`, {
    method,
    headers: new Headers(headers),
  });
}

describe("local workspace API proxy", () => {
  afterEach(() => {
    vi.unstubAllEnvs();
    vi.unstubAllGlobals();
  });

  it("does not proxy unsupported routes", async () => {
    vi.stubEnv("NODE_ENV", "development");
    vi.stubEnv("LOQI_ENABLE_LOCAL_SINGLE_WORKSPACE", "true");
    vi.stubEnv("LOQI_API_KEY", `lq_live_${keyId}_private-secret`);
    vi.stubEnv("LOQI_DJANGO_API_URL", "http://127.0.0.1:8001");
    const fetchMock = vi.fn();
    vi.stubGlobal("fetch", fetchMock);

    const response = await GET(
      request("workspaces"),
      context("workspaces"),
    );

    expect(response.status).toBe(404);
    expect(fetchMock).not.toHaveBeenCalled();
  });

  it("forwards the server-only key to Django and never returns it in headers", async () => {
    const secret = `lq_live_${keyId}_private-secret`;
    vi.stubEnv("NODE_ENV", "development");
    vi.stubEnv("LOQI_ENABLE_LOCAL_SINGLE_WORKSPACE", "true");
    vi.stubEnv("LOQI_API_KEY", secret);
    vi.stubEnv("LOQI_DJANGO_API_URL", "http://127.0.0.1:8001");
    const fetchMock = vi.fn().mockResolvedValue(
      Response.json({ id: "workspace-1" }),
    );
    vi.stubGlobal("fetch", fetchMock);

    const response = await GET(request("workspaces/me"), context("workspaces", "me"));

    expect(response.status).toBe(200);
    expect(fetchMock.mock.calls[0][0].toString()).toBe(
      "http://127.0.0.1:8001/api/v1/workspaces/me",
    );
    expect(fetchMock.mock.calls[0][1].headers.get("Authorization")).toBe(
      `Bearer ${secret}`,
    );
    expect(response.headers.get("Authorization")).toBeNull();
    expect(await response.json()).toEqual({ id: "workspace-1" });
  });

  it("rejects cross-origin mutations before contacting Django", async () => {
    vi.stubEnv("NODE_ENV", "development");
    vi.stubEnv("LOQI_ENABLE_LOCAL_SINGLE_WORKSPACE", "true");
    vi.stubEnv("LOQI_API_KEY", `lq_live_${keyId}_private-secret`);
    vi.stubEnv("LOQI_DJANGO_API_URL", "http://127.0.0.1:8001");
    const fetchMock = vi.fn();
    vi.stubGlobal("fetch", fetchMock);

    const response = await POST(
      request("scoring/rescore-batch", "POST", {
        Origin: "https://attacker.example",
      }),
      context("scoring", "rescore-batch"),
    );

    expect(response.status).toBe(403);
    expect(fetchMock).not.toHaveBeenCalled();
  });

  it("prevents rotating or revoking the key currently used by the BFF", async () => {
    vi.stubEnv("NODE_ENV", "development");
    vi.stubEnv("LOQI_ENABLE_LOCAL_SINGLE_WORKSPACE", "true");
    vi.stubEnv("LOQI_API_KEY", `lq_live_${keyId}_private-secret`);
    vi.stubEnv("LOQI_DJANGO_API_URL", "http://127.0.0.1:8001");
    const fetchMock = vi.fn();
    vi.stubGlobal("fetch", fetchMock);

    const response = await POST(
      request(`workspaces/me/api-keys/${keyId}/rotate`, "POST", {
        Origin: "http://127.0.0.1:3000",
      }),
      context("workspaces", "me", "api-keys", `${keyId}`, "rotate"),
    );

    expect(response.status).toBe(409);
    expect(fetchMock).not.toHaveBeenCalled();
  });

  it("disables protected calls outside development mode", async () => {
    vi.stubEnv("NODE_ENV", "production");
    vi.stubEnv("LOQI_ENABLE_LOCAL_SINGLE_WORKSPACE", "true");
    vi.stubEnv("LOQI_API_KEY", `lq_live_${keyId}_private-secret`);
    vi.stubEnv("LOQI_DJANGO_API_URL", "http://127.0.0.1:8001");
    const fetchMock = vi.fn();
    vi.stubGlobal("fetch", fetchMock);

    const response = await GET(request("workspaces/me"), context("workspaces", "me"));

    expect(response.status).toBe(503);
    expect(fetchMock).not.toHaveBeenCalled();
  });

  it("refuses to forward the workspace key to a non-local API origin", async () => {
    vi.stubEnv("NODE_ENV", "development");
    vi.stubEnv("LOQI_ENABLE_LOCAL_SINGLE_WORKSPACE", "true");
    vi.stubEnv("LOQI_API_KEY", `lq_live_${keyId}_private-secret`);
    vi.stubEnv("LOQI_DJANGO_API_URL", "https://api.example.com");
    const fetchMock = vi.fn();
    vi.stubGlobal("fetch", fetchMock);

    const response = await GET(
      request("workspaces/me"),
      context("workspaces", "me"),
    );

    expect(response.status).toBe(503);
    expect(fetchMock).not.toHaveBeenCalled();
  });
});
