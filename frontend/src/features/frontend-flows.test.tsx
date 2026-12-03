import { render, screen, waitFor } from "@testing-library/react";
import userEvent from "@testing-library/user-event";
import { afterEach, describe, expect, it, vi } from "vitest";
import { AppShell } from "@/components/layout/app-shell";
import { APIKeysPage } from "@/features/api-keys/api-keys-page";
import { ImportPage } from "@/features/imports/import-page";
import { LeadsPage } from "@/features/leads/leads-page";
import { ScoringPage } from "@/features/scoring/scoring-page";
import { ApiError, apiRequest } from "@/lib/api/client";
import type {
  APIKey,
  ImportResult,
  IssuedAPIKey,
  Lead,
  LeadScore,
  LeadSearchResponse,
  ScoringConfiguration,
  ScoringRule,
  Workspace,
} from "@/lib/api/types";

vi.mock("next/navigation", () => ({
  usePathname: () => "/",
}));

vi.mock("@/lib/api/client", async (importOriginal) => {
  const actual = await importOriginal<typeof import("@/lib/api/client")>();
  return { ...actual, apiRequest: vi.fn() };
});

const requestMock = vi.mocked(apiRequest);
const workspace = {
  id: "workspace-1",
  name: "DIIGOO",
  slug: "diigoo",
  created_at: "2025-01-01T00:00:00Z",
} satisfies Workspace;
const lead = {
  id: "lead-1",
  status: "new",
  company: { id: "company-1", name: "Acme", domain: "acme.example" },
  contact: null,
  data_source: null,
  created_at: "2025-01-01T00:00:00Z",
  updated_at: "2025-01-02T00:00:00Z",
} satisfies Lead;
const searchResponse = {
  items: [lead],
  pagination: { page: 1, page_size: 25, total: 1, total_pages: 1 },
} satisfies LeadSearchResponse;
const score = {
  lead_id: lead.id,
  score: 82,
  category: "high",
  qualification_status: "qualified",
  scored_at: "2025-01-02T00:00:00Z",
  stale: false,
  explanation: [],
} satisfies LeadScore;
const importResult = {
  id: "import-1",
  data_source_id: null,
  source_reference: null,
  status: "completed",
  total_records: 1,
  accepted_records: 1,
  rejected_records: 0,
  duplicate_records: 0,
  row_results: [{ row_number: 2, status: "accepted", code: "created", message: "Created", fields: [] }],
  created_at: "2025-01-01T00:00:00Z",
  finished_at: "2025-01-01T00:00:01Z",
} satisfies ImportResult;

afterEach(() => {
  requestMock.mockReset();
  vi.unstubAllGlobals();
  window.sessionStorage.clear();
});

describe("frontend flows", () => {
  it("renders workspace navigation and reflects the authenticated workspace", async () => {
    requestMock.mockResolvedValue(workspace);
    render(<AppShell><main>Overview content</main></AppShell>);

    expect(screen.getByRole("navigation", { name: "Main navigation" })).toBeInTheDocument();
    for (const [label, href] of [
      ["Overview", "/"],
      ["Leads", "/leads"],
      ["Imports", "/imports"],
      ["Scoring", "/scoring"],
      ["API Keys", "/api-keys"],
      ["Settings", "/settings"],
    ]) {
      expect(screen.getByRole("link", { name: label })).toHaveAttribute("href", href);
    }
    await screen.findAllByText("DIIGOO");
  });

  it("applies lead filters through the API and shows the returned score", async () => {
    const user = userEvent.setup();
    requestMock.mockImplementation(async (path) => {
      if (path.startsWith("leads?")) {
        return searchResponse;
      }
      if (path === `leads/${lead.id}/score`) {
        return score;
      }
      throw new Error(`Unexpected API request: ${path}`);
    });
    render(<LeadsPage />);

    await screen.findAllByText("Acme");
    await user.clear(screen.getByLabelText("Company"));
    await user.type(screen.getByLabelText("Company"), "Northwind");
    await user.click(screen.getByRole("button", { name: "Search" }));

    await waitFor(() => {
      expect(requestMock).toHaveBeenCalledWith(
        expect.stringContaining("company_name=Northwind"),
        expect.anything(),
      );
    });
    expect(requestMock.mock.calls.some(([path]) => String(path).includes("workspace_id"))).toBe(false);
    await user.click(screen.getByRole("button", { name: "View" }));
    expect(await screen.findAllByText("82")).toHaveLength(3);
    expect(screen.getByText(/qualified.*Scored/)).toBeInTheDocument();
  });

  it("uploads a mapped CSV and renders actual row outcomes", async () => {
    const user = userEvent.setup();
    requestMock.mockResolvedValue(importResult);
    render(<ImportPage />);

    const csv = new File(["Account,Website\nAcme,acme.example\n"], "companies.csv", {
      type: "text/csv",
    });
    await user.upload(screen.getByLabelText("Choose a CSV file"), csv);
    await screen.findByRole("heading", { name: "Column mapping" });
    await user.selectOptions(screen.getByLabelText("Company name"), "Account");
    await user.selectOptions(
      screen.getByLabelText("Domain", { selector: "select" }),
      "Website",
    );
    await user.click(screen.getByRole("button", { name: "Import CSV" }));

    await screen.findByText("created");
    const [path, init] = requestMock.mock.calls.find(([value]) => value === "imports") ?? [];
    expect(path).toBe("imports");
    expect(init?.method).toBe("POST");
    expect(init?.body).toBeInstanceOf(FormData);
    if (init?.body instanceof FormData) {
      expect(init.body.get("duplicate_policy")).toBe("skip");
      expect(init.body.get("column_mapping")).toContain('"company.name":"Account"');
    }
  });

  it("submits validated scoring thresholds to the Django API", async () => {
    const user = userEvent.setup();
    const configuration = { medium_threshold: 40, high_threshold: 70 } satisfies ScoringConfiguration;
    requestMock.mockImplementation(async (path) => {
      if (path === "scoring/rules") {
        return [] satisfies ScoringRule[];
      }
      if (path === "scoring/configuration") {
        return configuration;
      }
      throw new Error(`Unexpected API request: ${path}`);
    });
    render(<ScoringPage />);

    await screen.findByLabelText("Medium threshold");
    await waitFor(() => {
      expect(requestMock).toHaveBeenCalledTimes(2);
    });
    await screen.findByText("No scoring rules yet");
    const mediumInput = screen.getByLabelText("Medium threshold");
    const highInput = screen.getByLabelText("High threshold");
    await user.clear(mediumInput);
    await user.type(mediumInput, "45");
    await user.clear(highInput);
    await user.type(highInput, "80");
    expect(mediumInput).toHaveValue(45);
    expect(highInput).toHaveValue(80);
    await user.click(screen.getByRole("button", { name: "Save thresholds" }));

    await waitFor(() => {
      expect(requestMock).toHaveBeenCalledWith(
        "scoring/configuration",
        expect.objectContaining({
          method: "PUT",
          body: JSON.stringify({ medium_threshold: 45, high_threshold: 80 }),
        }),
      );
    });
  });

  it("creates a scoring rule through the API without calculating scores in the browser", async () => {
    const user = userEvent.setup();
    const createdRule = {
      id: "rule-1",
      name: "Acme company",
      description: null,
      field: "company.name",
      operator: "equals",
      value: "Acme",
      points: 10,
      priority: 100,
      is_active: true,
      created_at: "2025-01-01T00:00:00Z",
      updated_at: "2025-01-01T00:00:00Z",
    } satisfies ScoringRule;
    requestMock.mockImplementation(async (path, init) => {
      if (path === "scoring/rules" && init?.method === "POST") {
        return createdRule;
      }
      if (path === "scoring/rules") {
        return [] satisfies ScoringRule[];
      }
      if (path === "scoring/configuration") {
        return { medium_threshold: 40, high_threshold: 70 } satisfies ScoringConfiguration;
      }
      throw new Error(`Unexpected API request: ${path}`);
    });
    render(<ScoringPage />);
    await screen.findByText("No scoring rules yet");
    await user.click(screen.getAllByRole("button", { name: "Create first rule" })[0]);
    await user.type(screen.getByLabelText("Rule name"), "Acme company");
    await user.type(screen.getByLabelText("Comparison value"), "Acme");
    await user.click(screen.getByRole("button", { name: "Create rule" }));

    await waitFor(() => {
      expect(requestMock).toHaveBeenCalledWith(
        "scoring/rules",
        expect.objectContaining({
          method: "POST",
          body: JSON.stringify({
            name: "Acme company",
            description: null,
            field: "company.name",
            operator: "equals",
            value: "Acme",
            points: 10,
            priority: 100,
            is_active: true,
          }),
        }),
      );
    });
  });

  it("shows a newly issued API secret once and clears it when the dialog closes", async () => {
    const user = userEvent.setup();
    const createdKey = {
      id: "0123456789abcdef0123456789abcdef",
      name: "JENAI",
      created_at: "2025-01-01T00:00:00Z",
      revoked_at: null,
      api_key: "lq_live_one-time-secret",
    } satisfies IssuedAPIKey;
    requestMock.mockImplementation(async (path, init) => {
      if (path === "workspaces/me/api-keys" && init?.method === "POST") {
        return createdKey;
      }
      if (path === "workspaces/me/api-keys") {
        return [] satisfies APIKey[];
      }
      return createdKey;
    });
    render(<APIKeysPage />);

    await screen.findByText("No keys returned");
    await user.type(screen.getByLabelText("Key name"), "JENAI");
    await user.click(screen.getByRole("button", { name: "Create key" }));

    expect(await screen.findByText(createdKey.api_key)).toBeInTheDocument();
    expect(window.localStorage.getItem("loqi.apiKey")).toBeNull();
    expect(window.sessionStorage.getItem("loqi.apiKey")).toBeNull();
    await user.click(screen.getByRole("button", { name: "Close" }));
    await waitFor(() => {
      expect(screen.queryByText(createdKey.api_key)).not.toBeInTheDocument();
    });
  });

  it("renders the backend authentication error without exposing credentials", async () => {
    requestMock.mockRejectedValue(new ApiError(401, "The configured workspace API key is missing, invalid, or revoked."));
    render(<APIKeysPage />);

    expect(
      await screen.findByText("The configured workspace API key is missing, invalid, or revoked."),
    ).toBeInTheDocument();
    expect(screen.queryByText(/lq_live_/)).not.toBeInTheDocument();
  });
});
