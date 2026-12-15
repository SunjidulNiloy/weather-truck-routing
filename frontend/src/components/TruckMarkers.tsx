import L from "leaflet";
import { useMemo } from "react";
import { Marker, Tooltip } from "react-leaflet";
import { ROUTE_COLORS } from "../lib/risk";
import { positionAt } from "../lib/track";
import type { RouteOption } from "../types";

const icons = new Map<string, L.DivIcon>();
function truckIcon(id: string, selected: boolean): L.DivIcon {
  const key = `${id}-${selected}`;
  if (!icons.has(key)) {
    const size = selected ? 30 : 22;
    icons.set(
      key,
      L.divIcon({
        className: `truck${selected ? " sel" : ""}`,
        html: `<span style="background:${ROUTE_COLORS[id]}">${id}</span>`,
        iconSize: [size, size],
        iconAnchor: [size / 2, size / 2],
      }),
    );
  }
  return icons.get(key)!;
}

/** Where each truck would be at the forecast slider's time. */
export default function TruckMarkers({
  routes,
  hour,
  selectedId,
}: {
  routes: RouteOption[];
  hour: number;
  selectedId: string | null;
}) {
  // At departure every truck sits on the Start pin and would hide it, so the
  // trucks appear once they have left.
  const positions = useMemo(
    () => (hour < 0.25 ? [] : routes.map((r) => ({ r, pos: positionAt(r.track, hour * 3600) }))),
    [routes, hour],
  );
  return (
    <>
      {positions.map(({ r, pos }) =>
        pos ? (
          <Marker
            key={r.id}
            position={pos}
            icon={truckIcon(r.id, r.id === selectedId)}
            zIndexOffset={r.id === selectedId ? 1000 : 500}
            interactive={false}
          >
            <Tooltip>{r.name} truck</Tooltip>
          </Marker>
        ) : null,
      )}
    </>
  );
}
