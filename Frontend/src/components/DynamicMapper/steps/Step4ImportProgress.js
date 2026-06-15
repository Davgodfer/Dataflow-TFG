import React, { useEffect, useState } from "react";
import {
  Box,
  Typography,
  CircularProgress,
  Alert,
  LinearProgress,
  Paper,
  Stack,
  Chip,
  Divider,
  Table,
  TableHead,
  TableBody,
  TableRow,
  TableCell,
} from "@mui/material";
import CheckCircleIcon from "@mui/icons-material/CheckCircle";
import ErrorOutlineIcon from "@mui/icons-material/ErrorOutline";
import WarningAmberIcon from "@mui/icons-material/WarningAmber";
import ErrorTable from "../components/ErrorTable";

const _RULE_TYPE_LABELS = {
  unique_table:  "Unicidad en tabla activa",
  ref_integrity: "Integridad referencial",
};

// Statuses that mean the job is still in progress
const PENDING_STATUSES = new Set(["queued", "importing"]);

function PostValidationPanel({ violations }) {
  return (
    <Paper variant="outlined" sx={{ p: 2, mt: 2, borderColor: "warning.main" }}>
      <Stack direction="row" spacing={1} alignItems="center" sx={{ mb: 1.5 }}>
        <WarningAmberIcon color="warning" />
        <Typography variant="subtitle1" color="warning.dark">
          Validación post-importación — {violations.length}{" "}
          {violations.length === 1 ? "violación detectada" : "violaciones detectadas"}
        </Typography>
      </Stack>
      <Typography variant="body2" color="text.secondary" sx={{ mb: 2 }}>
        Las siguientes violaciones se han detectado en los datos ya importados.
        No se han revertido datos, pero debes revisar y corregir estos valores.
      </Typography>
      <Divider sx={{ mb: 2 }} />
      <Table size="small">
        <TableHead>
          <TableRow>
            <TableCell><strong>Campo</strong></TableCell>
            <TableCell><strong>Regla</strong></TableCell>
            <TableCell align="right"><strong>Filas afectadas</strong></TableCell>
            <TableCell><strong>Valores ejemplo</strong></TableCell>
          </TableRow>
        </TableHead>
        <TableBody>
          {violations.map((v, i) => (
            <TableRow key={i} sx={{ bgcolor: "warning.lighter" }}>
              <TableCell sx={{ fontFamily: "monospace", fontSize: "0.8rem" }}>
                {v.field}
              </TableCell>
              <TableCell>{_RULE_TYPE_LABELS[v.rule_type] || v.rule_type}</TableCell>
              <TableCell align="right">{v.affected_count}</TableCell>
              <TableCell>
                <Stack direction="row" spacing={0.5} flexWrap="wrap">
                  {(v.sample_values || []).map((sv, j) => (
                    <Chip key={j} label={sv} size="small" color="warning" variant="outlined" />
                  ))}
                </Stack>
              </TableCell>
            </TableRow>
          ))}
        </TableBody>
      </Table>
    </Paper>
  );
}

/**
 * Step 4 – Real import.
 *
 * With the asynchronous (Celery) execution:
 *   - submitJob returns 202 {job_id, status: "queued"}
 *   - This component polls fetchJobStatus every 2s until status is terminal
 *
 * Dry-run (Step 3) still returns 200 synchronously — Step4 is not used for that.
 */
export default function Step4ImportProgress({
  jobId,
  columnMapping,
  submitJob,
  fetchJobStatus,
}) {
  const [phase, setPhase] = useState("submitting"); // "submitting" | "polling" | "done"
  const [result, setResult] = useState(null);
  const [error, setError]   = useState(null);
  const [attempts, setAttempts] = useState(0);
  const MAX_POLLS = 180; // 6 minutes at 2s intervals

  useEffect(() => {
    let active = true;

    async function run() {
      try {
        // 1. Submit the job
        const submitData = await submitJob({
          job_id: jobId,
          column_mapping: columnMapping,
          extra_params: { dry_run: false },
        });

        if (!active) return;

        // 2a. Synchronous result (kept for safety)
        if (!PENDING_STATUSES.has(submitData.status)) {
          setResult(submitData);
          setPhase("done");
          return;
        }

        // 2b. Async result (202 queued) — start polling
        setPhase("polling");
        let pollData = submitData;
        let i = 0;

        while (PENDING_STATUSES.has(pollData.status) && i < MAX_POLLS) {
          await new Promise((r) => setTimeout(r, 2000));
          if (!active) return;

          pollData = await fetchJobStatus(jobId);
          i++;
          if (active) setAttempts(i);
        }

        if (active) {
          setResult(pollData);
          setPhase("done");
        }
      } catch (err) {
        if (active) {
          setError(
            err.response?.data?.error ||
            err.response?.data?.detail ||
            "Error durante la importación. Comprueba la conexión con el servidor."
          );
          setPhase("done");
        }
      }
    }

    run();
    return () => { active = false; };
    // eslint-disable-next-line react-hooks/exhaustive-deps
  }, []);

  // ── Loading / polling states ─────────────────────────────────────────────

  if (phase === "submitting") {
    return (
      <Box sx={{ textAlign: "center", py: 6 }}>
        <CircularProgress size={48} />
        <Typography sx={{ mt: 2 }}>Enviando importación…</Typography>
      </Box>
    );
  }

  if (phase === "polling") {
    const elapsed = attempts * 2;
    return (
      <Box sx={{ textAlign: "center", py: 6 }}>
        <CircularProgress size={48} />
        <Typography sx={{ mt: 2, mb: 1 }}>Importación en proceso…</Typography>
        <Typography variant="body2" color="text.secondary" sx={{ mb: 2 }}>
          Comprobando estado cada 2 segundos ({elapsed}s transcurridos)
        </Typography>
        <LinearProgress sx={{ maxWidth: 400, mx: "auto" }} />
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

  // ── Result display ─────────────────────────────────────────────────────

  // Normalize response: JobDetailView uses different field names than the sync response
  const errors  = result?.errors || [];
  const success = result?.status === "completed" || result?.status === "done";
  const summary = result?.validation_summary || null;
  const warnCount = summary?.warning_rows ??
    errors.filter((e) => (e.severity ?? e.level) === "warning").length;
  const postValidation = result?.post_validation || null;
  const message = result?.message || result?.status_message || null;

  return (
    <Box>
      <Typography variant="h6" gutterBottom>
        4. Resultado de la importación
      </Typography>

      <Paper sx={{ p: 3, mb: 2 }} variant="outlined">
        {success ? (
          <Stack direction="row" spacing={1} alignItems="center" sx={{ mb: 2 }}>
            <CheckCircleIcon color="success" />
            <Typography variant="h6" color="success.main">
              Importación completada
            </Typography>
          </Stack>
        ) : (
          <Stack direction="row" spacing={1} alignItems="center" sx={{ mb: 2 }}>
            <ErrorOutlineIcon color="error" />
            <Typography variant="h6" color="error.main">
              Importación fallida
            </Typography>
          </Stack>
        )}

        <Stack direction="row" spacing={1} flexWrap="wrap">
          <Chip label={`${result?.imported_rows ?? 0} filas importadas`} color="success" />
          {(result?.error_rows ?? 0) > 0 && (
            <Chip label={`${result.error_rows} filas con error`} color="error" />
          )}
          {warnCount > 0 && (
            <Chip label={`${warnCount} avisos`} color="warning" variant="outlined" />
          )}
          {result?.merge_executed && (
            <Chip label="Merge ejecutado" color="info" variant="outlined" />
          )}
        </Stack>

        {message && (
          <Typography variant="body2" color="text.secondary" sx={{ mt: 1.5 }}>
            {message}
          </Typography>
        )}
      </Paper>

      {errors.length > 0 && <ErrorTable errors={errors} />}

      {postValidation && postValidation.has_violations && (
        <PostValidationPanel violations={postValidation.violations} />
      )}
    </Box>
  );
}
