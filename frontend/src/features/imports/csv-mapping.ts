export const MAX_CSV_BYTES = 10 * 1024 * 1024;
export const MAX_CSV_ROWS = 10_000;

export const csvFields = [
  { key: "company.name", label: "Company name", group: "Company" },
  { key: "company.domain", label: "Domain", group: "Company" },
  { key: "company.website", label: "Website", group: "Company" },
  { key: "company.industry", label: "Industry", group: "Company" },
  { key: "company.sub_industry", label: "Sub-industry", group: "Company" },
  { key: "company.employee_count", label: "Employee count", group: "Company" },
  { key: "company.company_size", label: "Company size", group: "Company" },
  { key: "company.country", label: "Country", group: "Company" },
  { key: "company.state", label: "State / region", group: "Company" },
  { key: "company.city", label: "City", group: "Company" },
  { key: "company.address", label: "Address", group: "Company" },
  { key: "company.linkedin_url", label: "Company LinkedIn URL", group: "Company" },
  { key: "company.description", label: "Description", group: "Company" },
  { key: "company.source_record_id", label: "Company source record ID", group: "Company" },
  { key: "contact.first_name", label: "First name", group: "Contact" },
  { key: "contact.last_name", label: "Last name", group: "Contact" },
  { key: "contact.full_name", label: "Full name", group: "Contact" },
  { key: "contact.job_title", label: "Job title", group: "Contact" },
  { key: "contact.department", label: "Department", group: "Contact" },
  { key: "contact.seniority", label: "Seniority", group: "Contact" },
  { key: "contact.business_email", label: "Business email", group: "Contact" },
  { key: "contact.phone_number", label: "Phone number", group: "Contact" },
  { key: "contact.linkedin_url", label: "Contact LinkedIn URL", group: "Contact" },
  { key: "contact.source_record_id", label: "Contact source record ID", group: "Contact" },
] as const;

export type CsvField = (typeof csvFields)[number]["key"];

export function parseCsvHeader(text: string): string[] {
  const headers: string[] = [];
  let value = "";
  let quoted = false;

  for (let index = 0; index < text.length; index += 1) {
    const character = text[index];
    if (quoted) {
      if (character === '"' && text[index + 1] === '"') {
        value += '"';
        index += 1;
      } else if (character === '"') {
        quoted = false;
      } else {
        value += character;
      }
    } else if (character === '"' && value.length === 0) {
      quoted = true;
    } else if (character === ",") {
      headers.push(value.trim());
      value = "";
    } else if (character === "\n" || character === "\r") {
      headers.push(value.trim());
      return headers;
    } else {
      value += character;
    }
  }
  headers.push(value.trim());
  return headers;
}
