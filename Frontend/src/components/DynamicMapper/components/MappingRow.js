import React from "react";
import {
  Box,
  Typography,
  FormControl,
  InputLabel,
  Select,
  MenuItem,
  Chip,
} from "@mui/material";

/**
 * A single mapping row: displays the source header name on the left and
 * a dropdown of available target (template) fields on the right.
 *
 * Props
 * -----
 * @param {string}   sourceHeader   Name of the column detected in the file
 * @param {string}   selectedField  Currently selected target field value
 * @param {Array}    targetFields   Available template fields
 *        Each item: { destination_field, source_header, is_required, field_type }
 * @param {function} onChange       Called with new target field value
 */
export default function MappingRow({
  sourceHeader,
  selectedField,
  targetFields = [],
  onChange,
}) {
  return (
    <Box
      sx={{
        display: "flex",
        alignItems: "center",
        gap: 2,
        py: 1,
      }}
    >
      {/* Source header label */}
      <Typography
        sx={{ minWidth: 200, fontWeight: 500 }}
        variant="body1"
      >
        {sourceHeader}
      </Typography>

      <Typography variant="body2" color="text.secondary">
        &rarr;
      </Typography>

      {/* Target field selector */}
      <FormControl size="small" sx={{ minWidth: 280 }}>
        <InputLabel id={`map-label-${sourceHeader}`}>Campo destino</InputLabel>
        <Select
          labelId={`map-label-${sourceHeader}`}
          value={selectedField || ""}
          label="Campo destino"
          onChange={(e) => onChange(e.target.value)}
        >
          <MenuItem value="">
            <em>-- Sin mapear --</em>
          </MenuItem>
          {targetFields.map((f) => (
            <MenuItem key={f.destination_field} value={f.destination_field}>
              {f.destination_field}
              {f.is_required && (
                <Chip
                  label="obligatorio"
                  size="small"
                  color="error"
                  variant="outlined"
                  sx={{ ml: 1 }}
                />
              )}
            </MenuItem>
          ))}
        </Select>
      </FormControl>
    </Box>
  );
}
