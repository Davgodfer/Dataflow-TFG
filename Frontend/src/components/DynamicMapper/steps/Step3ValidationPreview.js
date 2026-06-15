import React, { useEffect, useState } from "react";
import {
  Box,
  Typography,
  CircularProgress,
  Alert,
  Stack,
  Chip,
  LinearProgress,
  Paper,
  Divider,
  Collapse,
  IconButton,
  Table,
  TableHead,
  TableBody,
  TableRow,
  TableCell,
} from "@mui/material";
import ExpandMoreIcon from "@mui/icons-material/ExpandMore";
import ExpandLessIcon from "@mui/icons-material/ExpandLess";

/**
 * Step 3 – Dry-run validation. Submits the mapping with dry_run flag,
 * then shows the error summary and table.
 *
 * Props
 * -----
 * @param {string}   jobId            Job ID from the upload step
 * @param {object}   columnMapping    { sourceHeader: targetField, ... }
 * @param {function} submitJob        API call (payload) => Promise<result>
 * @param {function} fetchJobStatus   (jobId) => Promise<status>  [kept for API compat]
 * @param {object}   validationResult Cached result for back-navigation
 * @param {function} onValidationDone Callback with validation payload
 */
export default function Step3ValidationPreview({
  jobId,
  columnMapping,
  submitJob,
  validationResult: cachedResult,
  onValidationDone,
}) {
  const [loading, setLoading] = useState(!cachedResult);
  const [result, setResult]   = useState(cachedResult || null);
  const [error, setError]     = useState(null);

  useEffect(() => {
    if (cachedResult) return;
    let active = true;

    async function run() {
      try {
        // Errors are now included directly in the POST response
        const data = await submitJob({
          job_id: jobId,
          column_mapping: columnMapping,
          extra_params: { dry_run: true },
        });

        if (active) {
          setResult(data);
          onValidationDone(data);
        }
      } catch (err) {
        if (active) {
          setError(
            err.response?.data?.error ||
            err.response?.data?.detail ||
            "Error al validar los datos. Comprueba la conexión con el servidor."
          );
        }
      } finally {
        if (active) setLoading(false);
      }
    }

    run();
    return () => { active = false; };
    // eslint-disable-next-line react-hooks/exhaustive-deps
  }, []);

  if (loading) {
    return (
      <Box sx={{ textAlign: "center", py: 6 }}>
        <CircularProgress />
        <Typography sx={{ mt: 2 }}>Validando datos...</Typography>
      </Box>
    );
  }

  if (error) {
    return (
      <Alert severity="error" sx={{ mt: 2 }}>
        {error}
      </Alert>
    );
  }

  const errors   = result?.errors || [];
  const summary  = result?.validation_summary || null;

  // Prefer summary fields (backend-calculated), fall back to counting the errors array
  const errorCount   = summary?.error_rows   ?? errors.filter((e) => (e.severity ?? e.level) === "error").length;
  const warnCount    = summary?.warning_rows ?? errors.filter((e) => (e.severity ?? e.level) === "warning").length;
  const validCount   = summary?.valid_rows   ?? (result?.imported_rows ?? 0);
  const totalRows    = summary?.total_rows   ?? (errorCount + validCount);
  const errorRatePct = summary?.error_rate_pct ?? (totalRows > 0 ? Math.round(errorCount / totalRows * 100) : 0);

  return (
    <Box>
      <Typography variant="h6" gutterBottom>
        3. Resultado de la validación
      </Typography>

      {/* KPI chips */}
      <Stack direction="row" spacing={1} sx={{ mb: 2 }} flexWrap="wrap">
        <Chip label={`${validCount} filas válidas`}  color="success" variant="outlined" />
        {errorCount > 0 && (
          <Chip label={`${errorCount} errores`} color="error" variant="outlined" />
        )}
        {warnCount > 0 && (
          <Chip label={`${warnCount} avisos`} color="warning" variant="outlined" />
        )}
        {totalRows > 0 && (
          <Chip
            label={`Tasa de error: ${errorRatePct}%`}
            color={errorRatePct === 0 ? "success" : errorRatePct < 5 ? "warning" : "error"}
            variant="outlined"
          />
        )}
      </Stack>

      {/* Progress bar: proportion of valid rows */}
      {totalRows > 0 && (
        <Box sx={{ mb: 2 }}>
          <LinearProgress
            variant="determinate"
            value={Math.round((validCount / totalRows) * 100)}
            color={errorCount === 0 ? "success" : "warning"}
            sx={{ height: 8, borderRadius: 4 }}
          />
          <Typography variant="caption" color="text.secondary">
            {validCount} de {totalRows} filas sin errores bloqueantes
          </Typography>
        </Box>
      )}

      {/* Breakdown by error type and affected column */}
      {summary && (errorCount > 0 || warnCount > 0) && (
        <Paper variant="outlined" sx={{ p: 2, mb: 2 }}>
          <Stack
            direction={{ xs: "column", sm: "row" }}
            spacing={3}
            divider={<Divider orientation="vertical" flexItem />}
          >
            {Object.keys(summary.errors_by_type || {}).length > 0 && (
              <Box>
                <Typography variant="caption" color="text.secondary" display="block" gutterBottom>
                  Por tipo de error
                </Typography>
                {Object.entries(summary.errors_by_type).map(([code, count]) => (
                  <Typography key={code} variant="body2">
                    <strong>{count}</strong> × {_errorCodeLabel(code)}
                  </Typography>
                ))}
              </Box>
            )}
            {Object.keys(summary.errors_by_column || {}).length > 0 && (
              <Box>
                <Typography variant="caption" color="text.secondary" display="block" gutterBottom>
                  Por columna
                </Typography>
                {Object.entries(summary.errors_by_column)
                  .sort((a, b) => b[1] - a[1])
                  .slice(0, 8)
                  .map(([col, count]) => (
                    <Typography
                      key={col}
                      variant="body2"
                      sx={{ fontFamily: "monospace", fontSize: "0.78rem" }}
                    >
                      <strong>{count}</strong> × {col}
                    </Typography>
                  ))}
              </Box>
            )}
          </Stack>
        </Paper>
      )}

      <GroupedErrorList errors={errors} />
    </Box>
  );
}

// ── Error code labels ─────────────────────────────────────────────────────────

const ERROR_CODE_LABELS = {
  REQUIRED_MISSING:    "Campo obligatorio vacío",
  TYPE_MISMATCH:       "Tipo de dato incorrecto",
  REGEX_FAIL:          "Patrón de validación fallido",
  DUPLICATE:           "Fila duplicada (lote)",
  INVALID_RULE:        "Regla de validación inválida",
  MIN_LENGTH_FAIL:     "Longitud mínima no alcanzada",
  MAX_LENGTH_FAIL:     "Longitud máxima superada",
  MIN_VALUE_FAIL:      "Valor por debajo del mínimo",
  MAX_VALUE_FAIL:      "Valor por encima del máximo",
  ALLOWED_VALUES_FAIL: "Valor no permitido",
  UNIQUE_BATCH_FAIL:   "Valor duplicado en el lote",
};

function _errorCodeLabel(code) {
  return ERROR_CODE_LABELS[code] || code;
}

// ── Grouped error list ────────────────────────────────────────────────────────

/**
 * Groups errors by (column_name, error_code) and renders one collapsible
 * card per group — far more readable than a flat 200-row table.
 */
function GroupedErrorList({ errors = [] }) {
  const [expanded, setExpanded] = useState({});

  if (!errors.length) {
    return (
      <Typography variant="body2" color="success.main" sx={{ mt: 2 }}>
        No se han detectado errores de validación.
      </Typography>
    );
  }

  // Build groups: { key: { column_name, error_code, severity, message, rows[] } }
  const groupMap = {};
  errors.forEach((e) => {
    const col      = e.column_name ?? e.field ?? "-";
    const code     = e.error_code  ?? "UNKNOWN";
    const severity = e.severity    ?? e.level ?? "error";
    const key      = `${col}__${code}`;
    if (!groupMap[key]) {
      groupMap[key] = {
        column_name: col,
        error_code:  code,
        severity,
        sample_message: e.message,
        rows: [],
      };
    }
    groupMap[key].rows.push(e.row_number ?? e.row ?? "?");
  });

  const groups = Object.values(groupMap);
  const totalErrors   = errors.filter((e) => (e.severity ?? e.level) === "error").length;
  const totalWarnings = errors.filter((e) => (e.severity ?? e.level) === "warning").length;

  return (
    <Box sx={{ mt: 2 }}>
      <Typography variant="subtitle2" gutterBottom>
        Errores de validación
        {totalErrors > 0   && ` — ${totalErrors} error${totalErrors > 1 ? "es" : ""}`}
        {totalWarnings > 0 && ` — ${totalWarnings} aviso${totalWarnings > 1 ? "s" : ""}`}
        <Typography component="span" variant="caption" color="text.secondary" sx={{ ml: 1 }}>
          ({groups.length} grupo{groups.length > 1 ? "s" : ""})
        </Typography>
      </Typography>

      <Stack spacing={1}>
        {groups.map((g) => {
          const key        = `${g.column_name}__${g.error_code}`;
          const isExpanded = expanded[key];
          const isWarning  = g.severity === "warning";

          return (
            <Paper
              key={key}
              variant="outlined"
              sx={{
                borderColor: isWarning ? "warning.main" : "error.main",
                overflow: "hidden",
              }}
            >
              {/* Group header */}
              <Stack
                direction="row"
                alignItems="center"
                justifyContent="space-between"
                sx={{
                  px: 2, py: 1,
                  bgcolor: isWarning ? "rgba(237,108,2,0.06)" : "rgba(211,47,47,0.06)",
                  cursor: "pointer",
                }}
                onClick={() => setExpanded((p) => ({ ...p, [key]: !p[key] }))}
              >
                <Stack direction="row" spacing={1.5} alignItems="center" flexWrap="wrap">
                  {/* Severity badge */}
                  <Chip
                    label={isWarning ? "aviso" : "error"}
                    size="small"
                    color={isWarning ? "warning" : "error"}
                    variant={isWarning ? "outlined" : "filled"}
                  />
                  {/* Field name */}
                  <Typography variant="body2" sx={{ fontFamily: "monospace", fontWeight: 600 }}>
                    {g.column_name}
                  </Typography>
                  {/* Error type */}
                  <Typography variant="body2" color="text.secondary">
                    {_errorCodeLabel(g.error_code)}
                  </Typography>
                  {/* Row count */}
                  <Chip
                    label={`${g.rows.length} fila${g.rows.length > 1 ? "s" : ""}`}
                    size="small"
                    variant="outlined"
                    color={isWarning ? "warning" : "error"}
                  />
                </Stack>
                <IconButton size="small">
                  {isExpanded ? <ExpandLessIcon fontSize="small" /> : <ExpandMoreIcon fontSize="small" />}
                </IconButton>
              </Stack>

              {/* Sample message (always visible) */}
              <Box sx={{ px: 2, py: 0.75, borderTop: "1px solid", borderColor: "divider" }}>
                <Typography variant="caption" color="text.secondary">
                  {g.sample_message}
                </Typography>
              </Box>

              {/* Expanded: table of rows */}
              <Collapse in={isExpanded}>
                <Box sx={{ px: 2, pb: 1.5 }}>
                  <Table size="small">
                    <TableHead>
                      <TableRow>
                        <TableCell sx={{ fontWeight: 600, width: 70 }}>Fila</TableCell>
                        <TableCell sx={{ fontWeight: 600 }}>Mensaje</TableCell>
                      </TableRow>
                    </TableHead>
                    <TableBody>
                      {errors
                        .filter(
                          (e) =>
                            (e.column_name ?? e.field) === g.column_name &&
                            (e.error_code ?? "UNKNOWN") === g.error_code
                        )
                        .slice(0, 50)
                        .map((e, i) => (
                          <TableRow key={i}>
                            <TableCell>{e.row_number ?? e.row ?? "?"}</TableCell>
                            <TableCell>{e.message}</TableCell>
                          </TableRow>
                        ))}
                      {g.rows.length > 50 && (
                        <TableRow>
                          <TableCell colSpan={2}>
                            <Typography variant="caption" color="text.secondary">
                              … y {g.rows.length - 50} filas más.
                            </Typography>
                          </TableCell>
                        </TableRow>
                      )}
                    </TableBody>
                  </Table>
                </Box>
              </Collapse>
            </Paper>
          );
        })}
      </Stack>
    </Box>
  );
}
