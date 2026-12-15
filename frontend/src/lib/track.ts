/** Where a truck is `elapsed` seconds after departure, from the route's
 * [elapsed_s, lat, lon] track (rest stops appear as repeated points). */
export function positionAt(track: [number, number, number][], elapsed: number): [number, number] | null {
  if (track.length === 0 || elapsed < 0) return null;
  const last = track[track.length - 1];
  if (elapsed >= last[0]) return [last[1], last[2]]; // arrived: stays at the destination
  let lo = 0;
  let hi = track.length - 1;
  while (hi - lo > 1) {
    const mid = (lo + hi) >> 1;
    if (track[mid][0] <= elapsed) lo = mid;
    else hi = mid;
  }
  const [t0, la0, lo0] = track[lo];
  const [t1, la1, lo1] = track[hi];
  const f = t1 === t0 ? 0 : (elapsed - t0) / (t1 - t0);
  return [la0 + (la1 - la0) * f, lo0 + (lo1 - lo0) * f];
}
