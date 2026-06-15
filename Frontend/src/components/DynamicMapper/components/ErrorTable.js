import React from "react";
import {
  Table,
  TableBody,
  TableCell,
  TableContainer,
  TableHead,
  TableRow,
  Paper,
  Typography,
  Chip,
} from "@mui/material";

/**
 * Displays validation errors returned by the backend.
 *
 * Accepts objects with either naming convention:
 *   - Backend fields:  row_number, column_name, severity, raw_value, error_code
 *   - Legacy fields:   row, field, level
 */
export default function ErrorTable({ errors = [] }) {
  if (!errors.length) {
    return (
      <Typography variant="body2" color="success.main" sx={{ mt: 2 }}>
        No se han detectado errores de validación.
      </Typography>
    );
  }

  return (
    <>
      <Typography variant="subtitle2" sx={{ mt: 2, mb: 1 }}>
        Errores de validación ({errors.length})
      </Typography>
      <TableContainer component={Paper} variant="outlined" sx={{ maxHeight: 400 }}>
        <Table size="small" stickyHeader>
          <TableHead>
            <TableRow>
              <TableCell sx={{ fontWeight: "bold", width: 60 }}>Fila</TableCell>
              <TableCell sx={{ fontWeight: "bold", width: 140 }}>Campo</TableCell>
              <TableCell sx={{ fontWeight: "bold" }}>Mensaje</TableCell>
              <TableCell sx={{ fontWeight: "bold", width: 90 }}>Nivel</TableCell>
            </TableRow>
          </TableHead>
          <TableBody>
            {errors.map((err, i) => {
              // Support both backend field names and legacy field names
              const rowNum = err.row_number ?? err.row ?? "-";
              const colName = err.column_name ?? err.field ?? "-";
              const severity = err.severity ?? err.level ?? "error";
              const msg = err.message ?? JSON.stringify(err);

              return (
                <TableRow
                  key={i}
                  sx={{
                    backgroundColor:
                      severity === "error"
                        ? "rgba(211,47,47,0.04)"
                        : severity === "warning"
                        ? "rgba(237,108,2,0.04)"
                        : "inherit",
                  }}
                >
                  <TableCell>{rowNum}</TableCell>
                  <TableCell sx={{ fontFamily: "monospace", fontSize: "0.78rem" }}>
                    {colName}
                  </TableCell>
                  <TableCell>{msg}</TableCell>
                  <TableCell>
                    <Chip
                      label={severity}
                      size="small"
                      color={
                        severity === "warning"
                          ? "warning"
                          : severity === "fatal"
                          ? "error"
                          : "error"
                      }
                      variant={severity === "warning" ? "outlined" : "filled"}
                    />
                  </TableCell>
                </TableRow>
              );
            })}
          </TableBody>
        </Table>
      </TableContainer>
    </>
  );
}
