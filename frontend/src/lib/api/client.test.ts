import { afterEach, describe, expect, it, vi } from "vitest";
import { apiRequest, getQueryString } from "./client";

describe("apiRequest", () => {
  afterEach(() => {
    vi.unstubAllGlobals();
  });

  it("calls the same-origin BFF without setting browser credentials", async () => {
    const fetchMock = vi.fn().mockResolvedValue(
      Response.json({ id: "workspace-1" }),
    );
    vi.stubGlobal("fetch", fetchMock);

    await expect(apiRequest<{ id: string }>("workspaces/me")).resolves.toEqual({
      id: "workspace-1",
    });
    expect(fetchMock).toHaveBeenCalledWith(
      "/api/loqi/workspaces/me",
      expect.objectContaining({ cache: "no-store" }),
    );
    expect(fetchMock.mock.calls[0][1].headers).not.toHaveProperty("Authorization");
  });

  it("normalizes authentication and validation errors from Django", async () => {
    vi.stubGlobal(
      "fetch",
      vi.fn()
        .mockResolvedValueOnce(
          Response.json({ detail: "A valid API key is required" }, { status: 401 }),
        )
        .mockResolvedValueOnce(
          Response.json(
            { detail: [{ loc: ["body", "name"], msg: "Field required" }] },
            { status: 422 },
          ),
        ),
    );

    await expect(apiRequest("leads")).rejects.toMatchObject({
      name: "ApiError",
      status: 401,
      message: "A valid API key is required",
    });
    await expect(apiRequest("scoring/rules")).rejects.toMatchObject({
      status: 422,
      message: "body.name: Field required",
    });
  });

  it("maps unstructured 403, 404, and 409 responses to actionable errors", async () => {
    vi.stubGlobal(
      "fetch",
      vi.fn()
        .mockResolvedValueOnce(new Response("", { status: 403 }))
        .mockResolvedValueOnce(new Response("", { status: 404 }))
        .mockResolvedValueOnce(new Response("", { status: 409 })),
    );

    await expect(apiRequest("leads")).rejects.toMatchObject({
      status: 403,
      message: "This action is not permitted for the configured workspace.",
    });
    await expect(apiRequest("leads")).rejects.toMatchObject({
      status: 404,
      message: "The requested record could not be found in this workspace.",
    });
    await expect(apiRequest("leads")).rejects.toMatchObject({
      status: 409,
      message: "This change conflicts with the current workspace state.",
    });
  });

  it("omits empty query values", () => {
    expect(getQueryString({ company_name: "Acme", city: "", page: "1" })).toBe(
      "?company_name=Acme&page=1",
    );
  });
});
