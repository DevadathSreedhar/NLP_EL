declare module "plotly.js-dist-min" {
  const Plotly: any;
  export default Plotly;
}

declare module "react-plotly.js/factory" {
  import type React from "react";
  export default function createPlotlyComponent(plotly: any): React.ComponentType<any>;
}
