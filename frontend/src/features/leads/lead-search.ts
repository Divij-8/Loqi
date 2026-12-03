import type { LeadSearchResponse } from "@/lib/api/types";
import { ApiError, apiRequest } from "@/lib/api/client";

export type LeadFilters = {
  company_name: string;
  domain: string;
  industry: string;
  country: string;
  state: string;
  city: string;
  company_size: string;
  contact_name: string;
  email: string;
  job_title: string;
  department: string;
  lead_status: string;
  data_source_id: string;
  created_from: string;
  created_to: string;
  updated_from: string;
  updated_to: string;
  custom_field_entity: string;
  custom_field_key: string;
  custom_field_value: string;
  page_size: string;
  sort_by: string;
  sort_order: string;
};

export const initialLeadFilters: LeadFilters = {
  company_name: "",
  domain: "",
  industry: "",
  country: "",
  state: "",
  city: "",
  company_size: "",
  contact_name: "",
  email: "",
  job_title: "",
  department: "",
  lead_status: "",
  data_source_id: "",
  created_from: "",
  created_to: "",
  updated_from: "",
  updated_to: "",
  custom_field_entity: "",
  custom_field_key: "",
  custom_field_value: "",
  page_size: "25",
  sort_by: "created_at",
  sort_order: "desc",
};

function toIsoDateTime(value: string): string {
  return value ? new Date(value).toISOString() : "";
}

export function buildLeadSearchUrl(filters: LeadFilters, page: number): string {
  const parameters = new URLSearchParams();
  parameters.set("page", String(page));
  parameters.set("page_size", filters.page_size || "25");
  parameters.set("sort_by", filters.sort_by || "created_at");
  parameters.set("sort_order", filters.sort_order || "desc");

  for (const [key, value] of Object.entries(filters)) {
    if (
      !value ||
      ["page_size", "sort_by", "sort_order"].includes(key)
    ) {
      continue;
    }
    if (key === "created_from" || key === "created_to" || key === "updated_from" || key === "updated_to") {
      parameters.set(key, toIsoDateTime(value));
    } else {
      parameters.set(key, value);
    }
  }

  return `leads?${parameters.toString()}`;
}

export async function searchLeads(
  filters: LeadFilters,
  page: number,
  signal?: AbortSignal,
): Promise<LeadSearchResponse> {
  const hasCustomFieldFilter = [
    filters.custom_field_entity,
    filters.custom_field_key,
    filters.custom_field_value,
  ].some(Boolean);
  if (
    hasCustomFieldFilter &&
    ![
      filters.custom_field_entity,
      filters.custom_field_key,
      filters.custom_field_value,
    ].every(Boolean)
  ) {
    throw new ApiError(
      422,
      "Custom field entity, key, and value must be provided together.",
    );
  }
  return apiRequest<LeadSearchResponse>(buildLeadSearchUrl(filters, page), {
    signal,
  });
}
