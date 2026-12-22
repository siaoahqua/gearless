const NATIONAL_ID_WEIGHTS = [2, 7, 6, 5, 4, 3, 2];
const NATIONAL_ID_OFFSETS: Record<string, number> = { S: 0, T: 4, F: 0, G: 4, M: 3 };
const NATIONAL_ID_CHECK: Record<string, string> = {
  S: "JZIHGFEDCBA",
  T: "JZIHGFEDCBA",
  F: "XWUTRQPNMLK",
  G: "XWUTRQPNMLK",
  M: "XWUTRQPNJLK",
};
const VRN_WEIGHTS = [9, 4, 5, 4, 3, 2];
const VRN_CHECK = "AZYXUTSRPMLKJHGEDCB";

export type IdentifierType = "person" | "vehicle" | "invalid" | null;

export type IdentifierResult = {
  type: IdentifierType;
  identifierType: string;
  normalized: string;
  message: string;
};

export function normalizeIdentifier(value: string) {
  return String(value || "")
    .toUpperCase()
    .replace(/[\s-]+/g, "");
}

function nationalIdCheckLetter(digits: string, series: string) {
  let total = 0;
  for (let index = 0; index < 7; index += 1) {
    total += Number(digits[index]) * NATIONAL_ID_WEIGHTS[index];
  }
  total += NATIONAL_ID_OFFSETS[series];
  return NATIONAL_ID_CHECK[series][total % 11];
}

function vrnCheckLetter(prefix: string, digits: string) {
  const letters = prefix.slice(-2);
  const letterValues =
    letters.length === 1
      ? [0, letters.charCodeAt(0) - 64]
      : [letters.charCodeAt(0) - 64, letters.charCodeAt(1) - 64];
  const padded = digits.padStart(4, "0");
  let total = 0;
  for (let index = 0; index < 6; index += 1) {
    const value = index < 2 ? letterValues[index] : Number(padded[index - 2]);
    total += value * VRN_WEIGHTS[index];
  }
  return VRN_CHECK[total % 19];
}

export function classifyIdentifier(value: string): IdentifierResult {
  const normalized = normalizeIdentifier(value);
  if (!normalized) {
    return { type: null, identifierType: "", normalized, message: "" };
  }

  const national = /^([STFGM])(\d{7})([A-Z])$/.exec(normalized);
  if (national && nationalIdCheckLetter(national[2], national[1]) === national[3]) {
    const identifierType = national[1] === "S" || national[1] === "T" ? "NRIC" : "FIN";
    return { type: "person", identifierType, normalized, message: identifierType };
  }

  const vrn = /^([A-Z]{1,3})(\d{1,4})([A-Z])$/.exec(normalized);
  if (vrn && vrnCheckLetter(vrn[1], vrn[2]) === vrn[3]) {
    const identifierType = normalized.startsWith("G") ? "Commercial VRN" : "VRN";
    return { type: "vehicle", identifierType, normalized, message: identifierType };
  }

  if (
    /^(19|20)\d{7}[A-Z]$/.test(normalized) ||
    /^[TSR]\d{2}[A-Z]{2}\d{4}[A-Z]$/.test(normalized)
  ) {
    return { type: "person", identifierType: "UEN", normalized, message: "UEN" };
  }
  if (/^\d{8}[A-Z]$/.test(normalized)) {
    return { type: "person", identifierType: "UEN/Workpass", normalized, message: "UEN/Workpass" };
  }
  if (/^\d{9}$/.test(normalized)) {
    return { type: "person", identifierType: "Workpass", normalized, message: "Workpass" };
  }

  if (/^[STFGM]\d{7}[A-Z]$/.test(normalized)) {
    return { type: "invalid", identifierType: "", normalized, message: "Invalid NRIC/FIN checksum" };
  }
  if (/^[A-Z]{1,3}\d{1,4}[A-Z]$/.test(normalized)) {
    return { type: "invalid", identifierType: "", normalized, message: "Invalid VRN checksum" };
  }
  return {
    type: "invalid",
    identifierType: "",
    normalized,
    message: "Invalid NRIC/FIN/UEN/Workpass/VRN",
  };
}
