import React, { useEffect, useState, useCallback, useMemo } from "react";
import {
  Box,
  Typography,
  Paper,
  Stack,
  Autocomplete,
  TextField,
  Button,
  Divider,
  CircularProgress,
  Alert,
  Chip,
  Table,
  TableHead,
  TableBody,
  TableRow,
  TableCell,
  TableContainer,
  TableSortLabel,
  Accordion,
  AccordionSummary,
  AccordionDetails,
  InputAdornment,
  Dialog,
  DialogTitle,
  DialogContent,
  DialogActions,
  DialogContentText,
  IconButton,
  ListItem,
  ListItemText,
  Snackbar,
} from "@mui/material";
import InsightsIcon    from "@mui/icons-material/Insights";
import PlayArrowIcon   from "@mui/icons-material/PlayArrow";
import RestartAltIcon  from "@mui/icons-material/RestartAlt";
import ExpandMoreIcon  from "@mui/icons-material/ExpandMore";
import TableChartIcon  from "@mui/icons-material/TableChart";
import SearchIcon      from "@mui/icons-material/Search";
import CloseIcon       from "@mui/icons-material/Close";
import TouchAppIcon    from "@mui/icons-material/TouchApp";
import BookmarkIcon    from "@mui/icons-material/Bookmark";
import SaveIcon        from "@mui/icons-material/Save";
import DeleteIcon      from "@mui/icons-material/Delete";

import FilterPanel       from "./components/FilterPanel";
import ChartConfigurator from "./components/ChartConfigurator";
import KpiChart          from "./components/KpiChart";
import {
  apiGet,
  apiGetSchemas,
  apiGetTableMeta,
  apiGetTableKpi,
  apiListSavedCharts,
  apiSaveChart,
  apiDeleteSavedChart,
} from "../../services/api";

const TABLE_PAGE_SIZE = 500;

const DEFAULT_CONFIG = {
  metric_field: "",
  metric_agg:   "count",
  group_field:  "",
  group_period: "month",
  chart_type:   "bar",
  limit:        20,
};

// ── Scalar KPI card (sin agrupación) ─────────────────────────────────────────
function ScalarCard({ value, label }) {
  return (
    <Paper
      elevation={0}
      sx={{
        p: 4,
        textAlign: "center",
        borderRadius: 2,
        bgcolor: "primary.main",
        color: "primary.contrastText",
      }}
    >
      <Typography variant="h2" fontWeight="bold">
        {value !== null && value !== undefined
          ? Number(value).toLocaleString("es-ES", { maximumFractionDigits: 2 })
          : "—"}
      </Typography>
      <Typography variant="body1" sx={{ mt: 1, opacity: 0.85 }}>
        {label}
      </Typography>
    </Paper>
  );
}

// ── Tabla completa de datos con búsqueda global y ordenación ─────────────────
function TableDataAccordion({ columns, rows, total, loading, error }) {
  const [searchTerm, setSearchTerm] = useState("");
  const [sortCol,    setSortCol]    = useState(-1);
  const [sortDir,    setSortDir]    = useState("asc");

  const visibleRows = useMemo(() => {
    let result = rows;
    if (searchTerm.trim()) {
      const term = searchTerm.toLowerCase();
      result = rows.filter((row) =>
        row.some((cell) => cell !== null && String(cell).toLowerCase().includes(term))
      );
    }
    if (sortCol >= 0) {
      result = [...result].sort((a, b) => {
        const av = a[sortCol] ?? "";
        const bv = b[sortCol] ?? "";
        const cmp = String(av).localeCompare(String(bv), "es-ES", { numeric: true, sensitivity: "base" });
        return sortDir === "asc" ? cmp : -cmp;
      });
    }
    return result;
  }, [rows, searchTerm, sortCol, sortDir]);

  const handleSort = (colIdx) => {
    if (sortCol === colIdx) {
      if (sortDir === "asc") setSortDir("desc");
      else { setSortCol(-1); setSortDir("asc"); }
    } else {
      setSortCol(colIdx);
      setSortDir("asc");
    }
  };

  const hasMore = total > rows.length;

  return (
    <Accordion
      disableGutters
      elevation={0}
      defaultExpanded
      sx={{
        mt: 2,
        border: "1px solid",
        borderColor: "divider",
        borderRadius: "8px !important",
        overflow: "hidden",
        "&:before": { display: "none" },
      }}
    >
      <AccordionSummary
        expandIcon={<ExpandMoreIcon />}
        sx={{
          px: 2,
          minHeight: 52,
          bgcolor: "action.hover",
          "&.Mui-expanded": { borderBottom: "1px solid", borderColor: "divider" },
        }}
      >
        <Stack direction="row" spacing={1.5} alignItems="center" sx={{ flex: 1 }}>
          <TableChartIcon fontSize="small" color="primary" />
          <Typography variant="subtitle2" fontWeight="bold">
            Datos completos de la tabla
          </Typography>
          {loading ? (
            <CircularProgress size={14} sx={{ ml: 1 }} />
          ) : (
            <Chip
              label={`${rows.length.toLocaleString("es-ES")}${hasMore ? ` / ${total.toLocaleString("es-ES")}` : ""} filas`}
              size="small"
              color="primary"
              variant="outlined"
              sx={{ height: 22, fontSize: 11 }}
            />
          )}
        </Stack>
      </AccordionSummary>

      <AccordionDetails sx={{ p: 0 }}>
        {error && <Alert severity="error" sx={{ m: 2 }}>{error}</Alert>}

        {/* Buscador global */}
        <Box sx={{ p: 1.5, borderBottom: "1px solid", borderColor: "divider", bgcolor: "background.paper" }}>
          <TextField
            size="small"
            placeholder="Buscar en todos los campos…"
            value={searchTerm}
            onChange={(e) => setSearchTerm(e.target.value)}
            InputProps={{
              startAdornment: (
                <InputAdornment position="start">
                  <SearchIcon fontSize="small" />
                </InputAdornment>
              ),
            }}
            fullWidth
          />
          {searchTerm.trim() && (
            <Typography variant="caption" color="text.secondary" sx={{ mt: 0.5, display: "block" }}>
              {visibleRows.length.toLocaleString("es-ES")} coincidencia{visibleRows.length === 1 ? "" : "s"} en {rows.length.toLocaleString("es-ES")} filas cargadas
            </Typography>
          )}
        </Box>

        <TableContainer sx={{ maxHeight: 480 }}>
          <Table size="small" stickyHeader>
            <TableHead>
              <TableRow>
                {columns.map((col, ci) => (
                  <TableCell
                    key={col}
                    sortDirection={sortCol === ci ? sortDir : false}
                    sx={{
                      fontWeight: 700,
                      whiteSpace: "nowrap",
                      bgcolor: "primary.main",
                      color: "primary.contrastText",
                      py: 1.25,
                      "& .MuiTableSortLabel-root": { color: "inherit" },
                      "& .MuiTableSortLabel-root:hover": { color: "rgba(255,255,255,0.85)" },
                      "& .MuiTableSortLabel-root.Mui-active": { color: "inherit" },
                      "& .MuiTableSortLabel-icon": { color: "inherit !important" },
                    }}
                  >
                    <TableSortLabel
                      active={sortCol === ci}
                      direction={sortCol === ci ? sortDir : "asc"}
                      onClick={() => handleSort(ci)}
                    >
                      {col}
                    </TableSortLabel>
                  </TableCell>
                ))}
              </TableRow>
            </TableHead>
            <TableBody>
              {visibleRows.length === 0 ? (
                <TableRow>
                  <TableCell colSpan={columns.length || 1} align="center">
                    <Typography variant="body2" color="text.secondary" sx={{ py: 3 }}>
                      {loading
                        ? "Cargando datos…"
                        : searchTerm.trim()
                          ? `Sin resultados para «${searchTerm}»`
                          : "No hay datos en esta tabla."}
                    </Typography>
                  </TableCell>
                </TableRow>
              ) : (
                visibleRows.map((row, ri) => (
                  <TableRow
                    key={ri}
                    hover
                    sx={{
                      "&:nth-of-type(odd)": { bgcolor: "action.hover" },
                      "&:hover": { bgcolor: "action.selected !important" },
                    }}
                  >
                    {row.map((cell, ci) => (
                      <TableCell key={ci} sx={{ whiteSpace: "nowrap", py: 0.75, fontSize: 13 }}>
                        {cell === null || cell === undefined
                          ? <Typography variant="caption" color="text.disabled" fontStyle="italic">NULL</Typography>
                          : String(cell)}
                      </TableCell>
                    ))}
                  </TableRow>
                ))
              )}
            </TableBody>
          </Table>
        </TableContainer>

        {hasMore && (
          <Box sx={{ p: 1, textAlign: "center", borderTop: "1px solid", borderColor: "divider", bgcolor: "background.default" }}>
            <Typography variant="caption" color="text.secondary">
              Mostrando las primeras {rows.length.toLocaleString("es-ES")} de {total.toLocaleString("es-ES")} filas totales
            </Typography>
          </Box>
        )}
      </AccordionDetails>
    </Accordion>
  );
}

// ── Modal de drill-down: filas de la tabla correspondientes al segmento ──────
function DrilldownModal({ open, onClose, groupField, groupLabel, groupValue, columns, rows, aggLabel }) {
  const [searchTerm, setSearchTerm] = useState("");
  const [sortCol,    setSortCol]    = useState(-1);
  const [sortDir,    setSortDir]    = useState("asc");

  // Reset interno al cerrar
  useEffect(() => {
    if (!open) {
      setSearchTerm("");
      setSortCol(-1);
      setSortDir("asc");
    }
  }, [open]);

  const visibleRows = useMemo(() => {
    let result = rows;
    if (searchTerm.trim()) {
      const term = searchTerm.toLowerCase();
      result = rows.filter((row) =>
        row.some((cell) => cell !== null && String(cell).toLowerCase().includes(term))
      );
    }
    if (sortCol >= 0) {
      result = [...result].sort((a, b) => {
        const av = a[sortCol] ?? "";
        const bv = b[sortCol] ?? "";
        const cmp = String(av).localeCompare(String(bv), "es-ES", { numeric: true, sensitivity: "base" });
        return sortDir === "asc" ? cmp : -cmp;
      });
    }
    return result;
  }, [rows, searchTerm, sortCol, sortDir]);

  const handleSort = (colIdx) => {
    if (sortCol === colIdx) {
      if (sortDir === "asc") setSortDir("desc");
      else { setSortCol(-1); setSortDir("asc"); }
    } else {
      setSortCol(colIdx);
      setSortDir("asc");
    }
  };

  return (
    <Dialog open={open} onClose={onClose} maxWidth="xl" fullWidth>
      <DialogTitle sx={{ pr: 6, bgcolor: "primary.main", color: "primary.contrastText" }}>
        <Stack direction="row" alignItems="center" spacing={1}>
          <TouchAppIcon fontSize="small" />
          <Typography variant="h6" component="span" fontWeight="bold">
            Detalle del segmento
          </Typography>
        </Stack>
        <Typography variant="body2" sx={{ mt: 0.5, opacity: 0.9 }}>
          {groupField ? <><strong>{groupField}</strong> = </> : null}
          <Chip
            label={groupLabel ?? "—"}
            size="small"
            sx={{ bgcolor: "rgba(255,255,255,0.2)", color: "inherit", fontWeight: "bold", height: 22 }}
          />
          {aggLabel && groupValue !== null && groupValue !== undefined && (
            <Typography component="span" variant="body2" sx={{ ml: 1, opacity: 0.9 }}>
              · {aggLabel}: <strong>{Number(groupValue).toLocaleString("es-ES", { maximumFractionDigits: 2 })}</strong>
            </Typography>
          )}
        </Typography>
        <IconButton
          aria-label="close"
          onClick={onClose}
          sx={{ position: "absolute", right: 8, top: 8, color: "inherit" }}
        >
          <CloseIcon />
        </IconButton>
      </DialogTitle>

      <DialogContent sx={{ p: 0 }}>
        {/* Buscador */}
        <Box sx={{ p: 1.5, borderBottom: "1px solid", borderColor: "divider" }}>
          <Stack direction="row" spacing={2} alignItems="center">
            <TextField
              size="small"
              placeholder="Buscar dentro del segmento…"
              value={searchTerm}
              onChange={(e) => setSearchTerm(e.target.value)}
              InputProps={{
                startAdornment: (
                  <InputAdornment position="start">
                    <SearchIcon fontSize="small" />
                  </InputAdornment>
                ),
              }}
              sx={{ flex: 1 }}
            />
            <Chip
              icon={<TableChartIcon />}
              label={`${visibleRows.length.toLocaleString("es-ES")} de ${rows.length.toLocaleString("es-ES")} filas`}
              color="primary"
              variant="outlined"
            />
          </Stack>
        </Box>

        <TableContainer sx={{ maxHeight: "65vh" }}>
          <Table size="small" stickyHeader>
            <TableHead>
              <TableRow>
                {columns.map((col, ci) => (
                  <TableCell
                    key={col}
                    sortDirection={sortCol === ci ? sortDir : false}
                    sx={{
                      fontWeight: 700,
                      whiteSpace: "nowrap",
                      bgcolor: "primary.main",
                      color: "primary.contrastText",
                      py: 1.25,
                      "& .MuiTableSortLabel-root": { color: "inherit" },
                      "& .MuiTableSortLabel-root:hover": { color: "rgba(255,255,255,0.85)" },
                      "& .MuiTableSortLabel-root.Mui-active": { color: "inherit" },
                      "& .MuiTableSortLabel-icon": { color: "inherit !important" },
                    }}
                  >
                    <TableSortLabel
                      active={sortCol === ci}
                      direction={sortCol === ci ? sortDir : "asc"}
                      onClick={() => handleSort(ci)}
                    >
                      {col}
                    </TableSortLabel>
                  </TableCell>
                ))}
              </TableRow>
            </TableHead>
            <TableBody>
              {visibleRows.length === 0 ? (
                <TableRow>
                  <TableCell colSpan={columns.length || 1} align="center">
                    <Typography variant="body2" color="text.secondary" sx={{ py: 3 }}>
                      {searchTerm.trim()
                        ? `Sin resultados para «${searchTerm}» dentro del segmento`
                        : "Ninguna fila coincide con este segmento."}
                    </Typography>
                  </TableCell>
                </TableRow>
              ) : (
                visibleRows.map((row, ri) => (
                  <TableRow
                    key={ri}
                    hover
                    sx={{
                      "&:nth-of-type(odd)": { bgcolor: "action.hover" },
                      "&:hover": { bgcolor: "action.selected !important" },
                    }}
                  >
                    {row.map((cell, ci) => (
                      <TableCell key={ci} sx={{ whiteSpace: "nowrap", py: 0.75, fontSize: 13 }}>
                        {cell === null || cell === undefined
                          ? <Typography variant="caption" color="text.disabled" fontStyle="italic">NULL</Typography>
                          : String(cell)}
                      </TableCell>
                    ))}
                  </TableRow>
                ))
              )}
            </TableBody>
          </Table>
        </TableContainer>
      </DialogContent>
    </Dialog>
  );
}

// ── Helper: matching de label de grupo contra valor crudo de celda ───────────
function matchesGroupLabel(cell, label, fieldType) {
  if (cell === null || cell === undefined) return label === null || label === "—";
  if (label === null || label === undefined) return false;
  const cellStr  = String(cell);
  const labelStr = String(label);
  // Fechas con period grouping → match por prefijo (ej. "2024-01" coincide con "2024-01-15 10:30:00")
  if (fieldType === "date" || fieldType === "datetime") {
    return cellStr.startsWith(labelStr);
  }
  // Resto → comparación case-insensitive exacta
  return cellStr.toLowerCase() === labelStr.toLowerCase();
}

// ── Componente principal ───────────────────────────────────────────────────────
export default function AnalyticsDashboard() {
  const [schemas, setSchemas]               = useState([]);
  const [selectedSchema, setSelectedSchema] = useState(null);
  const [fields, setFields]                 = useState([]);
  const [filters, setFilters]               = useState([]);
  const [config, setConfig]                 = useState(DEFAULT_CONFIG);
  const [kpiData, setKpiData]               = useState(null);
  const [loading, setLoading]               = useState(false);
  const [error, setError]                   = useState(null);
  const [schemasLoading, setSchemasLoading] = useState(true);

  // ── Full table data (for "Datos completos" accordion) ─────────────────────
  const [tableRows,    setTableRows]    = useState([]);
  const [tableColumns, setTableColumns] = useState([]);
  const [tableTotal,   setTableTotal]   = useState(0);
  const [tableLoading, setTableLoading] = useState(false);
  const [tableError,   setTableError]   = useState(null);

  // ── Drill-down modal ──────────────────────────────────────────────────────
  const [drilldown, setDrilldown] = useState({
    open: false,
    label: null,
    value: null,
    rows: [],
  });

  // ── Saved chart configurations ────────────────────────────────────────────
  const [savedCharts,    setSavedCharts]    = useState([]);
  const [savedLoading,   setSavedLoading]   = useState(false);
  const [saveDialogOpen, setSaveDialogOpen] = useState(false);
  const [saveName,       setSaveName]       = useState("");
  const [saving,         setSaving]         = useState(false);
  const [pendingChart,   setPendingChart]   = useState(null);   // config a aplicar tras cargar fields
  const [snackbar,       setSnackbar]       = useState({ open: false, message: "", severity: "success" });

  useEffect(() => {
    setSchemasLoading(true);
    apiGetSchemas()
      .then((data) => setSchemas(data.results ?? data))
      .catch(() => setSchemas([]))
      .finally(() => setSchemasLoading(false));
  }, []);

  // Cargar lista de configuraciones guardadas
  const refreshSavedCharts = useCallback(() => {
    setSavedLoading(true);
    apiListSavedCharts()
      .then((data) => setSavedCharts(data.results ?? data ?? []))
      .catch(() => setSavedCharts([]))
      .finally(() => setSavedLoading(false));
  }, []);

  useEffect(() => { refreshSavedCharts(); }, [refreshSavedCharts]);

  // Aplica config + filtros pendientes una vez los `fields` se han cargado
  // (la selección de schema dispara un fetch async; este efecto espera ese fetch).
  useEffect(() => {
    if (!pendingChart) return;
    if (!selectedSchema || selectedSchema.table_name !== pendingChart.table_name) return;
    if (fields.length === 0) return;
    setConfig({ ...DEFAULT_CONFIG, ...(pendingChart.config || {}) });
    setFilters(pendingChart.filters || []);
    setPendingChart(null);
  }, [pendingChart, selectedSchema, fields]);

  useEffect(() => {
    if (!selectedSchema?.table_name) {
      setFields([]);
      setFilters([]);
      setConfig(DEFAULT_CONFIG);
      setKpiData(null);
      setTableRows([]);
      setTableColumns([]);
      setTableTotal(0);
      setTableError(null);
      return;
    }
    apiGetTableMeta()
      .then((data) => {
        const list  = data.results ?? data;
        const found = list.find((t) => t.table_name === selectedSchema.table_name);
        setFields(found?.fields ?? []);
      })
      .catch(() => setFields([]));
    setFilters([]);
    setConfig(DEFAULT_CONFIG);
    setKpiData(null);

    // Carga de datos completos para el accordion inferior
    setTableLoading(true);
    setTableError(null);
    setTableRows([]);
    setTableColumns([]);
    setTableTotal(0);
    apiGet(`/api/ingestion/tables/${selectedSchema.table_name}/data/`, {
      view: "active",
      page: 1,
      page_size: TABLE_PAGE_SIZE,
    })
      .then((data) => {
        setTableColumns(data.columns || []);
        setTableRows(data.rows || []);
        setTableTotal(data.total || 0);
      })
      .catch(() => setTableError("Error al cargar los datos de la tabla."))
      .finally(() => setTableLoading(false));
  }, [selectedSchema]);

  const updateConfig = useCallback((patch) => {
    setConfig((prev) => ({ ...prev, ...patch }));
  }, []);

  const runKpi = useCallback(async () => {
    if (!selectedSchema?.table_name) return;

    if (config.metric_agg !== "count" && !config.metric_field) {
      setError("Selecciona un campo métrica para la agregación elegida.");
      return;
    }

    setLoading(true);
    setError(null);
    setKpiData(null);

    const body = {
      metric_field: config.metric_agg === "count" ? "" : config.metric_field,
      metric_agg:   config.metric_agg,
      group_field:  config.group_field || undefined,
      group_period: config.group_period,
      filters:      filters.filter((f) => f.field && f.op),
      limit:        config.limit,
    };

    try {
      const result = await apiGetTableKpi(selectedSchema.table_name, body);
      setKpiData(result);
    } catch (err) {
      const msg = err?.response?.data?.error ?? "Error al obtener los datos. Revisa la configuración.";
      setError(msg);
    } finally {
      setLoading(false);
    }
  }, [selectedSchema, config, filters]);

  const reset = () => {
    setFilters([]);
    setConfig(DEFAULT_CONFIG);
    setKpiData(null);
    setError(null);
  };

  // ── Drill-down: filtrar tableRows por el segmento clicado ─────────────────
  const handleSegmentClick = useCallback((idx, label, value) => {
    if (!config.group_field || tableColumns.length === 0) return;
    const colIdx = tableColumns.indexOf(config.group_field);
    if (colIdx < 0) return;
    const fieldType = fields.find((f) => f.name === config.group_field)?.type ?? "string";
    const matchingRows = tableRows.filter((row) => matchesGroupLabel(row[colIdx], label, fieldType));
    setDrilldown({ open: true, label, value, rows: matchingRows });
  }, [config.group_field, tableColumns, tableRows, fields]);

  const closeDrilldown = () => setDrilldown((d) => ({ ...d, open: false }));

  // ── Saved charts: cargar, guardar y borrar ────────────────────────────────
  const handleLoadSavedChart = useCallback((chart) => {
    if (!chart) return;
    const schema = schemas.find((s) => s.table_name === chart.table_name)
                ?? schemas.find((s) => s.id === chart.schema_id);
    if (!schema) {
      setSnackbar({
        open: true,
        message: `La tabla "${chart.table_name}" de esta configuración ya no existe.`,
        severity: "warning",
      });
      return;
    }
    if (selectedSchema?.table_name === schema.table_name && fields.length > 0) {
      // misma tabla ya cargada → aplicamos directamente
      setConfig({ ...DEFAULT_CONFIG, ...(chart.config || {}) });
      setFilters(chart.filters || []);
    } else {
      // cambiamos de schema; el efecto pendingChart aplicará config/filtros cuando lleguen los fields
      setPendingChart(chart);
      setSelectedSchema(schema);
    }
    setSnackbar({ open: true, message: `Configuración «${chart.name}» cargada.`, severity: "success" });
  }, [schemas, selectedSchema, fields]);

  const openSaveDialog = () => {
    setSaveName("");
    setSaveDialogOpen(true);
  };

  const handleSaveChart = useCallback(async () => {
    const name = saveName.trim();
    if (!name) return;
    if (!selectedSchema?.table_name) return;
    setSaving(true);
    try {
      await apiSaveChart({
        name,
        table_name: selectedSchema.table_name,
        schema_id:  selectedSchema.id,
        config,
        filters,
      });
      setSaveDialogOpen(false);
      setSnackbar({ open: true, message: `Configuración «${name}» guardada.`, severity: "success" });
      refreshSavedCharts();
    } catch (err) {
      const msg = err?.response?.data?.error ?? "No se pudo guardar la configuración.";
      setSnackbar({ open: true, message: msg, severity: "error" });
    } finally {
      setSaving(false);
    }
  }, [saveName, selectedSchema, config, filters, refreshSavedCharts]);

  const handleDeleteSavedChart = useCallback(async (chart, e) => {
    e?.stopPropagation();
    try {
      await apiDeleteSavedChart(chart.id);
      setSnackbar({ open: true, message: `«${chart.name}» eliminada.`, severity: "info" });
      refreshSavedCharts();
    } catch {
      setSnackbar({ open: true, message: "No se pudo eliminar la configuración.", severity: "error" });
    }
  }, [refreshSavedCharts]);

  const hasGroups = kpiData?.results?.some((r) => r.group !== null);
  const isScalar  = kpiData && !hasGroups;
  const aggLabel  = config.metric_agg === "count"
    ? "Conteo de filas"
    : `${config.metric_agg.toUpperCase()} de ${config.metric_field}`;

  return (
    <Box>
      {/* ── Header ──────────────────────────────────────────────────────── */}
      <Stack
        direction={{ xs: "column", md: "row" }}
        alignItems={{ xs: "stretch", md: "center" }}
        justifyContent="space-between"
        spacing={1.5}
        sx={{ mb: 3 }}
      >
        <Stack direction="row" alignItems="center" spacing={1}>
          <InsightsIcon color="primary" />
          <Typography variant="h5" fontWeight="bold">
            Analytics de datos importados
          </Typography>
        </Stack>

        {/* Selector de configuraciones guardadas + botón guardar */}
        <Stack direction="row" spacing={1} alignItems="center">
          <Autocomplete
            options={savedCharts}
            getOptionLabel={(o) => o?.name ?? ""}
            value={null}
            blurOnSelect
            clearOnBlur
            onChange={(_, val) => val && handleLoadSavedChart(val)}
            size="small"
            sx={{ width: 280 }}
            loading={savedLoading}
            disabled={savedLoading}
            noOptionsText="Sin configuraciones guardadas"
            renderOption={(props, option) => (
              <ListItem
                {...props}
                key={option.id}
                secondaryAction={
                  <IconButton
                    edge="end"
                    size="small"
                    onClick={(e) => handleDeleteSavedChart(option, e)}
                    sx={{ color: "error.light" }}
                  >
                    <DeleteIcon fontSize="small" />
                  </IconButton>
                }
              >
                <ListItemText
                  primary={option.name}
                  secondary={option.table_name}
                  primaryTypographyProps={{ variant: "body2", fontWeight: 500 }}
                  secondaryTypographyProps={{ variant: "caption" }}
                />
              </ListItem>
            )}
            renderInput={(params) => (
              <TextField
                {...params}
                label="Cargar configuración"
                placeholder="Selecciona una guardada…"
                InputProps={{
                  ...params.InputProps,
                  startAdornment: (
                    <>
                      <BookmarkIcon fontSize="small" color="action" sx={{ ml: 0.5, mr: -0.5 }} />
                      {params.InputProps.startAdornment}
                    </>
                  ),
                }}
              />
            )}
          />
          <Button
            variant="outlined"
            startIcon={<SaveIcon />}
            onClick={openSaveDialog}
            disabled={!selectedSchema || fields.length === 0}
            size="small"
          >
            Guardar
          </Button>
        </Stack>
      </Stack>

      {/* ── Fila superior: 3 tarjetas de configuración en horizontal ──── */}
      <Box
        sx={{
          display: "grid",
          gridTemplateColumns: {
            xs: "1fr",
            md: selectedSchema && fields.length > 0 ? "0.8fr 2fr 1.2fr" : "1fr",
          },
          gap: 2,
          alignItems: "stretch",
          mb: 3,
        }}
      >
        {/* 1. Selector de tabla */}
        <Paper elevation={2} sx={{ p: 2.5, borderRadius: 2 }}>
          <Typography variant="subtitle2" fontWeight="bold" sx={{ mb: 1.5 }}>
            1. Selecciona tabla
          </Typography>
          <Autocomplete
            options={schemas}
            getOptionLabel={(s) => `${s.name} (${s.table_name})`}
            value={selectedSchema}
            onChange={(_, val) => setSelectedSchema(val)}
            size="small"
            loading={schemasLoading}
            renderInput={(params) => (
              <TextField {...params} label="Tabla de datos" placeholder="Elige un esquema importado" />
            )}
            isOptionEqualToValue={(o, v) => o.id === v.id}
            clearOnEscape
            noOptionsText="Sin tablas disponibles"
          />
        </Paper>

        {/* 2. Filtros */}
        {selectedSchema && fields.length > 0 && (
          <Paper elevation={2} sx={{ p: 2.5, borderRadius: 2 }}>
            <Typography variant="subtitle2" fontWeight="bold" sx={{ mb: 1 }}>
              2. Filtros
            </Typography>
            <Typography variant="caption" color="text.secondary" sx={{ display: "block", mb: 1.5 }}>
              Los controles se adaptan al tipo de cada campo.
            </Typography>
            <FilterPanel fields={fields} filters={filters} onChange={setFilters} />
          </Paper>
        )}

        {/* 3. Métrica y visualización */}
        {selectedSchema && fields.length > 0 && (
          <Paper elevation={2} sx={{ p: 2.5, borderRadius: 2 }}>
            <Typography variant="subtitle2" fontWeight="bold" sx={{ mb: 1 }}>
              3. Métrica y visualización
            </Typography>
            <ChartConfigurator fields={fields} config={config} onChange={updateConfig} />
          </Paper>
        )}
      </Box>

      {/* ── Acciones ──────────────────────────────────────────────────── */}
      {selectedSchema && (
        <Stack direction="row" spacing={1} sx={{ mb: 3 }}>
          <Button
            variant="contained"
            startIcon={loading ? <CircularProgress size={16} color="inherit" /> : <PlayArrowIcon />}
            onClick={runKpi}
            disabled={loading || fields.length === 0}
            size="large"
          >
            {loading ? "Calculando…" : "Generar gráfico"}
          </Button>
          <Button
            variant="outlined"
            startIcon={<RestartAltIcon />}
            onClick={reset}
            disabled={loading}
            size="large"
          >
            Reset
          </Button>
        </Stack>
      )}

      {/* ── Panel de resultados — ancho completo ──────────────────────── */}
      <Box>
        {/* Estado vacío */}
        {!selectedSchema && (
          <Paper
            elevation={0}
            sx={{
              p: 8,
              textAlign: "center",
              borderRadius: 2,
              border: "2px dashed",
              borderColor: "divider",
              display: "flex",
              flexDirection: "column",
              alignItems: "center",
              justifyContent: "center",
              gap: 1.5,
            }}
          >
            <InsightsIcon sx={{ fontSize: 64, color: "text.disabled" }} />
            <Typography variant="h6" color="text.secondary">
              Selecciona una tabla para empezar
            </Typography>
            <Typography variant="body2" color="text.disabled" sx={{ maxWidth: 420 }}>
              Elige un esquema importado arriba, configura los filtros y la métrica, y pulsa «Generar gráfico».
            </Typography>
          </Paper>
        )}

        {/* Sin campos */}
        {selectedSchema && fields.length === 0 && !schemasLoading && (
          <Alert severity="warning">
            La tabla <strong>{selectedSchema.table_name}</strong> no tiene campos definidos o aún no se han importado datos.
          </Alert>
        )}

        {/* Error */}
        {error && (
          <Alert severity="error" sx={{ mb: 2 }} onClose={() => setError(null)}>
            {error}
          </Alert>
        )}

        {/* Resultados */}
        {kpiData && (
          <Paper elevation={2} sx={{ p: 3, borderRadius: 2 }}>
            {/* Cabecera del resultado */}
            <Stack
              direction="row"
              justifyContent="space-between"
              alignItems="flex-start"
              flexWrap="wrap"
              gap={1}
              sx={{ mb: 1.5 }}
            >
              <Box>
                <Typography variant="h6" fontWeight="bold">
                  {aggLabel}
                  {config.group_field && (
                    <Typography component="span" variant="h6" color="text.secondary" fontWeight="normal">
                      {" "}por {config.group_field}
                    </Typography>
                  )}
                </Typography>
                <Typography variant="caption" color="text.secondary">
                  Tabla: <strong>{selectedSchema.table_name}</strong>
                  {filters.length > 0 && (
                    <> · <Chip label={`${filters.length} filtro${filters.length > 1 ? "s" : ""}`} size="small" color="primary" variant="outlined" sx={{ height: 18, fontSize: 11, ml: 0.5 }} /></>
                  )}
                </Typography>
              </Box>
              <Chip
                label={`${kpiData.total_groups} ${kpiData.total_groups === 1 ? "resultado" : "resultados"}`}
                size="small"
                color="primary"
                variant="outlined"
              />
            </Stack>

            <Divider sx={{ mb: 2.5 }} />

            {/* Resultado escalar */}
            {isScalar && (
              <ScalarCard value={kpiData.results[0]?.value} label={aggLabel} />
            )}

            {/* Gráfico — ocupa el 100 % del ancho */}
            {hasGroups && (
              <>
                <Stack direction="row" alignItems="center" spacing={0.5} sx={{ mb: 1 }}>
                  <TouchAppIcon fontSize="small" sx={{ color: "primary.main" }} />
                  <Typography variant="caption" color="text.secondary">
                    Haz click en una {config.chart_type === "doughnut" ? "porción" : config.chart_type === "line" ? "punto" : "barra"} para ver los registros que la componen
                  </Typography>
                </Stack>
                <KpiChart
                  data={kpiData.results}
                  chartType={config.chart_type}
                  metric_agg={config.metric_agg}
                  metric_field={config.metric_field}
                  height={460}
                  onSegmentClick={handleSegmentClick}
                />
              </>
            )}

            {/* Tabla completa de datos — acordeón colapsable con búsqueda + ordenación */}
            <TableDataAccordion
              columns={tableColumns}
              rows={tableRows}
              total={tableTotal}
              loading={tableLoading}
              error={tableError}
            />
          </Paper>
        )}
      </Box>

      {/* ── Modal de drill-down ──────────────────────────────────────────── */}
      <DrilldownModal
        open={drilldown.open}
        onClose={closeDrilldown}
        groupField={config.group_field}
        groupLabel={drilldown.label}
        groupValue={drilldown.value}
        columns={tableColumns}
        rows={drilldown.rows}
        aggLabel={aggLabel}
      />

      {/* ── Diálogo: Guardar configuración ────────────────────────────────── */}
      <Dialog open={saveDialogOpen} onClose={() => setSaveDialogOpen(false)} maxWidth="xs" fullWidth>
        <DialogTitle>
          <Stack direction="row" alignItems="center" spacing={1}>
            <SaveIcon fontSize="small" color="primary" />
            <span>Guardar configuración</span>
          </Stack>
        </DialogTitle>
        <DialogContent>
          <DialogContentText sx={{ mb: 2 }}>
            Se guardará tabla, filtros, métrica y tipo de gráfico. Si reutilizas un nombre existente, la configuración se sobrescribirá.
          </DialogContentText>
          <TextField
            autoFocus
            fullWidth
            size="small"
            label="Nombre"
            placeholder="ej. Ventas mensuales por región"
            value={saveName}
            onChange={(e) => setSaveName(e.target.value)}
            onKeyDown={(e) => { if (e.key === "Enter" && saveName.trim() && !saving) handleSaveChart(); }}
            inputProps={{ maxLength: 120 }}
            helperText={`${saveName.length}/120`}
          />
        </DialogContent>
        <DialogActions>
          <Button onClick={() => setSaveDialogOpen(false)} disabled={saving}>Cancelar</Button>
          <Button
            variant="contained"
            startIcon={saving ? <CircularProgress size={16} color="inherit" /> : <SaveIcon />}
            onClick={handleSaveChart}
            disabled={!saveName.trim() || saving}
          >
            Guardar
          </Button>
        </DialogActions>
      </Dialog>

      {/* ── Snackbar ──────────────────────────────────────────────────────── */}
      <Snackbar
        open={snackbar.open}
        autoHideDuration={3500}
        onClose={() => setSnackbar((s) => ({ ...s, open: false }))}
        anchorOrigin={{ vertical: "bottom", horizontal: "right" }}
      >
        <Alert
          severity={snackbar.severity}
          variant="filled"
          onClose={() => setSnackbar((s) => ({ ...s, open: false }))}
          sx={{ width: "100%" }}
        >
          {snackbar.message}
        </Alert>
      </Snackbar>
    </Box>
  );
}
