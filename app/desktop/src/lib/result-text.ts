import type { ResultData } from "./types";

const MAIN_LABELS = [
  "Name",
  "Identifier",
  "Type",
  "Vehicle",
  "Vehicle type",
  "Manufacturer",
  "Model",
  "Last Update",
  "Current Insurer",
  "Current NCD",
  "Renewal NCD",
  "NCD Protection",
  "No. of accidents past 3 years",
  "No. of accidents past 5 years",
  "Total claim amount past 3 years",
  "Total claim amount past 5 years",
  "Claim amount past 3 years",
  "Claim amount past 5 years",
];

export function resultVehicleNumber(data?: ResultData | null) {
  const fields = data?.summary?.fields || [];
  const field = fields.find((item) => item.label === "VRN");
  if (field?.value) return field.value;
  if (data?.search_type === "vehicle") {
    return data.input || data.identifier || data.nric || "";
  }
  return "";
}

export function resultIdentifier(data?: ResultData | null) {
  const fields = data?.summary?.fields || [];
  const field = fields.find((item) => item.label === "Identifier");
  return (
    field?.value ||
    data?.input ||
    data?.identifier ||
    data?.nric ||
    ""
  );
}

export function buildResultText(data?: ResultData | null) {
  if (!data) return "";
  const summary = data.summary || {};
  const fields = summary.fields || [];
  const lines: string[] = [];
  const vrn = resultVehicleNumber(data);
  const identifier = resultIdentifier(data);

  if (vrn) {
    lines.push(`Vehicle number: ${vrn}`);
  } else if (identifier) {
    lines.push(`Identifier: ${identifier}`);
  }

  for (const label of MAIN_LABELS) {
    const field = fields.find((item) => item.label === label);
    if (!field?.value || field.value === "-") continue;
    if (label === "Identifier" && !vrn && field.value === identifier) {
      continue;
    }
    lines.push(`${label}: ${field.value}`);
  }

  for (const group of summary.vehicle_groups || []) {
    const vehicles = group.vehicles || [];
    if (!vehicles.length) continue;
    lines.push("", group.type || "Vehicles");
    for (const vehicle of vehicles) {
      const parts = [
        vehicle.vrn || "-",
        vehicle.insurer || "-",
        `Current NCD ${vehicle.currentNcd || "-"}`,
        `Renewal NCD ${vehicle.renewalNcd || "-"}`,
        `Protection ${vehicle.protection || "-"}`,
      ];
      lines.push(parts.join(" · "));
    }
  }

  return lines.join("\n");
}

export function resultEmailSubject(data?: ResultData | null) {
  const vrn = resultVehicleNumber(data);
  const identifier = resultIdentifier(data);
  return `NCD results for ${vrn || identifier || "vehicle"}`;
}
