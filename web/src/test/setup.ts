import "@testing-library/jest-dom";
import React from "react";
import { vi } from "vitest";

if (!window.URL.createObjectURL) {
  window.URL.createObjectURL = () => "blob:mock";
}

vi.mock("plotly.js-dist-min", () => ({ default: {} }));

vi.mock("react-plotly.js/factory", () => ({
  default: () => {
    return function MockPlot(props: Record<string, unknown>) {
      return React.createElement("div", {
        "data-testid": "mock-plotly",
        "data-traces": JSON.stringify((props.data as unknown[])?.length ?? 0),
      });
    };
  },
}));
