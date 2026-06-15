import React from "react";
import { Box, Typography } from "@mui/material";
import { Bar, Line, Doughnut } from "react-chartjs-2";
import { useTheme } from "@mui/material";
import {
  Chart as ChartJS,
  CategoryScale,
  LinearScale,
  PointElement,
  LineElement,
  BarElement,
  ArcElement,
  Title,
  Tooltip,
  Legend,
  Filler,
} from "chart.js";

ChartJS.register(
  CategoryScale, LinearScale, PointElement, LineElement,
  BarElement, ArcElement, Title, Tooltip, Legend, Filler
);

const PALETTE = [
  "#1976d2", "#4caf50", "#f57c00", "#e53935",
  "#7b1fa2", "#0097a7", "#5d4037", "#e91e63",
  "#388e3c", "#1565c0", "#ad1457", "#00695c",
];

function EmptyChart({ height = 350 }) {
  return (
    <Box sx={{ height, display: "flex", alignItems: "center", justifyContent: "center" }}>
      <Typography color="text.secondary" variant="body2">
        Sin datos para la configuración seleccionada
      </Typography>
    </Box>
  );
}

function formatValue(v) {
  if (v === null || v === undefined) return "—";
  return typeof v === "number" ? v.toLocaleString("es-ES", { maximumFractionDigits: 2 }) : v;
}

/**
 * KpiChart
 *
 * Props:
 *   data           — array of { group: string|null, value: number|null }
 *   chartType      — "bar" | "line" | "doughnut"
 *   metric_agg     — string (for tooltip label)
 *   metric_field   — string (for tooltip label)
 *   height         — number (default 350)
 *   onSegmentClick — (index, label, value) => void  (optional drill-down handler)
 */
export default function KpiChart({ data = [], chartType = "bar", metric_agg = "", metric_field = "", height = 350, onSegmentClick }) {
  const theme = useTheme();

  if (!data || data.length === 0) return <EmptyChart height={height} />;

  const hasGroups = data.some((d) => d.group !== null);
  const labels    = hasGroups ? data.map((d) => d.group ?? "—") : ["Total"];
  const values    = hasGroups ? data.map((d) => d.value ?? 0) : [data[0]?.value ?? 0];

  const aggLabel = metric_agg === "count"
    ? "Conteo"
    : `${metric_agg.toUpperCase()} de ${metric_field}`;

  const clickable = typeof onSegmentClick === "function" && hasGroups;
  const handleChartClick = (_event, elements) => {
    if (!clickable || !elements || elements.length === 0) return;
    const idx = elements[0].index;
    onSegmentClick(idx, labels[idx], values[idx]);
  };
  const cursorStyle = clickable ? "pointer" : "default";

  const sharedTooltip = {
    backgroundColor: theme.palette.background.paper,
    titleColor:      theme.palette.text.primary,
    bodyColor:       theme.palette.text.secondary,
    borderColor:     theme.palette.divider,
    borderWidth:     1,
    padding:         10,
    callbacks: {
      label: (ctx) => ` ${aggLabel}: ${formatValue(ctx.parsed?.y ?? ctx.parsed)}`,
    },
  };

  const sharedLegend = {
    display: false,
  };

  // ── BAR ───────────────────────────────────────────────────────────────
  if (chartType === "bar") {
    const chartData = {
      labels,
      datasets: [{
        label: aggLabel,
        data:  values,
        backgroundColor: labels.map((_, i) => PALETTE[i % PALETTE.length] + "cc"),
        borderColor:     labels.map((_, i) => PALETTE[i % PALETTE.length]),
        borderWidth: 1.5,
        borderRadius: 4,
      }],
    };
    const options = {
      responsive: true,
      maintainAspectRatio: false,
      onClick: handleChartClick,
      onHover: (event, elements) => {
        if (event?.native?.target) {
          event.native.target.style.cursor = clickable && elements.length ? "pointer" : cursorStyle;
        }
      },
      plugins: { legend: sharedLegend, tooltip: sharedTooltip },
      scales: {
        x: {
          grid:  { color: theme.palette.divider },
          ticks: { color: theme.palette.text.secondary, font: { size: 11 }, maxRotation: 45 },
        },
        y: {
          grid:  { color: theme.palette.divider },
          ticks: { color: theme.palette.text.secondary, font: { size: 11 } },
        },
      },
    };
    return (
      <Box sx={{ height, position: "relative" }}>
        <Bar data={chartData} options={options} />
      </Box>
    );
  }

  // ── LINE ──────────────────────────────────────────────────────────────
  if (chartType === "line") {
    const chartData = {
      labels,
      datasets: [{
        label: aggLabel,
        data:  values,
        borderColor:     "#1976d2",
        backgroundColor: "rgba(25, 118, 210, 0.10)",
        borderWidth: 2.5,
        pointRadius: values.length > 30 ? 0 : 3,
        pointHoverRadius: 5,
        fill: true,
        tension: 0.4,
      }],
    };
    const options = {
      responsive: true,
      maintainAspectRatio: false,
      interaction: { mode: "index", intersect: false },
      onClick: handleChartClick,
      onHover: (event, elements) => {
        if (event?.native?.target) {
          event.native.target.style.cursor = clickable && elements.length ? "pointer" : cursorStyle;
        }
      },
      plugins: { legend: sharedLegend, tooltip: sharedTooltip },
      scales: {
        x: {
          grid:  { color: theme.palette.divider },
          ticks: { color: theme.palette.text.secondary, font: { size: 11 }, maxRotation: 45 },
        },
        y: {
          grid:  { color: theme.palette.divider },
          ticks: { color: theme.palette.text.secondary, font: { size: 11 } },
        },
      },
    };
    return (
      <Box sx={{ height, position: "relative" }}>
        <Line data={chartData} options={options} />
      </Box>
    );
  }

  // ── DOUGHNUT ──────────────────────────────────────────────────────────
  const chartData = {
    labels,
    datasets: [{
      data:  values,
      backgroundColor: labels.map((_, i) => PALETTE[i % PALETTE.length] + "cc"),
      borderColor:     labels.map((_, i) => PALETTE[i % PALETTE.length]),
      borderWidth: 2,
      hoverOffset: 8,
    }],
  };
  const options = {
    responsive: true,
    maintainAspectRatio: false,
    cutout: "60%",
    onClick: handleChartClick,
    onHover: (event, elements) => {
      if (event?.native?.target) {
        event.native.target.style.cursor = clickable && elements.length ? "pointer" : cursorStyle;
      }
    },
    plugins: {
      legend: {
        display: true,
        position: "bottom",
        labels: {
          usePointStyle: true,
          pointStyleWidth: 12,
          padding: 14,
          font: { size: 11, family: theme.typography.fontFamily },
          color: theme.palette.text.primary,
        },
      },
      tooltip: {
        ...sharedTooltip,
        callbacks: {
          label: (ctx) => {
            const total = ctx.dataset.data.reduce((a, b) => a + b, 0);
            const pct   = total ? Math.round((ctx.parsed / total) * 100) : 0;
            return ` ${ctx.label}: ${formatValue(ctx.parsed)} (${pct}%)`;
          },
        },
      },
    },
  };
  return (
    <Box sx={{ height, position: "relative" }}>
      <Doughnut data={chartData} options={options} />
    </Box>
  );
}
