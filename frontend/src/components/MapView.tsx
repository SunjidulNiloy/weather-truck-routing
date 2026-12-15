import L from "leaflet";
import { useEffect } from "react";
import { MapContainer, Pane, Popup, TileLayer, ZoomControl, useMap } from "react-leaflet";
import type { Checkpoint, HeatVariable, HeatmapResponse, PlanResponse } from "../types";
import HeatmapLayer from "./HeatmapLayer";
import RouteLayers, { CheckpointDetails } from "./RouteLayers";
import TruckMarkers from "./TruckMarkers";

interface Props {
  plan: PlanResponse | null;
  selectedId: string | null;
  onSelect: (id: string) => void;
  heat: HeatmapResponse | null;
  heatVisible: boolean;
  variable: HeatVariable;
  hour: number;
  focus: { routeId: string; cp: Checkpoint } | null;
  onFocusClose: () => void;
}

function FitToPlan({ plan }: { plan: PlanResponse | null }) {
  const map = useMap();
  useEffect(() => {
    if (!plan) return;
    const bounds = L.latLngBounds(plan.routes.flatMap((r) => r.geometry));
    // On wide screens the forecast panel floats over the bottom of the map.
    const overlay = window.matchMedia("(min-width: 861px)").matches;
    map.flyToBounds(bounds, {
      paddingTopLeft: [30, 30],
      paddingBottomRight: [30, overlay ? 170 : 30],
      duration: 0.8,
    });
  }, [plan, map]);
  return null;
}

function FlyToFocus({ focus }: { focus: Props["focus"] }) {
  const map = useMap();
  useEffect(() => {
    if (focus) map.flyTo([focus.cp.lat, focus.cp.lon], Math.max(map.getZoom(), 8), { duration: 0.6 });
  }, [focus, map]);
  return null;
}

export default function MapView(p: Props) {
  const focusRoute = p.focus && p.plan?.routes.find((r) => r.id === p.focus!.routeId);
  return (
    <MapContainer
      center={[39.5, -98.35]}
      zoom={4}
      zoomSnap={0.25}
      preferCanvas
      zoomControl={false}
      className="map"
      worldCopyJump
    >
      <ZoomControl position="topright" />
      <TileLayer
        url="https://{s}.basemaps.cartocdn.com/rastertiles/voyager/{z}/{x}/{y}{r}.png"
        attribution='&copy; <a href="https://www.openstreetmap.org/copyright">OpenStreetMap</a> &copy; <a href="https://carto.com/attributions">CARTO</a>'
        subdomains="abcd"
        maxZoom={19}
      />
      <Pane name="heat" style={{ zIndex: 350 }} />
      {p.heat && p.heatVisible && <HeatmapLayer heat={p.heat} variable={p.variable} hour={p.hour} />}
      {p.plan && <RouteLayers plan={p.plan} selectedId={p.selectedId} onSelect={p.onSelect} />}
      {p.plan && <TruckMarkers routes={p.plan.routes} hour={p.hour} selectedId={p.selectedId} />}
      <FitToPlan plan={p.plan} />
      <FlyToFocus focus={p.focus} />
      {p.focus && focusRoute && (
        <Popup position={[p.focus.cp.lat, p.focus.cp.lon]} eventHandlers={{ remove: p.onFocusClose }}>
          <CheckpointDetails route={focusRoute} cp={p.focus.cp} />
        </Popup>
      )}
    </MapContainer>
  );
}
