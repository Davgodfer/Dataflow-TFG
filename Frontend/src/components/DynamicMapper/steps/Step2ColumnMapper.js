import React, { useEffect, useState } from "react";
import {
  Box,
  Typography,
  Alert,
  Divider,
  Chip,
  Stack,
} from "@mui/material";
import MappingRow from "../components/MappingRow";

/**
 * Attempt to auto-suggest a target field for a given source header.
 * Uses case-insensitive comparison of the header name against the
 * destination_field and source_header hints from the template.
 */
function autoSuggest(sourceHeader, targetFields) {
  const lower = sourceHeader.toLowerCase().replace(/[_\- ]/g, "");
  const match = targetFields.find((f) => {
    const dest = (f.destination_field || "").toLowerCase().replace(/[_\- ]/g, "");
    const src = (f.source_header || "").toLowerCase().replace(/[_\- ]/g, "");
    return dest === lower || src === lower;
  });
  return match ? match.destination_field : "";
}

/**
 * Step 2 – Map detected file headers to template fields.
 *
 * Props
 * -----
 * @param {string[]} detectedHeaders  Headers from the uploaded file
 * @param {Array}    targetFields     Template fields array
 * @param {object}   initialMapping   Previously built mapping (for back-navigation)
 * @param {function} onMappingChange  Callback({ header: targetField, ... })
 */
export default function Step2ColumnMapper({
  detectedHeaders = [],
  targetFields = [],
  initialMapping = {},
  onMappingChange,
}) {
  const [mapping, setMapping] = useState({});

  /* Build initial mapping (auto-suggest or restore previous) */
  useEffect(() => {
    if (Object.keys(initialMapping).length) {
      setMapping(initialMapping);
      return;
    }
    const suggested = {};
    detectedHeaders.forEach((h) => {
      suggested[h] = autoSuggest(h, targetFields);
    });
    setMapping(suggested);
    // eslint-disable-next-line react-hooks/exhaustive-deps
  }, [detectedHeaders, targetFields]);

  /* Notify parent on every change */
  useEffect(() => {
    onMappingChange(mapping);
  }, [mapping, onMappingChange]);

  const handleChange = (header, value) => {
    setMapping((prev) => ({ ...prev, [header]: value }));
  };

  /* Identify required fields not yet mapped */
  const mappedTargets = new Set(Object.values(mapping).filter(Boolean));
  const missingRequired = targetFields.filter(
    (f) => f.is_required && !mappedTargets.has(f.destination_field)
  );

  return (
    <Box>
      <Typography variant="h6" gutterBottom>
        2. Mapear columnas
      </Typography>

      {missingRequired.length > 0 && (
        <Alert severity="warning" sx={{ mb: 2 }}>
          Campos obligatorios sin mapear:{" "}
          <Stack direction="row" spacing={0.5} component="span" sx={{ display: "inline-flex", flexWrap: "wrap" }}>
            {missingRequired.map((f) => (
              <Chip
                key={f.destination_field}
                label={f.destination_field}
                size="small"
                color="warning"
              />
            ))}
          </Stack>
        </Alert>
      )}

      {detectedHeaders.map((header) => (
        <React.Fragment key={header}>
          <MappingRow
            sourceHeader={header}
            selectedField={mapping[header] || ""}
            targetFields={targetFields}
            onChange={(val) => handleChange(header, val)}
          />
          <Divider />
        </React.Fragment>
      ))}
    </Box>
  );
}
