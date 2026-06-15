import React, { useState, useEffect } from "react";
import {
  Box,
  Typography,
  Button,
  TextField,
  Autocomplete,
  Divider,
  Table,
  TableHead,
  TableBody,
  TableRow,
  TableCell,
  Select,
  MenuItem,
  Checkbox,
  FormControlLabel,
  IconButton,
  Alert,
  CircularProgress,
  Chip,
} from "@mui/material";
import AddIcon from "@mui/icons-material/Add";
import DeleteIcon from "@mui/icons-material/Delete";
import { apiGet, apiPost } from "../../../services/api";

const FIELD_TYPES = ["string", "integer", "decimal", "date", "datetime", "boolean"];

const emptyField = (order) => ({
  name: "",
  type: "string",
  required: false,
  is_key: false,
  order,
});

export default function Step0Schema({ onSchemaReady, initialSchema }) {
  const [mode, setMode]           = useState(null);       // "select" | "create"
  const [schemas, setSchemas]     = useState([]);
  const [loadingList, setLoadingList] = useState(true);
  const [selected, setSelected]   = useState(initialSchema || null);

  // New schema form
  const [schemaName,  setSchemaName]  = useState("");
  const [tableName,   setTableName]   = useState("");
  const [description, setDescription] = useState("");
  const [fields,      setFields]      = useState([emptyField(1)]);
  const [submitting,  setSubmitting]  = useState(false);
  const [error,       setError]       = useState("");

  useEffect(() => {
    apiGet("/api/ingestion/schemas/")
      .then((data) => {
        setSchemas(Array.isArray(data) ? data : []);
        setLoadingList(false);
        if (!initialSchema) {
          // Auto-select mode: if schemas exist show selector, else creation form
          setMode(data.length > 0 ? "select" : "create");
        }
      })
      .catch(() => {
        setLoadingList(false);
        setMode("create");
      });
  }, [initialSchema]);

  // --- Field management ---
  const addField = () =>
    setFields((prev) => [...prev, emptyField(prev.length + 1)]);

  const removeField = (i) =>
    setFields((prev) => prev.filter((_, idx) => idx !== i));

  const updateField = (i, key, value) =>
    setFields((prev) =>
      prev.map((f, idx) => (idx === i ? { ...f, [key]: value } : f))
    );

  // Auto-generate table name from schema name
  const handleSchemaNameChange = (val) => {
    setSchemaName(val);
    if (!tableName || tableName === slugify(schemaName)) {
      setTableName(slugify(val));
    }
  };

  const slugify = (s) =>
    s.toLowerCase().replace(/[^a-z0-9]+/g, "_").replace(/^_+|_+$/g, "").slice(0, 63);

  // --- Submit new schema ---
  const handleCreate = async () => {
    setError("");
    const hasKey = fields.some((f) => f.is_key);
    if (!hasKey) {
      setError("Marca al menos una columna como clave (✓ Clave).");
      return;
    }
    const emptyNames = fields.some((f) => !f.name.trim());
    if (emptyNames) {
      setError("Todos los campos deben tener nombre.");
      return;
    }
    setSubmitting(true);
    try {
      const resp = await apiPost("/api/ingestion/schemas/", {
        name: schemaName,
        description,
        table_name: tableName,
        fields: fields.map((f, i) => ({ ...f, order: i + 1 })),
      });
      // Fetch updated schema list and select the new one
      const allSchemas = await apiGet("/api/ingestion/schemas/");
      const newSchema = allSchemas.find((s) => s.id === resp.schema_id) || {
        id: resp.schema_id,
        name: schemaName,
        table_name: tableName,
      };
      setSchemas(allSchemas);
      setSelected(newSchema);
      onSchemaReady(newSchema);
    } catch (e) {
      const msg = e?.response?.data?.error || e?.response?.data?.errors
        ? JSON.stringify(e.response.data.errors || e.response.data.error)
        : "Error al crear el esquema.";
      setError(msg);
    } finally {
      setSubmitting(false);
    }
  };

  if (loadingList) {
    return (
      <Box sx={{ display: "flex", justifyContent: "center", py: 4 }}>
        <CircularProgress />
      </Box>
    );
  }

  return (
    <Box>
      <Typography variant="h6" gutterBottom>
        Paso 1 — Seleccionar o definir esquema
      </Typography>
      <Typography variant="body2" color="text.secondary" sx={{ mb: 2 }}>
        El esquema define el nombre de la tabla y sus columnas. Se crearán automáticamente
        las tablas <em>activa</em>, <em>staging</em> e <em>histórico</em> en PostgreSQL.
      </Typography>

      {/* Mode tabs */}
      <Box sx={{ display: "flex", gap: 1, mb: 3 }}>
        <Button
          variant={mode === "select" ? "contained" : "outlined"}
          onClick={() => setMode("select")}
          disabled={schemas.length === 0}
        >
          Usar esquema existente
          {schemas.length > 0 && (
            <Chip label={schemas.length} size="small" sx={{ ml: 1 }} />
          )}
        </Button>
        <Button
          variant={mode === "create" ? "contained" : "outlined"}
          startIcon={<AddIcon />}
          onClick={() => setMode("create")}
        >
          Nuevo esquema
        </Button>
      </Box>

      {/* --- Select existing schema --- */}
      {mode === "select" && (
        <Box>
          <Autocomplete
            options={schemas}
            getOptionLabel={(s) => `${s.name} (${s.table_name})`}
            value={selected}
            onChange={(_, val) => {
              setSelected(val);
              if (val) onSchemaReady(val);
            }}
            renderInput={(params) => (
              <TextField {...params} label="Esquema" placeholder="Selecciona un esquema..." />
            )}
          />
          {selected && (
            <Alert severity="success" sx={{ mt: 2 }}>
              Esquema seleccionado: <strong>{selected.name}</strong> →{" "}
              tablas <code>{selected.table_name}</code>, <code>{selected.table_name}_staging</code>,{" "}
              <code>{selected.table_name}_historico</code>
            </Alert>
          )}
        </Box>
      )}

      {/* --- Create new schema --- */}
      {mode === "create" && (
        <Box>
          <Box sx={{ display: "flex", gap: 2, mb: 2, flexWrap: "wrap" }}>
            <TextField
              label="Nombre del esquema"
              value={schemaName}
              onChange={(e) => handleSchemaNameChange(e.target.value)}
              required
              sx={{ flex: 1, minWidth: 200 }}
            />
            <TextField
              label="Nombre de tabla (slug)"
              value={tableName}
              onChange={(e) => setTableName(slugify(e.target.value))}
              required
              helperText="Solo minúsculas, números y _. Ej: mis_datos"
              sx={{ flex: 1, minWidth: 200 }}
            />
            <TextField
              label="Descripción"
              value={description}
              onChange={(e) => setDescription(e.target.value)}
              sx={{ flex: 2, minWidth: 300 }}
            />
          </Box>

          <Divider sx={{ my: 2 }} />

          <Typography variant="subtitle2" gutterBottom>
            Columnas — marca al menos una como <strong>Clave</strong> para el merge
          </Typography>

          <Table size="small" sx={{ mb: 2 }}>
            <TableHead>
              <TableRow>
                <TableCell>Nombre columna</TableCell>
                <TableCell>Tipo</TableCell>
                <TableCell align="center">Requerido</TableCell>
                <TableCell align="center">Clave merge</TableCell>
                <TableCell />
              </TableRow>
            </TableHead>
            <TableBody>
              {fields.map((f, i) => (
                <TableRow key={i}>
                  <TableCell>
                    <TextField
                      size="small"
                      value={f.name}
                      onChange={(e) => updateField(i, "name", e.target.value)}
                      placeholder="nombre_columna"
                      sx={{ minWidth: 160 }}
                    />
                  </TableCell>
                  <TableCell>
                    <Select
                      size="small"
                      value={f.type}
                      onChange={(e) => updateField(i, "type", e.target.value)}
                      sx={{ minWidth: 120 }}
                    >
                      {FIELD_TYPES.map((t) => (
                        <MenuItem key={t} value={t}>{t}</MenuItem>
                      ))}
                    </Select>
                  </TableCell>
                  <TableCell align="center">
                    <Checkbox
                      checked={f.required}
                      onChange={(e) => updateField(i, "required", e.target.checked)}
                    />
                  </TableCell>
                  <TableCell align="center">
                    <Checkbox
                      checked={f.is_key}
                      onChange={(e) => updateField(i, "is_key", e.target.checked)}
                      color="primary"
                    />
                  </TableCell>
                  <TableCell>
                    <IconButton
                      size="small"
                      onClick={() => removeField(i)}
                      disabled={fields.length === 1}
                    >
                      <DeleteIcon fontSize="small" />
                    </IconButton>
                  </TableCell>
                </TableRow>
              ))}
            </TableBody>
          </Table>

          <Button startIcon={<AddIcon />} onClick={addField} size="small">
            Añadir columna
          </Button>

          {error && (
            <Alert severity="error" sx={{ mt: 2 }}>
              {error}
            </Alert>
          )}

          <Box sx={{ mt: 3 }}>
            <Button
              variant="contained"
              onClick={handleCreate}
              disabled={submitting || !schemaName || !tableName}
            >
              {submitting ? <CircularProgress size={20} color="inherit" /> : "Crear esquema y tablas"}
            </Button>
          </Box>
        </Box>
      )}
    </Box>
  );
}
