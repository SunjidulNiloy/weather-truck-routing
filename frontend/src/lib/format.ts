export function formatDuration(seconds: number): string {
  const minutes = Math.round(seconds / 60);
  const h = Math.floor(minutes / 60);
  const m = minutes % 60;
  if (h === 0) return `${m} min`;
  if (h < 24) return `${h} h ${String(m).padStart(2, "0")} min`;
  const d = Math.floor(h / 24);
  return `${d} d ${h % 24} h`;
}

export function formatMiles(miles: number): string {
  return `${Math.round(miles).toLocaleString()} mi`;
}

// Trips are US routes, so times use US conventions (12-hour clock) whatever the
// viewer's own locale, and they are shown in a named time zone, normally the
// origin's, never silently in the viewer's.
const LOCALE = "en-US";
const fmtCache = new Map<string, Intl.DateTimeFormat>();
function fmt(opts: Intl.DateTimeFormatOptions, tz?: string): Intl.DateTimeFormat {
  const key = `${tz ?? ""}|${JSON.stringify(opts)}`;
  let f = fmtCache.get(key);
  if (!f) {
    // hour12 would override an explicit hourCycle, so only default to it.
    const clock = opts.hourCycle ? {} : { hour12: true };
    f = new Intl.DateTimeFormat(LOCALE, { ...clock, ...opts, timeZone: tz });
    fmtCache.set(key, f);
  }
  return f;
}

const TIME: Intl.DateTimeFormatOptions = { weekday: "short", hour: "numeric", minute: "2-digit" };
const DATE_TIME: Intl.DateTimeFormatOptions = { ...TIME, month: "short", day: "numeric" };

/** "Wed 12:23 AM" in `tz` (the browser's zone when omitted). */
export const formatTime = (iso: string | Date, tz?: string) => fmt(TIME, tz).format(new Date(iso));

/** "Wed, Dec 16, 3:14 PM CST" in `tz`. */
export const formatDateTime = (iso: string | Date, tz?: string) =>
  fmt({ ...DATE_TIME, timeZoneName: "short" }, tz).format(new Date(iso));

/** Short name of a time zone at a moment: "CST", "MDT", or "GMT+6" where no US name exists. */
export function zoneAbbr(tz?: string, at: Date = new Date()): string {
  const part = fmt({ timeZoneName: "short" }, tz)
    .formatToParts(at)
    .find((p) => p.type === "timeZoneName");
  return part?.value ?? "local time";
}

/** Wall-clock time of `d` in `tz`, as a value for <input type="datetime-local">. */
export function zonedInputValue(d: Date, tz?: string): string {
  const parts = Object.fromEntries(
    fmt({ year: "numeric", month: "2-digit", day: "2-digit", hour: "2-digit", minute: "2-digit", hourCycle: "h23" }, tz)
      .formatToParts(d)
      .map((p) => [p.type, p.value]),
  );
  const hour = parts.hour === "24" ? "00" : parts.hour;
  return `${parts.year}-${parts.month}-${parts.day}T${hour}:${parts.minute}`;
}

export function nextFullHour(now = new Date()): Date {
  const d = new Date(now);
  d.setMinutes(0, 0, 0);
  d.setHours(d.getHours() + 1);
  return d;
}

export const formatWind = (mph: number, gust?: number | null) =>
  gust != null && gust > mph + 3 ? `${Math.round(mph)} (g${Math.round(gust)})` : `${Math.round(mph)}`;

export const formatRate = (v: number) => (v === 0 ? "0" : v < 0.01 ? "<0.01" : v.toFixed(2));
