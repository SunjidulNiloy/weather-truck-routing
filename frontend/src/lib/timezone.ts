import { createContext, useContext } from "react";

/**
 * The time zone every trip time is shown in: the origin's, once a plan is
 * loaded. Undefined means the browser's own zone (used before any plan).
 */
export const TimeZoneContext = createContext<string | undefined>(undefined);

export const useTimeZone = () => useContext(TimeZoneContext);

/** "America/Chicago" -> "Chicago" */
export const zoneCity = (tz: string) => tz.split("/").pop()!.replace(/_/g, " ");
