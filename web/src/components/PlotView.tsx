import React from "react";
import Plotly from "plotly.js-dist-min";
import createPlotlyComponent from "react-plotly.js/factory";
import { useAppStore } from "../store/useAppStore";

const Plot = createPlotlyComponent(Plotly);

interface PlotViewProps {
  data: Record<string, any>[];
  layout?: Record<string, any>;
  height?: number;
  onClick?: (event: any) => void;
}

export const PlotView: React.FC<PlotViewProps> = ({
  data,
  layout = {},
  height = 360,
  onClick,
}) => {
  const theme = useAppStore((s) => s.theme);
  const isDark = theme === "dark";

  const mergedLayout: Record<string, any> = {
    autosize: true,
    height,
    paper_bgcolor: "rgba(0,0,0,0)",
    plot_bgcolor: isDark ? "rgba(15,23,42,0.45)" : "rgba(248,250,252,0.8)",
    font: {
      family: '"Noto Sans Kannada", Inter, system-ui, sans-serif',
      color: isDark ? "#e2e8f0" : "#0f172a",
      size: 12,
    },
    margin: { t: 28, r: 20, b: 48, l: 60 },
    xaxis: {
      gridcolor: isDark ? "#1e293b" : "#e2e8f0",
      zerolinecolor: isDark ? "#334155" : "#cbd5e1",
      ...(layout.xaxis ?? {}),
    },
    yaxis: {
      gridcolor: isDark ? "#1e293b" : "#e2e8f0",
      zerolinecolor: isDark ? "#334155" : "#cbd5e1",
      ...(layout.yaxis ?? {}),
    },
    legend: {
      orientation: "h",
      y: -0.22,
      ...(layout.legend ?? {}),
    },
    ...layout,
  };

  return (
    <Plot
      data={data}
      layout={mergedLayout}
      useResizeHandler
      style={{ width: "100%", height }}
      config={{
        responsive: true,
        displaylogo: false,
        toImageButtonOptions: { format: "svg", filename: "kobs-chart" },
      }}
      onClick={onClick}
    />
  );
};
