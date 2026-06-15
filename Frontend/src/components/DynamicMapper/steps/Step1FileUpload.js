import React, { useEffect, useState } from "react";
import {
  Box,
  Button,
  Autocomplete,
  TextField,
  Typography,
  CircularProgress,
  Alert,
} from "@mui/material";

import UploadFileIcon from "@mui/icons-material/UploadFile";
import PreviewTable from "../components/PreviewTable";

/**
 * Step 1 – Choose a file and upload for preview.
 *
 * Props
 * -----
 * @param {function} fetchTemplates    () => Promise<[{ id, name, ... }]>
 * @param {function} uploadPreview     (file) => Promise<previewData>  (template already bound by parent)
 * @param {function} onPreviewReady    Callback with the preview payload
 * @param {object}   previewData       Previously loaded preview (for back-navigation)
 * @param {object}   selectedTemplate  Already-selected template/schema (shown as read-only)
 * @param {function} onTemplateChange  Callback when template changes (used only when lockTemplate=false)
 * @param {boolean}  lockTemplate      When true, hides the template autocomplete (schema fixed in Step 0)
 */
export default function Step1FileUpload({
  fetchTemplates,
  uploadPreview,
  onPreviewReady,
  previewData,
  selectedTemplate,
  onTemplateChange,
  lockTemplate = false,
}) {
  const [templates, setTemplates] = useState([]);
  const [template, setTemplate] = useState(selectedTemplate || null);
  const [file, setFile] = useState(null);
  const [loading, setLoading] = useState(false);
  const [error, setError] = useState(null);
  const [preview, setPreview] = useState(previewData || null);

  /* Load templates only when not locked */
  useEffect(() => {
    if (lockTemplate) return;
    let active = true;
    fetchTemplates()
      .then((data) => {
        if (active) setTemplates(Array.isArray(data) ? data : []);
      })
      .catch(() => {
        if (active) setError("No se pudieron cargar las plantillas.");
      });
    return () => { active = false; };
  }, [fetchTemplates, lockTemplate]);

  const handleFileChange = (e) => {
    setFile(e.target.files[0] || null);
    setError(null);
    setPreview(null);
  };

  const handleUpload = async () => {
    if (!file) {
      setError("Selecciona un fichero.");
      return;
    }
    if (!lockTemplate && !template) {
      setError("Selecciona una plantilla y un fichero.");
      return;
    }
    setLoading(true);
    setError(null);
    try {
      /* When lockTemplate=true the parent has already bound the schema id
         into the uploadPreview function — we just pass the file. */
      const data = lockTemplate
        ? await uploadPreview(file)
        : await uploadPreview(file, template.id);
      setPreview(data);
      onPreviewReady(data);
    } catch (err) {
      setError(
        err.response?.data?.error ||
        err.response?.data?.detail ||
        "Error al subir el fichero. Revisa el formato."
      );
    } finally {
      setLoading(false);
    }
  };

  return (
    <Box>
      <Typography variant="h6" gutterBottom>
        2. Subir fichero
      </Typography>

      {/* Template selector — hidden when schema is already fixed in Step 0 */}
      {!lockTemplate && (
        <Autocomplete
          options={templates}
          getOptionLabel={(opt) => `${opt.name} (${opt.field_count ?? "?"} campos)`}
          value={template}
          onChange={(_, val) => {
            setTemplate(val);
            onTemplateChange(val);
            setPreview(null);
          }}
          renderInput={(params) => (
            <TextField {...params} label="Plantilla" variant="outlined" />
          )}
          sx={{ mb: 2, maxWidth: 480 }}
          isOptionEqualToValue={(opt, val) => opt.id === val.id}
        />
      )}

      {/* Read-only schema info when locked */}
      {lockTemplate && selectedTemplate && (
        <Alert severity="info" sx={{ mb: 2 }}>
          Esquema: <strong>{selectedTemplate.name}</strong>
          {selectedTemplate.table_name && ` → tabla ${selectedTemplate.table_name}`}
        </Alert>
      )}

      <Box sx={{ display: "flex", alignItems: "center", gap: 2, mb: 2 }}>
        <Button variant="outlined" component="label" startIcon={<UploadFileIcon />}>
          Seleccionar fichero
          <input
            type="file"
            hidden
            accept=".csv,.xls,.xlsx,.xlsm,.txt,.tsv"
            onChange={handleFileChange}
          />
        </Button>
        {file && (
          <Typography variant="body2" color="text.secondary">
            {file.name}
          </Typography>
        )}
      </Box>

      <Button
        variant="contained"
        onClick={handleUpload}
        disabled={loading || !file || (!lockTemplate && !template)}
      >
        {loading ? <CircularProgress size={22} sx={{ mr: 1 }} /> : null}
        Subir y previsualizar
      </Button>

      {error && (
        <Alert severity="error" sx={{ mt: 2 }}>
          {error}
        </Alert>
      )}

      {preview && (
        <PreviewTable
          headers={preview.detected_headers || []}
          rows={preview.preview_rows || []}
        />
      )}
    </Box>
  );
}
