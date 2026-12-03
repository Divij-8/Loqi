export class ApiError extends Error {
  constructor(
    public readonly status: number,
    message: string,
    public readonly detail?: unknown,
  ) {
    super(message);
    this.name = "ApiError";
  }
}

function isRecord(value: unknown): value is Record<string, unknown> {
  return typeof value === "object" && value !== null;
}

function detailMessage(detail: unknown): string | undefined {
  if (typeof detail === "string") {
    return detail;
  }
  if (Array.isArray(detail)) {
    const messages = detail.flatMap((item) => {
      if (!isRecord(item) || typeof item.msg !== "string") {
        return [];
      }
      const location = Array.isArray(item.loc)
        ? item.loc
            .filter((part): part is string => typeof part === "string")
            .join(".")
        : "";
      return [location ? `${location}: ${item.msg}` : item.msg];
    });
    return messages.length > 0 ? messages.join("; ") : undefined;
  }
  if (isRecord(detail)) {
    const messages = Object.values(detail)
      .flatMap((value) => (Array.isArray(value) ? value : [value]))
      .filter((value): value is string => typeof value === "string");
    return messages.length > 0 ? messages.join("; ") : undefined;
  }
  return undefined;
}

function responseMessage(status: number, detail: unknown): string {
  const backendMessage = detailMessage(detail);
  if (backendMessage) {
    return backendMessage;
  }
  switch (status) {
    case 401:
      return "The configured workspace API key is missing, invalid, or revoked.";
    case 403:
      return "This action is not permitted for the configured workspace.";
    case 404:
      return "The requested record could not be found in this workspace.";
    case 409:
      return "This change conflicts with the current workspace state.";
    case 422:
      return "Some fields need attention before this request can be completed.";
    default:
      return status >= 500
        ? "The Loqi API is temporarily unavailable. Try again."
        : "The request could not be completed.";
  }
}

export async function apiRequest<T>(
  path: string,
  init: RequestInit = {},
): Promise<T> {
  const normalizedPath = path.replace(/^\/+/, "");
  const headers = new Headers(init.headers);
  const isFormData = typeof FormData !== "undefined" && init.body instanceof FormData;

  if (init.body && !isFormData && !headers.has("Content-Type")) {
    headers.set("Content-Type", "application/json");
  }

  const response = await fetch(`/api/loqi/${normalizedPath}`, {
    ...init,
    headers,
    cache: "no-store",
  });

  if (response.status === 204) {
    return undefined as T;
  }

  const contentType = response.headers.get("content-type") ?? "";
  const payload: unknown = contentType.includes("application/json")
    ? await response.json()
    : await response.text();

  if (!response.ok) {
    const detail = isRecord(payload) ? payload.detail : payload;
    throw new ApiError(
      response.status,
      responseMessage(response.status, detail),
      detail,
    );
  }

  return payload as T;
}

export function getQueryString(values: Record<string, string | undefined>): string {
  const params = new URLSearchParams();
  for (const [key, value] of Object.entries(values)) {
    if (value) {
      params.set(key, value);
    }
  }
  const query = params.toString();
  return query ? `?${query}` : "";
}
