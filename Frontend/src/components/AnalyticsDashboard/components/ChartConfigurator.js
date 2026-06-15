import React from "react";
import {
  Box,
  Stack,
  Typography,
  Autocomplete,
  TextField,
  Select,
  MenuItem,
  FormControl,
  InputLabel,
  ToggleButton,
  ToggleButtonGroup,
  Tooltip,
} from "@mui/material";
import BarChartIcon    from "@mui/icons-material/BarChart";
import ShowChartIcon   from "@mui/icons-material/ShowChart";
import PieChartIcon    from "@mui/icons-material/PieChart";

const NUMERIC_TYPES = new Set(["integer", "decimal", "latitude", "longitude"]);
const DATE_TYPES    = new Set(["date", "datetime"]);

const AGG_OPTIONS = [
  { value: "sum",   label: "Suma" },
  { value: "avg",   label: "Media" },
  { value: "count", label: "Conteo de filas" },
  { value: "min",   label: "Mínimo" },
  { value: "max",   label: "Máximo" },
];

const PERIOD_OPTIONS = [
  { value: "day",   label: "Por día" },
  { value: "week",  label: "Por semana" },
  { value: "month", label: "Por mes" },
];

/**
 * ChartConfigurator
 *
 * Props:
 *   fields   — array of { name: string, type: string }
 *   config   — { metric_field, metric_agg, group_field, group_period, chart_type, limit }
 *   onChange — (patch) => void — merges patch into config
 */
export default function ChartConfigurator({ fields = [], config, onChange }) {
  const {
    metric_field = "",
    metric_agg   = "sum",
    group_field  = "",
    group_period = "month",
    chart_type   = "bar",
    limit        = 20,
  } = config ?? {};

  const numericFields = fields.filter((f) => NUMERIC_TYPES.has(f.type));
  const groupType     = fields.find((f) => f.name === group_field)?.type ?? "";
  const groupIsDate   = DATE_TYPES.has(groupType);

  const metricLabel = (f) => {
    const typeTag = NUMERIC_TYPES.has(f.type) ? "" : ` (${f.type})`;
    return `${f.name}${typeTag}`;
  };

  return (
    <Box>
      <Typography variant="subtitle2" fontWeight="bold" sx={{ mb: 1.5 }}>
        Configuración del gráfico
      </Typography>

      <Stack spacing={2}>
        {/* Metric field */}
        <Autocomplete
          options={numericFields}
          getOptionLabel={(f) => (typeof f === "string" ? f : metricLabel(f))}
          value={numericFields.find((f) => f.name === metric_field) ?? null}
          onChange={(_, val) => onChange({ metric_field: val?.name ?? "", metric_agg: metric_agg === "count" ? "count" : metric_agg })}
          size="small"
          disabled={metric_agg === "count"}
          renderInput={(params) => (
            <TextField
              {...params}
              label="Campo métrica"
              placeholder={metric_agg === "count" ? "No aplica (conteo)" : "Selecciona campo numérico"}
            />
          )}
          isOptionEqualToValue={(o, v) => o.name === v.name}
          noOptionsText="Sin campos numéricos"
        />

        {/* Aggregation */}
        <FormControl size="small" fullWidth>
          <InputLabel>Agregación</InputLabel>
          <Select
            value={metric_agg}
            label="Agregación"
            onChange={(e) => {
              const agg = e.target.value;
              onChange({ metric_agg: agg, metric_field: agg === "count" ? "" : metric_field });
            }}
          >
            {AGG_OPTIONS.map((o) => (
              <MenuItem key={o.value} value={o.value}>
                {o.label}
              </MenuItem>
            ))}
          </Select>
        </FormControl>

        {/* Group by field */}
        <Autocomplete
          options={fields}
          getOptionLabel={(f) => (typeof f === "string" ? f : `${f.name} (${f.type})`)}
          value={fields.find((f) => f.name === group_field) ?? null}
          onChange={(_, val) => onChange({ group_field: val?.name ?? "", group_period: "month" })}
          size="small"
          renderInput={(params) => (
            <TextField {...params} label="Agrupar por" placeholder="Sin agrupación (valor total)" />
          )}
          isOptionEqualToValue={(o, v) => o.name === v.name}
          noOptionsText="Sin campos disponibles"
          clearOnEscape
        />

        {/* Period (only for date/datetime group fields) */}
        {groupIsDate && (
          <FormControl size="small" fullWidth>
            <InputLabel>Período</InputLabel>
            <Select
              value={group_period}
              label="Período"
              onChange={(e) => onChange({ group_period: e.target.value })}
            >
              {PERIOD_OPTIONS.map((o) => (
                <MenuItem key={o.value} value={o.value}>
                  {o.label}
                </MenuItem>
              ))}
            </Select>
          </FormControl>
        )}

        {/* Chart type */}
        <Box>
          <Typography variant="caption" color="text.secondary" sx={{ mb: 0.5, display: "block" }}>
            Tipo de gráfico
          </Typography>
          <ToggleButtonGroup
            value={chart_type}
            exclusive
            onChange={(_, val) => val && onChange({ chart_type: val })}
            size="small"
            color="primary"
            fullWidth
          >
            <Tooltip title="Barras">
              <ToggleButton value="bar">
                <BarChartIcon fontSize="small" />
              </ToggleButton>
            </Tooltip>
            <Tooltip title="Línea">
              <ToggleButton value="line" disabled={!group_field}>
                <ShowChartIcon fontSize="small" />
              </ToggleButton>
            </Tooltip>
            <Tooltip title="Tarta">
              <ToggleButton value="doughnut">
                <PieChartIcon fontSize="small" />
              </ToggleButton>
            </Tooltip>
          </ToggleButtonGroup>
        </Box>

        {/* Limit */}
        <TextField
          size="small"
          type="number"
          label="Máx. grupos"
          value={limit}
          onChange={(e) => {
            const v = Math.min(Math.max(1, parseInt(e.target.value, 10) || 1), 200);
            onChange({ limit: v });
          }}
          inputProps={{ min: 1, max: 200 }}
          helperText="Número máximo de grupos a mostrar"
        />
      </Stack>
    </Box>
  );
}
