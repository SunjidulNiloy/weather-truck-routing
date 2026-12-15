import { createContext, useContext } from "react";

/**
 * The time zone every trip time is shown in: the origin's, once a plan is
 * loaded. Undefined means the browser's own zone (used before any plan).
 */
export const TimeZoneContext = createContext<string | undefined>(undefined);

export const useTimeZone = () => useContext(TimeZoneContext);

/** The zone's everyday name, like "Central Time", or its id if the browser has none. */
export function zoneName(tz: string): string {
  try {
    const part = new Intl.DateTimeFormat("en-US", { timeZone: tz, timeZoneName: "longGeneric" })
      .formatToParts(new Date())
      .find((p) => p.type === "timeZoneName");
    if (part) return part.value;
  } catch {
    // Older browsers lack "longGeneric".
  }
  return tz;
}

/**
 * What to call the origin's local time: the origin's own city from its label
 * ("Dallas, Texas, United States" -> "Dallas"), or the zone's name when the
 * label gives none. Never a city taken from the zone id, which is usually a
 * different place.
 */
export function originPlaceName(label: string | undefined, tz: string): string {
  const city = (label ?? "").split(",")[0].trim();
  return /[a-z]/i.test(city) ? city : zoneName(tz);
}
