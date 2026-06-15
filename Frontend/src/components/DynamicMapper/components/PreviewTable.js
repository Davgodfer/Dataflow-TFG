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
} from "@mui/material";

/**
 * Renders a compact preview of up to 5 rows coming from the backend.
 *
 * Props
 * -----
 * @param {string[]}   headers  Column header names
 * @param {Array<object|Array>} rows  Up to 5 data rows (array of arrays or objects)
 */
export default function PreviewTable({ headers = [], rows = [] }) {
  if (!headers.length) return null;

  const displayRows = rows.slice(0, 5);

  return (
    <>
      <Typography variant="subtitle2" sx={{ mt: 2, mb: 1 }}>
        Vista previa (primeras {displayRows.length} filas)
      </Typography>
      <TableContainer component={Paper} variant="outlined" sx={{ maxHeight: 320 }}>
        <Table size="small" stickyHeader>
          <TableHead>
            <TableRow>
              {headers.map((h, i) => (
                <TableCell key={i} sx={{ fontWeight: "bold" }}>
                  {h}
                </TableCell>
              ))}
            </TableRow>
          </TableHead>
          <TableBody>
            {displayRows.map((row, ri) => (
              <TableRow key={ri}>
                {headers.map((h, ci) => {
                  const value = Array.isArray(row) ? row[ci] : row[h];
                  return (
                    <TableCell key={ci}>
                      {value !== null && value !== undefined
                        ? String(value)
                        : ""}
                    </TableCell>
                  );
                })}
              </TableRow>
            ))}
          </TableBody>
        </Table>
      </TableContainer>
    </>
  );
}
