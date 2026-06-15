import React, { useEffect, useState, useCallback } from "react";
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
import { Line, Bar, Doughnut } from "react-chartjs-2";
import {
  Box,
  Typography,
  Grid,
  Paper,
  Card,
  CardContent,
  CircularProgress,
  Alert,
  Stack,
  Divider,
  Chip,
  TextField,
  Autocomplete,
  useTheme,
} from "@mui/material";
import UploadFileIcon      from "@mui/icons-material/UploadFile";
import CheckCircleIcon     from "@mui/icons-material/CheckCircle";
import ErrorOutlineIcon    from "@mui/icons-material/ErrorOutline";
import TimerOutlinedIcon   from "@mui/icons-material/TimerOutlined";
import TableRowsIcon       from "@mui/icons-material/TableRows";
import HourglassEmptyIcon  from "@mui/icons-material/HourglassEmpty";
import HistoryIcon         from "@mui/icons-material/History";

import {
  apiGetStats,
  apiGetTimeline,
  apiGetErrorStats,
  apiGetFieldErrors,
  apiGetSchemas,
  apiGetTableMeta,
} from "../../services/api";

ChartJS.register(
  CategoryScale, LinearScale, PointElement, LineElement,
  BarElement, ArcElement, Title, Tooltip, Legend, Filler
);

const ERROR_PALETTE = [
  "#0891b2", "#e53935", "#7b1fa2", "#f57c00",
  "#0097a7", "#388e3c", "#5d4037", "#e91e63",
];

const FIELD_PALETTE = [
  "#f57c00", "#0097a7", "#7b1fa2", "#e53935",
  "#388e3c", "#0891b2", "#5d4037", "#e91e63",
];

// ── KPI Card ──────────────────────────────────────────────────────────────────

function KpiCard({ label, value, icon, color = "primary.main", subtitle }) {
  return (
    <Card elevation={3} sx={{ height: "100%", borderRadius: 2 }}>
      <CardContent sx={{ p: 2.5 }}>
        <Stack direction="row" alignItems="flex-start" justifyContent="space-between">
          <Box>
            <Typography variant="body2" color="text.secondary" gutterBottom>
              {label}
            </Typography>
            <Typography variant="h4" fontWeight="bold" color={color} sx={{ lineHeight: 1.1 }}>
              {value ?? "—"}
            </Typography>
            {subtitle && (
              <Typography variant="caption" color="text.secondary" sx={{ mt: 0.5, display: "block" }}>
                {subtitle}
              </Typography>
            )}
          </Box>
          <Box sx={{ color, opacity: 0.65, mt: 0.5 }}>{icon}</Box>
        </Stack>
      </CardContent>
    </Card>
  );
}

// ── Table metadata cards ──────────────────────────────────────────────

function TableMetaCards({ meta }) {
  if (!meta) return null;
  return (
    <Box sx={{ mb: 3 }}>
      <Typography variant="subtitle2" color="text.secondary" sx={{ mb: 1 }}>
        Filas en tabla <strong>{meta.table_name}</strong>
      </Typography>
      <Grid container spacing={2}>
        <Grid item xs={12} sm={4}>
          <KpiCard
            label="Filas activas"
            value={(meta.row_count_active ?? 0).toLocaleString("es-ES")}
            icon={<TableRowsIcon fontSize="large" />}
            color="success.main"
            subtitle="estado actual de la tabla"
          />
        </Grid>
        <Grid item xs={12} sm={4}>
          <KpiCard
            label="En staging"
            value={(meta.row_count_staging ?? 0).toLocaleString("es-ES")}
            icon={<HourglassEmptyIcon fontSize="large" />}
            color="warning.main"
            subtitle="pendientes de merge"
          />
        </Grid>
        <Grid item xs={12} sm={4}>
          <KpiCard
            label="Históricas"
            value={(meta.row_count_historico ?? 0).toLocaleString("es-ES")}
            icon={<HistoryIcon fontSize="large" />}
            color="text.secondary"
            subtitle="versiones archivadas"
          />
        </Grid>
      </Grid>
    </Box>
  );
}

// ── Empty state ───────────────────────────────────────────────────────────────

function EmptyChart({ message = "Sin datos para el período seleccionado", height = 350 }) {
  return (
    <Box sx={{ height, display: "flex", alignItems: "center", justifyContent: "center" }}>
      <Typography color="text.secondary" variant="body2">{message}</Typography>
    </Box>
  );
}

// ── Chart: Importaciones por día (Line + área) ────────────────────────────────

function TimelineChart({ data }) {
  const theme = useTheme();

  if (!data || data.length === 0) return <EmptyChart height={280} />;

  const labels = data.map((d) => d.date?.slice(5) ?? d.date);

  const chartData = {
    labels,
    datasets: [
      {
        label: "Filas importadas",
        data: data.map((d) => d.rows_imported),
        borderColor: "#0d9488",
        backgroundColor: "rgba(13, 148, 136, 0.12)",
        borderWidth: 2.5,
        pointRadius: data.length > 30 ? 0 : 3,
        pointHoverRadius: 5,
        fill: true,
        tension: 0.4,
        yAxisID: "yRows",
      },
      {
        label: "Importaciones",
        data: data.map((d) => d.jobs),
        borderColor: "#06b6d4",
        backgroundColor: "rgba(6, 182, 212, 0.10)",
        borderWidth: 2,
        pointRadius: data.length > 30 ? 0 : 3,
        pointHoverRadius: 5,
        fill: true,
        tension: 0.4,
        yAxisID: "yJobs",
      },
    ],
  };

  const options = {
    responsive: true,
    maintainAspectRatio: false,
    interaction: { mode: "index", intersect: false },
    plugins: {
      legend: {
        position: "top",
        align: "start",
        labels: {
          usePointStyle: true,
          pointStyleWidth: 12,
          font: { size: 12, family: theme.typography.fontFamily },
          color: theme.palette.text.primary,
        },
      },
      tooltip: {
        backgroundColor: theme.palette.background.paper,
        titleColor: theme.palette.text.primary,
        bodyColor: theme.palette.text.secondary,
        borderColor: theme.palette.divider,
        borderWidth: 1,
        padding: 10,
        callbacks: {
          title: (items) => `Día: ${items[0]?.label}`,
        },
      },
    },
    scales: {
      x: {
        grid: { color: theme.palette.divider },
        ticks: { color: theme.palette.text.secondary, font: { size: 11 }, maxRotation: 45 },
      },
      yRows: {
        type: "linear",
        position: "left",
        grid: { color: theme.palette.divider },
        ticks: { color: "#0d9488", font: { size: 11 }, precision: 0 },
        title: { display: true, text: "Filas", color: "#0d9488", font: { size: 11 } },
      },
      yJobs: {
        type: "linear",
        position: "right",
        grid: { drawOnChartArea: false },
        ticks: { color: "#06b6d4", font: { size: 11 }, precision: 0 },
        title: { display: true, text: "Importaciones", color: "#06b6d4", font: { size: 11 } },
      },
    },
  };

  return (
    <Box sx={{ height: 280, position: "relative" }}>
      <Line data={chartData} options={options} />
    </Box>
  );
}

// ── Chart: Estado de trabajos (Doughnut) ──────────────────────────────────────

function StatusDoughnutChart({ overview }) {
  const theme = useTheme();

  const values = [
    overview?.completed_jobs  ?? 0,
    overview?.failed_jobs     ?? 0,
    overview?.cancelled_jobs  ?? 0,
  ];
  if (values.every((v) => v === 0)) return <EmptyChart message="Sin importaciones aún" height={260} />;

  const chartData = {
    labels: ["Completados", "Fallidos", "Cancelados"],
    datasets: [
      {
        data: values,
        backgroundColor: ["#4caf50", "#f44336", "#9e9e9e"],
        hoverBackgroundColor: ["#43a047", "#e53935", "#757575"],
        borderColor: theme.palette.background.paper,
        borderWidth: 3,
        hoverOffset: 8,
      },
    ],
  };

  const options = {
    responsive: true,
    maintainAspectRatio: false,
    cutout: "62%",
    plugins: {
      legend: {
        position: "bottom",
        labels: {
          usePointStyle: true,
          pointStyleWidth: 12,
          padding: 16,
          font: { size: 12, family: theme.typography.fontFamily },
          color: theme.palette.text.primary,
        },
      },
      tooltip: {
        backgroundColor: theme.palette.background.paper,
        titleColor: theme.palette.text.primary,
        bodyColor: theme.palette.text.secondary,
        borderColor: theme.palette.divider,
        borderWidth: 1,
        callbacks: {
          label: (ctx) => {
            const total = ctx.dataset.data.reduce((a, b) => a + b, 0);
            const pct   = total ? Math.round((ctx.parsed / total) * 100) : 0;
            return ` ${ctx.label}: ${ctx.parsed} (${pct}%)`;
          },
        },
      },
    },
  };

  return (
    <Box sx={{ height: 260, position: "relative" }}>
      <Doughnut data={chartData} options={options} />
    </Box>
  );
}

// ── Chart: Errores por tipo (Bar horizontal) ──────────────────────────────────

function ErrorBarChart({ data }) {
  const theme = useTheme();

  if (!data || data.length === 0) return <EmptyChart message="Sin errores en el período" height={260} />;

  const topErrors = data.slice(0, 6);

  const chartData = {
    labels: topErrors.map((e) => e.error_code),
    datasets: [
      {
        label: "Ocurrencias",
        data: topErrors.map((e) => e.count),
        backgroundColor: topErrors.map((_, i) => ERROR_PALETTE[i % ERROR_PALETTE.length] + "cc"),
        borderColor:     topErrors.map((_, i) => ERROR_PALETTE[i % ERROR_PALETTE.length]),
        borderWidth: 1.5,
        borderRadius: 4,
        borderSkipped: false,
      },
    ],
  };

  const options = {
    responsive: true,
    maintainAspectRatio: false,
    indexAxis: "y",
    plugins: {
      legend: { display: false },
      tooltip: {
        backgroundColor: theme.palette.background.paper,
        titleColor: theme.palette.text.primary,
        bodyColor: theme.palette.text.secondary,
        borderColor: theme.palette.divider,
        borderWidth: 1,
        callbacks: {
          label: (ctx) => ` ${ctx.parsed.x.toLocaleString("es-ES")} ocurrencias`,
        },
      },
    },
    scales: {
      x: {
        grid: { color: theme.palette.divider },
        ticks: { color: theme.palette.text.secondary, font: { size: 11 }, precision: 0 },
      },
      y: {
        grid: { display: false },
        ticks: { color: theme.palette.text.primary, font: { size: 11, family: "monospace" } },
        afterFit: (scale) => { scale.width = Math.max(scale.width, 170); },
      },
    },
  };

  const chartHeight = Math.max(260, Math.min(topErrors.length * 40 + 40, 300));

  return (
    <Box sx={{ height: chartHeight, position: "relative" }}>
      <Bar data={chartData} options={options} />
    </Box>
  );
}

// ── Chart: Errores por campo (barra horizontal) ─────────────────────────

function FieldErrorBarChart({ data }) {
  const theme = useTheme();

  if (!data || data.length === 0) return <EmptyChart message="Sin errores por campo en el período" height={260} />;

  const topFields = data.slice(0, 6);

  const chartData = {
    labels: topFields.map((e) => e.field_name),
    datasets: [
      {
        label: "Errores",
        data: topFields.map((e) => e.count),
        backgroundColor: topFields.map((_, i) => FIELD_PALETTE[i % FIELD_PALETTE.length] + "cc"),
        borderColor:     topFields.map((_, i) => FIELD_PALETTE[i % FIELD_PALETTE.length]),
        borderWidth: 1.5,
        borderRadius: 4,
        borderSkipped: false,
      },
    ],
  };

  const options = {
    responsive: true,
    maintainAspectRatio: false,
    indexAxis: "y",
    plugins: {
      legend: { display: false },
      tooltip: {
        backgroundColor: theme.palette.background.paper,
        titleColor: theme.palette.text.primary,
        bodyColor: theme.palette.text.secondary,
        borderColor: theme.palette.divider,
        borderWidth: 1,
        callbacks: {
          label: (ctx) => ` ${ctx.parsed.x.toLocaleString("es-ES")} errores`,
        },
      },
    },
    scales: {
      x: {
        grid: { color: theme.palette.divider },
        ticks: { color: theme.palette.text.secondary, font: { size: 11 }, precision: 0 },
      },
      y: {
        grid: { display: false },
        ticks: { color: theme.palette.text.primary, font: { size: 11, family: "monospace" } },
        afterFit: (scale) => { scale.width = Math.max(scale.width, 130); },
      },
    },
  };

  const chartHeight = Math.max(260, Math.min(topFields.length * 40 + 40, 300));

  return (
    <Box sx={{ height: chartHeight, position: "relative" }}>
      <Bar data={chartData} options={options} />
    </Box>
  );
}

// ── Main Dashboard ────────────────────────────────────────────────────────────

// Default range: last 30 days up to today (formatted YYYY-MM-DD)
const _today = () => new Date().toISOString().slice(0, 10);
const _daysAgo = (n) => {
  const d = new Date();
  d.setDate(d.getDate() - n);
  return d.toISOString().slice(0, 10);
};

export default function Dashboard() {
  const [dateFrom, setDateFrom]             = useState(_daysAgo(30));
  const [dateTo,   setDateTo]               = useState(_today());
  const [overview, setOverview]             = useState(null);
  const [timeline, setTimeline]             = useState([]);
  const [errorDist, setErrorDist]           = useState([]);
  const [fieldErrors, setFieldErrors]       = useState([]);
  const [loading, setLoading]               = useState(true);
  const [fetchError, setFetchError]         = useState(null);

  // Table selector
  const [schemas, setSchemas]               = useState([]);
  const [selectedSchema, setSelectedSchema] = useState(null);

  // Table row-count metadata
  const [tableMeta, setTableMeta]           = useState(null);

  // Fetch schemas once on mount (no dependency on period)
  useEffect(() => {
    apiGetSchemas()
      .then((data) => setSchemas(data.results ?? data))
      .catch(() => {});
  }, []);

  // Fetch table row-counts when selected schema changes
  useEffect(() => {
    if (!selectedSchema?.table_name) { setTableMeta(null); return; }
    apiGetTableMeta()
      .then((data) => {
        const list  = data.results ?? data;
        const found = list.find((t) => t.table_name === selectedSchema.table_name);
        setTableMeta(found ?? null);
      })
      .catch(() => setTableMeta(null));
  }, [selectedSchema]);

  const load = useCallback(async (from, to, schema) => {
    setLoading(true);
    setFetchError(null);
    const extra = schema ? { template_id: schema.id } : {};
    const dateParams = { date_from: from, date_to: to };
    try {
      const [ov, tl, ed, fe] = await Promise.all([
        apiGetStats(extra),
        apiGetTimeline({ ...dateParams, period: "day", ...extra }),
        apiGetErrorStats({ ...dateParams, ...extra }),
        apiGetFieldErrors({ ...dateParams, ...extra }),
      ]);
      setOverview(ov);
      setTimeline(tl.results || []);
      setErrorDist(ed.results || []);
      setFieldErrors(fe.results || []);
    } catch {
      setFetchError("No se han podido cargar las estadísticas. Comprueba la conexión.");
    } finally {
      setLoading(false);
    }
  }, []);

  useEffect(() => {
    if (!dateFrom || !dateTo) return;
    load(dateFrom, dateTo, selectedSchema);
  }, [dateFrom, dateTo, selectedSchema, load]);

  if (loading) {
    return (
      <Box sx={{ textAlign: "center", py: 10 }}>
        <CircularProgress size={52} />
        <Typography sx={{ mt: 2 }} color="text.secondary">
          Cargando estadísticas…
        </Typography>
      </Box>
    );
  }

  if (fetchError) {
    return <Alert severity="error" sx={{ mt: 2 }}>{fetchError}</Alert>;
  }

  const totalErrors      = errorDist.reduce((s, e) => s + e.count, 0);
  const totalFieldErrors = fieldErrors.reduce((s, e) => s + e.count, 0);

  return (
    <Box>
      {/* ── Header ──────────────────────────────────────────────────── */}
      <Stack
        direction="row"
        justifyContent="space-between"
        alignItems="center"
        sx={{ mb: 3 }}
        flexWrap="wrap"
        gap={1.5}
      >
        <Typography variant="h5" fontWeight="bold">
          Dashboard de importaciones
        </Typography>

        <Stack direction="row" alignItems="center" gap={1.5} flexWrap="wrap">
          {/* Table selector */}
          <Autocomplete
            options={schemas}
            getOptionLabel={(s) => `${s.name} (${s.table_name})`}
            value={selectedSchema}
            onChange={(_, val) => setSelectedSchema(val)}
            size="small"
            sx={{ minWidth: 260 }}
            renderInput={(params) => (
              <TextField
                {...params}
                label="Filtrar por tabla"
                placeholder="Global (todas)"
              />
            )}
            isOptionEqualToValue={(o, v) => o.id === v.id}
            clearOnEscape
            noOptionsText="Sin esquemas definidos"
          />

          <TextField
            type="date"
            size="small"
            label="Desde"
            value={dateFrom}
            onChange={(e) => setDateFrom(e.target.value)}
            InputLabelProps={{ shrink: true }}
            inputProps={{ max: dateTo }}
            sx={{ width: 160 }}
          />
          <TextField
            type="date"
            size="small"
            label="Hasta"
            value={dateTo}
            onChange={(e) => setDateTo(e.target.value)}
            InputLabelProps={{ shrink: true }}
            inputProps={{ min: dateFrom, max: _today() }}
            sx={{ width: 160 }}
          />
        </Stack>
      </Stack>

      {/* ── Selected table badge ─────────────────────────────────────── */}
      {selectedSchema && (
        <Box sx={{ mb: 2 }}>
          <Chip
            label={`Vista filtrada: ${selectedSchema.name} (${selectedSchema.table_name})`}
            color="primary"
            variant="outlined"
            size="small"
            onDelete={() => setSelectedSchema(null)}
          />
        </Box>
      )}

      {/* ── KPI Cards (global or filtered) ───────────────────────────── */}
      <Grid container spacing={2} sx={{ mb: 3 }}>
        <Grid item xs={12} sm={6} lg={3}>
          <KpiCard
            label="Importaciones Totales"
            value={overview?.total_jobs ?? 0}
            icon={<UploadFileIcon fontSize="large" />}
            color="primary.main"
            subtitle={`${overview?.completed_jobs ?? 0} completados · ${overview?.failed_jobs ?? 0} fallidos`}
          />
        </Grid>
        <Grid item xs={12} sm={6} lg={3}>
          <KpiCard
            label="Filas importadas"
            value={(overview?.total_rows_imported ?? 0).toLocaleString("es-ES")}
            icon={<CheckCircleIcon fontSize="large" />}
            color="success.main"
            subtitle={`${overview?.active_templates ?? 0} esquemas activos`}
          />
        </Grid>
        <Grid item xs={12} sm={6} lg={3}>
          <KpiCard
            label="Tasa de error media"
            value={`${overview?.avg_error_rate_pct ?? 0} %`}
            icon={<ErrorOutlineIcon fontSize="large" />}
            color={(overview?.avg_error_rate_pct ?? 0) > 10 ? "error.main" : "success.main"}
            subtitle={(overview?.avg_error_rate_pct ?? 0) > 10 ? "Por encima del umbral" : "Dentro del umbral"}
          />
        </Grid>
        <Grid item xs={12} sm={6} lg={3}>
          <KpiCard
            label="Duración media"
            value={`${overview?.avg_duration_seconds ?? 0} s`}
            icon={<TimerOutlinedIcon fontSize="large" />}
            color="text.primary"
            subtitle="por importación completada"
          />
        </Grid>
      </Grid>

      {/* ── Table row-count metadata (only when table selected) ── */}
      <TableMetaCards meta={tableMeta} />

      {/* ── Timeline: ancho completo ─────────────────────────────────── */}
      <Paper elevation={2} sx={{ p: 2.5, borderRadius: 2, mb: 3 }}>
        <Typography variant="subtitle1" fontWeight="bold">
          Importaciones por día
        </Typography>
        <Typography variant="caption" color="text.secondary">
          Importaciones lanzadas y filas importadas en el período
        </Typography>
        <Box sx={{ mt: 1 }}>
          <TimelineChart data={timeline} />
        </Box>
      </Paper>

      {/* ── Charts de error: dos columnas 50/50 a ancho completo ── */}
      <Box
        sx={{
          display: "grid",
          gridTemplateColumns: { xs: "1fr", md: "1fr 1fr" },
          gap: 2,
          width: "100%",
          alignItems: "stretch",
        }}
      >
        {/* Errores por tipo */}
        <Paper elevation={2} sx={{ p: 2.5, borderRadius: 2, display: "flex", flexDirection: "column" }}>
          <Stack direction="row" justifyContent="space-between" alignItems="flex-start" flexWrap="wrap" gap={1}>
            <Box>
              <Typography variant="subtitle1" fontWeight="bold">
                Errores por tipo
              </Typography>
              <Typography variant="caption" color="text.secondary">
                Top {Math.min(errorDist.length, 6)} códigos más frecuentes
              </Typography>
            </Box>
            {totalErrors > 0 && (
              <Chip
                label={`${totalErrors.toLocaleString("es-ES")} errores`}
                size="small"
                color="error"
                variant="outlined"
              />
            )}
          </Stack>
          <Divider sx={{ my: 1.5 }} />
          <ErrorBarChart data={errorDist} />
        </Paper>

        {/* Errores por campo */}
        <Paper elevation={2} sx={{ p: 2.5, borderRadius: 2, display: "flex", flexDirection: "column" }}>
          <Stack direction="row" justifyContent="space-between" alignItems="flex-start" flexWrap="wrap" gap={1}>
            <Box>
              <Typography variant="subtitle1" fontWeight="bold">
                Errores por campo
              </Typography>
              <Typography variant="caption" color="text.secondary">
                Top {Math.min(fieldErrors.length, 6)} campos con más errores
              </Typography>
            </Box>
            {totalFieldErrors > 0 && (
              <Chip
                label={`${totalFieldErrors.toLocaleString("es-ES")} errores`}
                size="small"
                color="warning"
                variant="outlined"
              />
            )}
          </Stack>
          <Divider sx={{ my: 1.5 }} />
          <FieldErrorBarChart data={fieldErrors} />
        </Paper>
      </Box>
    </Box>
  );
}
