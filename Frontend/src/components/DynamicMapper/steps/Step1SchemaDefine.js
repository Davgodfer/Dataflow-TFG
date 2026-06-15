import React, { useState, useEffect, useCallback } from "react";
import {
  Box,
  Typography,
  Button,
  TextField,
  Tabs,
  Tab,
  Table,
  TableHead,
  TableBody,
  TableRow,
  TableCell,
  Select,
  MenuItem,
  Checkbox,
  Alert,
  CircularProgress,
  Autocomplete,
  Chip,
  Divider,
} from "@mui/material";
import { apiGet, apiPost } from "../../../services/api";
import MappingRow from "../components/MappingRow";

const FIELD_TYPES = [
  "string", "integer", "decimal",
  "date", "datetime", "time",
  "boolean", "latitude", "longitude",
];

const BASE = "/api/ingestion";

/** Convert a free-form string to a valid PostgreSQL identifier. */
function slugify(s) {
  return (s || "")
    .toLowerCase()
    .normalize("NFD").replace(/[\u0300-\u036f]/g, "") // remove accents
    .replace(/[^a-z0-9]+/g, "_")
    .replace(/^_+|_+$/g, "")
    .slice(0, 63);
}

/** Auto-suggest a target field for a source header (case/separator insensitive). */
function autoSuggest(sourceHeader, targetFields) {
  const norm = (s) => (s || "").toLowerCase().replace(/[_\- ]/g, "");
  const lower = norm(sourceHeader);
  const match = targetFields.find((f) => {
    return norm(f.destination_field) === lower || norm(f.source_header) === lower;
  });
  return match ? match.destination_field : "";
}

/**
 * Step 1 — Definir esquema.
 *
 * Dos tabs:
 *   A) "Nuevo esquema": tabla editable con una fila por cabecera detectada.
 *   B) "Esquema existente": selector + automap de cabeceras.
 *
 * Props
 * -----
 * @param {string[]} detectedHeaders  Cabeceras del fichero subido (del previewData)
 * @param {string}   jobId            UUID del ImportJob creado en Step 0
 * @param {function} onSchemaLinked   Callback(schema, columnMapping) cuando todo está listo
 * @param {function} linkJobToSchema  (jobId, templateId, mapping) => Promise
 */
export default function Step1SchemaDefine({
  detectedHeaders = [],
  typeHints = {},
  jobId,
  onSchemaLinked,
  linkJobToSchema,
}) {
  const [tab, setTab] = useState(0);

  // ── Tab A — Nuevo esquema ──────────────────────────────────────────────────
  const [schemaName, setSchemaName]   = useState("");
  const [tableName,  setTableName]    = useState("");
  const [description, setDescription] = useState("");
  const [rows, setRows] = useState([]); // one per detected header
  const [submitting, setSubmitting]   = useState(false);
  const [createError, setCreateError] = useState("");

  // Initialise one row per detected header
  useEffect(() => {
    setRows(
      detectedHeaders.map((h) => ({
        sourceHeader: h,
        destName: slugify(h),
        type: typeHints[h] || "string",
        isKey: false,
        include: true,
      }))
    );
  }, [detectedHeaders, typeHints]);

  const handleSchemaNameChange = (val) => {
    setSchemaName(val);
    // Auto-fill table name only while it hasn't been manually edited
    setTableName((prev) =>
      !prev || prev === slugify(schemaName) ? slugify(val) : prev
    );
  };

  const updateRow = (i, key, value) =>
    setRows((prev) => prev.map((r, idx) => (idx === i ? { ...r, [key]: value } : r)));

  const handleCreate = async () => {
    setCreateError("");
    const includedRows = rows.filter((r) => r.include);
    if (!schemaName.trim()) { setCreateError("El nombre del esquema es obligatorio."); return; }
    if (!tableName.trim())  { setCreateError("El nombre de tabla es obligatorio."); return; }
    if (!includedRows.length) { setCreateError("Incluye al menos una columna."); return; }
    if (!includedRows.some((r) => r.isKey)) {
      setCreateError("Marca al menos una columna como clave de merge.");
      return;
    }
    if (includedRows.some((r) => !r.destName.trim())) {
      setCreateError("Todas las columnas incluidas deben tener nombre de destino.");
      return;
    }

    const fields = includedRows.map((r, i) => ({
      source_header: r.sourceHeader,
      name: r.destName,
      type: r.type,
      required: false,
      is_key: r.isKey,
      order: i + 1,
    }));

    setSubmitting(true);
    try {
      const resp = await apiPost(`${BASE}/schemas/`, {
        name: schemaName.trim(),
        description: description.trim(),
        table_name: tableName.trim(),
        fields,
        job_id: jobId,
      });
      // Build schema object and column_mapping from response
      const schema = {
        id: resp.schema_id,
        name: schemaName.trim(),
        table_name: tableName.trim(),
      };
      onSchemaLinked(schema, resp.column_mapping || {});
    } catch (e) {
      const d = e?.response?.data;
      setCreateError(
        d?.error ||
        (d?.errors ? JSON.stringify(d.errors) : null) ||
        "Error al crear el esquema."
      );
    } finally {
      setSubmitting(false);
    }
  };

  // ── Tab B — Esquema existente ──────────────────────────────────────────────
  const [schemas, setSchemas]         = useState([]);
  const [loadingSchemas, setLoadingSchemas] = useState(false);
  const [selectedSchema, setSelectedSchema] = useState(null);
  const [targetFields, setTargetFields]     = useState([]);
  const [mapping, setMapping]               = useState({});
  const [linkError, setLinkError]           = useState("");
  const [linking, setLinking]               = useState(false);

  // Load schemas when Tab B is first shown
  const loadSchemas = useCallback(() => {
    if (schemas.length) return;
    setLoadingSchemas(true);
    apiGet(`${BASE}/schemas/`)
      .then((data) => setSchemas(Array.isArray(data) ? data : []))
      .catch(() => {})
      .finally(() => setLoadingSchemas(false));
  }, [schemas.length]);

  useEffect(() => {
    if (tab === 0) loadSchemas();
  }, [tab, loadSchemas]);

  // When user selects a schema, fetch its fields and auto-suggest mapping
  const handleSchemaSelect = async (schema) => {
    setSelectedSchema(schema);
    setLinkError("");
    if (!schema) { setTargetFields([]); setMapping({}); return; }
    try {
      const fields = await apiGet(`${BASE}/templates/${schema.id}/fields/`);
      const tf = Array.isArray(fields) ? fields : [];
      setTargetFields(tf);
      // Auto-suggest mapping
      const suggested = {};
      detectedHeaders.forEach((h) => {
        suggested[h] = autoSuggest(h, tf);
      });
      setMapping(suggested);
    } catch {
      setTargetFields([]);
      setMapping({});
    }
  };

  const handleLink = async () => {
    setLinkError("");
    if (!selectedSchema) { setLinkError("Selecciona un esquema."); return; }
    if (!Object.values(mapping).some(Boolean)) {
      setLinkError("Mapea al menos una columna del fichero a un campo del esquema.");
      return;
    }
    setLinking(true);
    try {
      await linkJobToSchema(jobId, selectedSchema.id, mapping);
      onSchemaLinked(selectedSchema, mapping);
    } catch (e) {
      setLinkError(e?.response?.data?.error || "Error al vincular el esquema.");
    } finally {
      setLinking(false);
    }
  };

  // ─────────────────────────────────────────────────────────────────────────
  return (
    <Box>
      <Typography variant="h6" gutterBottom>
        2. Definir esquema
      </Typography>
      <Typography variant="body2" color="text.secondary" sx={{ mb: 2 }}>
        Define cómo se llamarán las columnas en la base de datos, o usa un esquema existente.
      </Typography>

      <Tabs value={tab} onChange={(_, v) => setTab(v)} sx={{ mb: 3 }}>
        <Tab label="Esquema existente" />
        <Tab label="Nuevo esquema" />
      </Tabs>

      {/* ── TAB A: NUEVO ESQUEMA ── */}
      {tab === 1 && (
        <Box>
          <Box sx={{ display: "flex", gap: 2, mb: 2, flexWrap: "wrap" }}>
            <TextField
              label="Nombre del esquema"
              value={schemaName}
              onChange={(e) => handleSchemaNameChange(e.target.value)}
              required
              size="small"
              sx={{ flex: 1, minWidth: 200 }}
            />
            <TextField
              label="Nombre de tabla (slug)"
              value={tableName}
              onChange={(e) => setTableName(slugify(e.target.value))}
              required
              size="small"
              helperText="Solo minúsculas, números y _"
              sx={{ flex: 1, minWidth: 200 }}
            />
            <TextField
              label="Descripción"
              value={description}
              onChange={(e) => setDescription(e.target.value)}
              size="small"
              sx={{ flex: 2, minWidth: 260 }}
            />
          </Box>

          <Divider sx={{ my: 2 }} />

          <Typography variant="subtitle2" gutterBottom>
            Columnas detectadas — define nombre en BD, tipo y clave de merge
          </Typography>

          <Table size="small" sx={{ mb: 2 }}>
            <TableHead>
              <TableRow>
                <TableCell padding="checkbox">Incluir</TableCell>
                <TableCell>Cabecera original</TableCell>
                <TableCell>Nombre en BD</TableCell>
                <TableCell>Tipo</TableCell>
                <TableCell align="center">Clave merge</TableCell>
              </TableRow>
            </TableHead>
            <TableBody>
              {rows.map((row, i) => (
                <TableRow key={i} sx={{ opacity: row.include ? 1 : 0.4 }}>
                  <TableCell padding="checkbox">
                    <Checkbox
                      checked={row.include}
                      onChange={(e) => updateRow(i, "include", e.target.checked)}
                      size="small"
                    />
                  </TableCell>
                  <TableCell>
                    <Typography variant="body2" color="text.secondary">
                      {row.sourceHeader}
                    </Typography>
                  </TableCell>
                  <TableCell>
                    <TextField
                      size="small"
                      value={row.destName}
                      onChange={(e) => updateRow(i, "destName", slugify(e.target.value))}
                      disabled={!row.include}
                      sx={{ minWidth: 160 }}
                      inputProps={{ style: { fontFamily: "monospace" } }}
                    />
                  </TableCell>
                  <TableCell>
                    <Select
                      size="small"
                      value={row.type}
                      onChange={(e) => updateRow(i, "type", e.target.value)}
                      disabled={!row.include}
                      sx={{ minWidth: 110 }}
                    >
                      {FIELD_TYPES.map((t) => (
                        <MenuItem key={t} value={t}>{t}</MenuItem>
                      ))}
                    </Select>
                  </TableCell>
                  <TableCell align="center">
                    <Checkbox
                      checked={row.isKey}
                      onChange={(e) => updateRow(i, "isKey", e.target.checked)}
                      disabled={!row.include}
                      color="primary"
                      size="small"
                    />
                  </TableCell>
                </TableRow>
              ))}
            </TableBody>
          </Table>

          {createError && (
            <Alert severity="error" sx={{ mb: 2 }}>{createError}</Alert>
          )}

          <Button
            variant="contained"
            onClick={handleCreate}
            disabled={submitting || !schemaName || !tableName}
          >
            {submitting
              ? <CircularProgress size={20} color="inherit" sx={{ mr: 1 }} />
              : null}
            Crear esquema y continuar
          </Button>
        </Box>
      )}

      {/* ── TAB B: ESQUEMA EXISTENTE ── */}
      {tab === 0 && (
        <Box>
          {loadingSchemas ? (
            <CircularProgress size={24} />
          ) : schemas.length === 0 ? (
            <Alert severity="info">
              No hay esquemas creados todavía. Usa la pestaña "Nuevo esquema".
            </Alert>
          ) : (
            <>
              <Autocomplete
                options={schemas}
                getOptionLabel={(s) => `${s.name} (${s.table_name})`}
                value={selectedSchema}
                onChange={(_, val) => handleSchemaSelect(val)}
                renderInput={(params) => (
                  <TextField {...params} label="Selecciona un esquema" size="small" />
                )}
                sx={{ mb: 3, maxWidth: 480 }}
                isOptionEqualToValue={(o, v) => o.id === v.id}
              />

              {selectedSchema && targetFields.length > 0 && (
                <Box>
                  <Typography variant="subtitle2" gutterBottom>
                    Mapeo de cabeceras detectadas → campos del esquema
                  </Typography>
                  {detectedHeaders.map((h) => (
                    <React.Fragment key={h}>
                      <MappingRow
                        sourceHeader={h}
                        selectedField={mapping[h] || ""}
                        targetFields={targetFields}
                        onChange={(val) =>
                          setMapping((prev) => ({ ...prev, [h]: val }))
                        }
                      />
                      <Divider />
                    </React.Fragment>
                  ))}
                  <Box sx={{ mt: 1, display: "flex", gap: 1, flexWrap: "wrap" }}>
                    {selectedSchema.key_columns?.map((k) => (
                      <Chip key={k} label={`Clave: ${k}`} size="small" color="primary" variant="outlined" />
                    ))}
                  </Box>
                </Box>
              )}

              {linkError && (
                <Alert severity="error" sx={{ mt: 2 }}>{linkError}</Alert>
              )}

              <Box sx={{ mt: 3 }}>
                <Button
                  variant="contained"
                  onClick={handleLink}
                  disabled={linking || !selectedSchema}
                >
                  {linking
                    ? <CircularProgress size={20} color="inherit" sx={{ mr: 1 }} />
                    : null}
                  Usar este esquema
                </Button>
              </Box>
            </>
          )}
        </Box>
      )}
    </Box>
  );
}
