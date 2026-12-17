/** Deterministic digit grouping with commas every three digits.
 *
 * The brief's concrete examples (109741 -> 109,741 and 219332 -> 219,332) use
 * thousands grouping, so we implement that manually instead of relying on Intl.
 */
const groupThousands = (digits: string): string =>
  digits.replace(/\B(?=(\d{3})+(?!\d))/g, ",");

export const fmtInt = (value: number): string => {
  const rounded = Math.round(Math.abs(value));
  const body = groupThousands(String(rounded));
  return value < 0 ? `-${body}` : body;
};

/**
 * Integer paise -> rupee string with grouping and decimals only when non-zero.
 *   100000 -> ₹1,000   25000 -> ₹250   6035000 -> ₹60,350   109741 -> ₹1,097.41
 */
export const fmtPaise = (paise: number): string => {
  const rounded = Math.round(paise);
  const sign = rounded < 0 ? "-" : "";
  const abs = Math.abs(rounded);
  const rupees = Math.floor(abs / 100);
  const fraction = abs % 100;
  const body = `₹${sign}${groupThousands(String(rupees))}`;
  return fraction === 0 ? body : `${body}.${String(fraction).padStart(2, "0")}`;
};

/** Plain paise counter without the currency symbol. */
export const fmtPaiseInt = (paise: number): string => `${fmtInt(paise)} paise`;

/** "3 transfers" / "1 transfer". */
export const plural = (count: number, one: string, many = `${one}s`): string =>
  `${fmtInt(count)} ${count === 1 ? one : many}`;

/** First word of a full name, e.g. "Asha Verma" -> "Asha". */
export const firstName = (fullName: string): string => fullName.trim().split(/\s+/)[0] ?? fullName;

/** "2026-12-17T19:46:24.848325+00:00" -> "2026-12-17". */
export const isoDate = (value: string): string => value.slice(0, 10);

/** "2026-12-17T19:46:24.848325+00:00" -> "19:46 UTC". */
export const isoTime = (value: string): string => {
  const match = value.match(/T(\d{2}:\d{2})/);
  return match ? `${match[1]} UTC` : value;
};
