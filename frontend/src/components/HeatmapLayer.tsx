import L from "leaflet";
import { useEffect, useRef } from "react";
import { useMap } from "react-leaflet";
import { renderFrame } from "../lib/heatmap";
import type { HeatVariable, HeatmapResponse } from "../types";

interface Props {
  heat: HeatmapResponse;
  variable: HeatVariable;
  hour: number;
  opacity?: number;
}

const TARGET_PX = 720; // canvas resolution along the longer side

/**
 * Paints the corridor forecast into a <canvas> stretched over the grid's
 * bounds. One pixel per grid cell is drawn first, then scaled up with image
 * smoothing, which gives a continuous field instead of blocky squares.
 * Redrawing a frame takes about a millisecond, so the slider stays at 60 fps.
 */
export default function HeatmapLayer({ heat, variable, hour, opacity = 0.85 }: Props) {
  const map = useMap();
  const canvasRef = useRef<HTMLCanvasElement | null>(null);
  const smallRef = useRef<HTMLCanvasElement | null>(null);
  const frameReq = useRef<number | null>(null);

  // (Re)create the overlay when the grid changes.
  useEffect(() => {
    const { cols, rows, west, east, north, south } = heat.grid;
    const scale = Math.max(1, Math.floor(TARGET_PX / Math.max(cols, rows)));
    const canvas = document.createElement("canvas");
    canvas.width = cols * scale;
    canvas.height = rows * scale;
    canvas.className = "heat-canvas";
    const small = document.createElement("canvas");
    small.width = cols;
    small.height = rows;
    canvasRef.current = canvas;
    smallRef.current = small;
    // SVGOverlay positions and zoom-animates any element over the bounds.
    const layer = L.svgOverlay(canvas as unknown as SVGElement, L.latLngBounds([south, west], [north, east]), {
      pane: "heat",
      interactive: false,
      opacity,
    });
    layer.addTo(map);
    return () => {
      layer.remove();
      canvasRef.current = null;
      smallRef.current = null;
    };
  }, [heat, map, opacity]);

  // Redraw on every slider / variable change, at most once per animation frame.
  useEffect(() => {
    if (frameReq.current != null) cancelAnimationFrame(frameReq.current);
    frameReq.current = requestAnimationFrame(() => {
      frameReq.current = null;
      const canvas = canvasRef.current;
      const small = smallRef.current;
      if (!canvas || !small) return;
      const pixels = renderFrame(heat, variable, hour);
      small.getContext("2d")!.putImageData(new ImageData(pixels, heat.grid.cols, heat.grid.rows), 0, 0);
      const ctx = canvas.getContext("2d")!;
      ctx.clearRect(0, 0, canvas.width, canvas.height);
      ctx.imageSmoothingEnabled = true;
      ctx.imageSmoothingQuality = "high";
      ctx.drawImage(small, 0, 0, canvas.width, canvas.height);
    });
  }, [heat, variable, hour]);

  return null;
}
