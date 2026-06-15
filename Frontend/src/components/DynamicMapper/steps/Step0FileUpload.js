import React, { useState } from "react";
import {
  Box,
  Button,
  Typography,
  CircularProgress,
  Alert,
} from "@mui/material";
import UploadFileIcon from "@mui/icons-material/UploadFile";
import PreviewTable from "../components/PreviewTable";

/**
 * Step 0 — Subir fichero y previsualizar.
 *
 * No requiere schema previo. Sube el fichero, detecta cabeceras
 * y muestra una previsualización de las primeras filas.
 *
 * Props
 * -----
 * @param {function} uploadPreview  (file) => Promise<previewData>
 * @param {function} onPreviewReady Callback con el payload de preview
 * @param {object}   previewData    Preview cacheado (navegación hacia atrás)
 */
export default function Step0FileUpload({ uploadPreview, onPreviewReady, previewData }) {
  const [file, setFile]       = useState(null);
  const [loading, setLoading] = useState(false);
  const [error, setError]     = useState(null);
  const [preview, setPreview] = useState(previewData || null);

  const handleFileChange = (e) => {
    setFile(e.target.files[0] || null);
    setError(null);
    setPreview(null);
  };

  const handleUpload = async () => {
    if (!file) { setError("Selecciona un fichero."); return; }
    setLoading(true);
    setError(null);
    try {
      const data = await uploadPreview(file);
      setPreview(data);
      onPreviewReady(data);
    } catch (err) {
      setError(
        err.response?.data?.error ||
        err.response?.data?.detail ||
        "Error al subir el fichero. Comprueba el formato."
      );
    } finally {
      setLoading(false);
    }
  };

  return (
    <Box>
      <Typography variant="h6" gutterBottom>
        1. Subir fichero
      </Typography>
      <Typography variant="body2" color="text.secondary" sx={{ mb: 2 }}>
        Sube tu fichero Excel, CSV o TXT. Se detectarán las cabeceras automáticamente
        y podrás definir el esquema en el siguiente paso.
      </Typography>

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
        disabled={loading || !file}
      >
        {loading && <CircularProgress size={20} sx={{ mr: 1 }} color="inherit" />}
        Subir y previsualizar
      </Button>

      {error && (
        <Alert severity="error" sx={{ mt: 2 }}>
          {error}
        </Alert>
      )}

      {preview && (
        <Box sx={{ mt: 3 }}>
          <Alert severity="success" sx={{ mb: 1 }}>
            {preview.detected_headers?.length ?? 0} columnas detectadas ·{" "}
            {preview.total_rows_estimate ?? "?"} filas estimadas
          </Alert>
          <PreviewTable
            headers={preview.detected_headers || []}
            rows={preview.preview_rows || []}
          />
        </Box>
      )}
    </Box>
  );
}
