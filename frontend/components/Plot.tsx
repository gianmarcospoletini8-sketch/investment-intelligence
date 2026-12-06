"use client";

// Plotly solo nel browser: il pacchetto ridotto (dist-min) tiene leggero il caricamento.
import dynamic from "next/dynamic";
import type { Config, Data, Layout } from "plotly.js";
import type { CSSProperties } from "react";

export interface ChartProps {
  data: Data[];
  layout?: Partial<Layout>;
  config?: Partial<Config>;
  style?: CSSProperties;
}

const Plot = dynamic(
  async () => {
    const Plotly = (await import("plotly.js-dist-min")).default;
    const createPlotlyComponent = (await import("react-plotly.js/factory")).default;
    return createPlotlyComponent(Plotly);
  },
  { ssr: false, loading: () => <p className="muted small">Caricamento del grafico...</p> },
);

export const FONT = { family: "system-ui, -apple-system, Segoe UI, Roboto, sans-serif", size: 13, color: "#191919" };
export const AXIS = { gridcolor: "#ececea", zerolinecolor: "#d6d6d2", linecolor: "#d6d6d2", tickfont: { color: "#666666" } };
export const SERIES_1 = "#257de0";

export default function Chart(props: ChartProps) {
  return (
    <Plot
      {...props}
      layout={{
        font: FONT,
        paper_bgcolor: "#ffffff",
        plot_bgcolor: "#ffffff",
        margin: { l: 56, r: 16, t: 16, b: 44 },
        hoverlabel: { bgcolor: "#ffffff", bordercolor: "#d6d6d2", font: FONT },
        separators: ",.",
        ...props.layout,
      }}
      config={{ displaylogo: false, responsive: true, locale: "it", ...props.config }}
      style={{ width: "100%", ...props.style }}
      useResizeHandler
    />
  );
}
