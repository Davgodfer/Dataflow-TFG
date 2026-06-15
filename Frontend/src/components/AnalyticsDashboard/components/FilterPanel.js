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
  IconButton,
  Button,
  Tooltip,
  Divider,
} from "@mui/material";
import AddIcon    from "@mui/icons-material/Add";
import DeleteIcon from "@mui/icons-material/Delete";

// Operators available per field type
const TYPE_OPS = {
  string:    [
    { value: "exact",      label: "Igual a" },
    { value: "contains",   label: "Contiene" },
    { value: "startswith", label: "Empieza por" },
    { value: "endswith",   label: "Termina en" },
  ],
  integer:   [
    { value: "exact",   label: "Igual a" },
    { value: "gt",      label: "Mayor que" },
    { value: "gte",     label: "Mayor o igual" },
    { value: "lt",      label: "Menor que" },
    { value: "lte",     label: "Menor o igual" },
    { value: "between", label: "Entre" },
  ],
  decimal:   [
    { value: "exact",   label: "Igual a" },
    { value: "gt",      label: "Mayor que" },
    { value: "gte",     label: "Mayor o igual" },
    { value: "lt",      label: "Menor que" },
    { value: "lte",     label: "Menor o igual" },
    { value: "between", label: "Entre" },
  ],
  latitude:  [
    { value: "exact",   label: "Igual a" },
    { value: "gte",     label: "Mayor o igual" },
    { value: "lte",     label: "Menor o igual" },
    { value: "between", label: "Entre" },
  ],
  longitude: [
    { value: "exact",   label: "Igual a" },
    { value: "gte",     label: "Mayor o igual" },
    { value: "lte",     label: "Menor o igual" },
    { value: "between", label: "Entre" },
  ],
  date: [
    { value: "exact",          label: "Fecha exacta" },
    { value: "gte",            label: "Desde" },
    { value: "lte",            label: "Hasta" },
    { value: "between",        label: "Rango" },
    { value: "relative_7d",    label: "Últimos 7 días" },
    { value: "relative_30d",   label: "Últimos 30 días" },
    { value: "relative_month", label: "Este mes" },
  ],
  datetime: [
    { value: "exact",          label: "Fecha exacta" },
    { value: "gte",            label: "Desde" },
    { value: "lte",            label: "Hasta" },
    { value: "between",        label: "Rango" },
    { value: "relative_7d",    label: "Últimos 7 días" },
    { value: "relative_30d",   label: "Últimos 30 días" },
    { value: "relative_month", label: "Este mes" },
  ],
  boolean: [
    { value: "exact", label: "Igual a" },
  ],
  time: [
    { value: "exact", label: "Igual a" },
    { value: "gte",   label: "Desde" },
    { value: "lte",   label: "Hasta" },
  ],
};

const NUMERIC_FIELD_TYPES = new Set(["integer", "decimal", "latitude", "longitude"]);
const DATE_FIELD_TYPES    = new Set(["date", "datetime"]);
const RELATIVE_OPS        = new Set(["relative_7d", "relative_30d", "relative_month"]);

// Render the value input(s) for a given filter
function ValueInput({ fieldType, op, value, onChange }) {
  if (RELATIVE_OPS.has(op)) return null; // No value input for relative date ops

  if (DATE_FIELD_TYPES.has(fieldType)) {
    if (op === "between") {
      const from = Array.isArray(value) ? (value[0] ?? "") : "";
      const to   = Array.isArray(value) ? (value[1] ?? "") : "";
      return (
        <Stack direction="row" spacing={1} flex={1}>
          <TextField
            type="date"
            size="small"
            label="Desde"
            value={from}
            onChange={(e) => onChange([e.target.value, to])}
            InputLabelProps={{ shrink: true }}
            sx={{ flex: 1 }}
          />
          <TextField
            type="date"
            size="small"
            label="Hasta"
            value={to}
            onChange={(e) => onChange([from, e.target.value])}
            InputLabelProps={{ shrink: true }}
            sx={{ flex: 1 }}
          />
        </Stack>
      );
    }
    return (
      <TextField
        type="date"
        size="small"
        label="Fecha"
        value={value ?? ""}
        onChange={(e) => onChange(e.target.value)}
        InputLabelProps={{ shrink: true }}
        sx={{ flex: 1 }}
      />
    );
  }

  if (fieldType === "time") {
    return (
      <TextField
        type="time"
        size="small"
        label="Hora"
        value={value ?? ""}
        onChange={(e) => onChange(e.target.value)}
        InputLabelProps={{ shrink: true }}
        sx={{ flex: 1 }}
      />
    );
  }

  if (fieldType === "boolean") {
    return (
      <FormControl size="small" sx={{ flex: 1 }}>
        <InputLabel>Valor</InputLabel>
        <Select
          value={value ?? ""}
          label="Valor"
          onChange={(e) => onChange(e.target.value)}
        >
          <MenuItem value="true">Verdadero</MenuItem>
          <MenuItem value="false">Falso</MenuItem>
        </Select>
      </FormControl>
    );
  }

  if (NUMERIC_FIELD_TYPES.has(fieldType)) {
    if (op === "between") {
      const from = Array.isArray(value) ? (value[0] ?? "") : "";
      const to   = Array.isArray(value) ? (value[1] ?? "") : "";
      return (
        <Stack direction="row" spacing={1} flex={1}>
          <TextField
            type="number"
            size="small"
            label="Mín"
            value={from}
            onChange={(e) => onChange([e.target.value, to])}
            sx={{ flex: 1 }}
          />
          <TextField
            type="number"
            size="small"
            label="Máx"
            value={to}
            onChange={(e) => onChange([from, e.target.value])}
            sx={{ flex: 1 }}
          />
        </Stack>
      );
    }
    return (
      <TextField
        type="number"
        size="small"
        label="Valor"
        value={value ?? ""}
        onChange={(e) => onChange(e.target.value)}
        sx={{ flex: 1 }}
      />
    );
  }

  // Default: string
  return (
    <TextField
      size="small"
      label="Valor"
      value={value ?? ""}
      onChange={(e) => onChange(e.target.value)}
      sx={{ flex: 1 }}
    />
  );
}

/**
 * FilterPanel
 *
 * Props:
 *   fields   — array of { name: string, type: string }
 *   filters  — array of { field: string, op: string, value: any }
 *   onChange — (newFilters) => void
 */
export default function FilterPanel({ fields = [], filters = [], onChange }) {
  const addFilter = () => {
    onChange([...filters, { field: "", op: "exact", value: "" }]);
  };

  const removeFilter = (idx) => {
    onChange(filters.filter((_, i) => i !== idx));
  };

  const updateFilter = (idx, patch) => {
    const updated = filters.map((f, i) => (i === idx ? { ...f, ...patch } : f));
    onChange(updated);
  };

  const fieldOptions = fields.map((f) => ({ label: f.name, type: f.type }));

  return (
    <Box>
      <Stack direction="row" justifyContent="space-between" alignItems="center" sx={{ mb: 1 }}>
        <Typography variant="subtitle2" fontWeight="bold">
          Filtros
        </Typography>
        <Tooltip title="Añadir filtro">
          <Button
            size="small"
            startIcon={<AddIcon />}
            onClick={addFilter}
            disabled={fields.length === 0}
          >
            Añadir
          </Button>
        </Tooltip>
      </Stack>

      {filters.length === 0 && (
        <Typography variant="caption" color="text.secondary">
          Sin filtros activos. Los datos se mostrarán completos.
        </Typography>
      )}

      <Stack spacing={1.5}>
        {filters.map((filter, idx) => {
          const fieldMeta  = fields.find((f) => f.name === filter.field);
          const fieldType  = fieldMeta?.type ?? "string";
          const ops        = TYPE_OPS[fieldType] ?? TYPE_OPS.string;
          const currentOp  = ops.find((o) => o.value === filter.op) ? filter.op : ops[0]?.value ?? "exact";

          return (
            <Box key={idx}>
              <Stack direction="row" spacing={1} alignItems="flex-start">
                {/* Field selector */}
                <Autocomplete
                  options={fieldOptions}
                  getOptionLabel={(o) => (typeof o === "string" ? o : o.label)}
                  value={filter.field ? { label: filter.field, type: fieldType } : null}
                  onChange={(_, val) => {
                    const newField = val?.label ?? "";
                    const newType  = fields.find((f) => f.name === newField)?.type ?? "string";
                    const newOps   = TYPE_OPS[newType] ?? TYPE_OPS.string;
                    updateFilter(idx, { field: newField, op: newOps[0]?.value ?? "exact", value: "" });
                  }}
                  size="small"
                  sx={{ width: 160 }}
                  renderInput={(params) => (
                    <TextField {...params} label="Campo" placeholder="Selecciona" />
                  )}
                  isOptionEqualToValue={(o, v) => o.label === v.label}
                  noOptionsText="Sin campos"
                />

                {/* Operator selector */}
                <FormControl size="small" sx={{ minWidth: 140 }}>
                  <InputLabel>Operador</InputLabel>
                  <Select
                    value={currentOp}
                    label="Operador"
                    onChange={(e) => updateFilter(idx, { op: e.target.value, value: "" })}
                  >
                    {ops.map((o) => (
                      <MenuItem key={o.value} value={o.value}>
                        {o.label}
                      </MenuItem>
                    ))}
                  </Select>
                </FormControl>

                {/* Value input */}
                <ValueInput
                  fieldType={fieldType}
                  op={currentOp}
                  value={filter.value}
                  onChange={(val) => updateFilter(idx, { value: val })}
                />

                {/* Remove button */}
                <Tooltip title="Eliminar filtro">
                  <IconButton size="small" onClick={() => removeFilter(idx)} color="error" sx={{ mt: 0.5 }}>
                    <DeleteIcon fontSize="small" />
                  </IconButton>
                </Tooltip>
              </Stack>
              {idx < filters.length - 1 && <Divider sx={{ mt: 1.5 }} />}
            </Box>
          );
        })}
      </Stack>
    </Box>
  );
}
