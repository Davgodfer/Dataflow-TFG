import React, { useState, useEffect, useCallback, useRef, useMemo } from "react";
import {
  Box,
  Typography,
  List,
  ListItemButton,
  ListItemText,
  Chip,
  Tabs,
  Tab,
  Table,
  TableHead,
  TableBody,
  TableRow,
  TableCell,
  TableSortLabel,
  TableContainer,
  Paper,
  CircularProgress,
  Alert,
  Divider,
  IconButton,
  Dialog,
  DialogTitle,
  DialogContent,
  DialogContentText,
  DialogActions,
  Button,
  Tooltip,
  TextField,
  InputAdornment,
} from "@mui/material";
import StorageIcon from "@mui/icons-material/Storage";
import DeleteIcon  from "@mui/icons-material/Delete";
import SearchIcon  from "@mui/icons-material/Search";
import { apiGet, apiDelete } from "../../services/api";

const VIEWS = ["active", "staging", "historico"];
const VIEW_LABELS = { active: "Activa", staging: "Staging", historico: "Histórico" };
const VIEW_COLORS = { active: "success", staging: "warning", historico: "default" };
const PAGE_SIZE = 50;

function RowCountChip({ count, view }) {
  if (count < 0) return <Chip label="—" size="small" />;
  return (
    <Chip
      label={count.toLocaleString()}
      size="small"
      color={VIEW_COLORS[view]}
      variant="outlined"
    />
  );
}

export default function DataViewer() {
  // ── Table list ────────────────────────────────────────────────────────────
  const [tables,        setTables]        = useState([]);
  const [loadingTables, setLoadingTables] = useState(true);
  const [selectedTable, setSelectedTable] = useState(null);
  const [currentView,   setCurrentView]   = useState(0);

  // ── Data panel ────────────────────────────────────────────────────────────
  const [columns,        setColumns]        = useState([]);
  const [rows,           setRows]           = useState([]);
  const [total,          setTotal]          = useState(0);
  const [hasMore,        setHasMore]        = useState(false);
  const [loadingInitial, setLoadingInitial] = useState(false);
  const [loadingMore,    setLoadingMore]    = useState(false);
  const [dataError,      setDataError]      = useState("");

  // Refs so the scroll callback never has stale closures
  const loadingMoreRef = useRef(false);
  const hasMoreRef     = useRef(false);
  const nextPageRef    = useRef(2);
  const tableNameRef   = useRef(null);
  const viewIndexRef   = useRef(0);
  const sentinelRef    = useRef(null);
  const observerRef    = useRef(null);

  // ── Search & sort ─────────────────────────────────────────────────────────
  const [searchTerm, setSearchTerm] = useState("");
  const [sortCol,    setSortCol]    = useState(-1);
  const [sortDir,    setSortDir]    = useState("asc");

  // ── Delete dialog ─────────────────────────────────────────────────────────
  const [deleteTarget, setDeleteTarget] = useState(null);
  const [deleting,     setDeleting]     = useState(false);
  const [deleteError,  setDeleteError]  = useState("");

  // ── Load table list ───────────────────────────────────────────────────────
  useEffect(() => {
    apiGet("/api/ingestion/tables/")
      .then((d) => { setTables(Array.isArray(d) ? d : []); setLoadingTables(false); })
      .catch(()  => setLoadingTables(false));
  }, []);

  // ── Stable loadMore (reads from refs, never stale) ────────────────────────
  const loadMore = useCallback(async () => {
    if (loadingMoreRef.current || !hasMoreRef.current || !tableNameRef.current) return;

    loadingMoreRef.current = true;
    setLoadingMore(true);

    try {
      const data = await apiGet(
        `/api/ingestion/tables/${tableNameRef.current}/data/`,
        { view: VIEWS[viewIndexRef.current], page: nextPageRef.current, page_size: PAGE_SIZE }
      );
      setRows((prev) => [...prev, ...(data.rows || [])]);
      const more = nextPageRef.current < (data.total_pages || 1);
      hasMoreRef.current = more;
      setHasMore(more);
      nextPageRef.current += 1;
    } catch {
      // silent — user can still see already-loaded rows
    } finally {
      loadingMoreRef.current = false;
      setLoadingMore(false);
    }
  }, []); // Intentionally empty — all live values come from refs

  // ── Wire up IntersectionObserver whenever sentinel or rows change ─────────
  useEffect(() => {
    const el = sentinelRef.current;
    if (!el) return;

    // Clean up any previous observer
    observerRef.current?.disconnect();

    const observer = new IntersectionObserver(
      (entries) => { if (entries[0].isIntersecting) loadMore(); },
      { threshold: 0.1 }
    );
    observer.observe(el);
    observerRef.current = observer;

    return () => observer.disconnect();
  // Re-attach after each page load so the sentinel is always observed
  // eslint-disable-next-line react-hooks/exhaustive-deps
  }, [rows, loadMore]);

  // ── Initial / reset load ──────────────────────────────────────────────────
  const loadInitial = useCallback(async (tableName, viewIndex) => {
    // Sync refs immediately so loadMore never uses stale values
    tableNameRef.current   = tableName;
    viewIndexRef.current   = viewIndex;
    nextPageRef.current    = 2;
    hasMoreRef.current     = false;
    loadingMoreRef.current = false;

    setLoadingInitial(true);
    setDataError("");
    setRows([]);
    setColumns([]);
    setHasMore(false);
    setTotal(0);

    try {
      const data = await apiGet(`/api/ingestion/tables/${tableName}/data/`, {
        view: VIEWS[viewIndex],
        page: 1,
        page_size: PAGE_SIZE,
      });
      setColumns(data.columns || []);
      setRows(data.rows || []);
      setTotal(data.total || 0);
      const more = 1 < (data.total_pages || 1);
      hasMoreRef.current = more;
      setHasMore(more);
    } catch {
      setDataError("Error al cargar los datos de la tabla.");
    } finally {
      setLoadingInitial(false);
    }
  }, []);

  // ── Event handlers ────────────────────────────────────────────────────────
  const resetSearchSort = () => {
    setSearchTerm("");
    setSortCol(-1);
    setSortDir("asc");
  };

  const handleSort = (colIdx) => {
    if (sortCol === colIdx) {
      if (sortDir === "asc") setSortDir("desc");
      else { setSortCol(-1); setSortDir("asc"); }
    } else {
      setSortCol(colIdx);
      setSortDir("asc");
    }
  };

  const handleSelectTable = (tbl) => {
    setSelectedTable(tbl);
    setCurrentView(0);
    resetSearchSort();
    loadInitial(tbl.table_name, 0);
  };

  const handleViewChange = (_, newVal) => {
    setCurrentView(newVal);
    resetSearchSort();
    if (selectedTable) loadInitial(selectedTable.table_name, newVal);
  };

  const handleDeleteClick = (e, tbl) => {
    e.stopPropagation();
    setDeleteTarget(tbl);
    setDeleteError("");
  };

  const handleDeleteConfirm = async () => {
    if (!deleteTarget) return;
    setDeleting(true);
    setDeleteError("");
    try {
      await apiDelete(`/api/ingestion/schemas/${deleteTarget.schema_id}/`);
      setTables((prev) => prev.filter((t) => t.table_name !== deleteTarget.table_name));
      if (selectedTable?.table_name === deleteTarget.table_name) {
        setSelectedTable(null);
        setColumns([]); setRows([]); setTotal(0); setHasMore(false);
        hasMoreRef.current = false; tableNameRef.current = null;
      }
      setDeleteTarget(null);
    } catch (e) {
      setDeleteError(e?.response?.data?.error || "Error al eliminar el esquema.");
    } finally {
      setDeleting(false);
    }
  };

  // ── Derived: search + sort applied to loaded rows ─────────────────────────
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

  // ── Render ────────────────────────────────────────────────────────────────
  return (
    <>
      <Box sx={{ display: "flex", gap: 2, height: "calc(100vh - 120px)" }}>

        {/* ── Left panel: table list ────────────────────────────────────── */}
        <Paper sx={{ width: 270, flexShrink: 0, display: "flex", flexDirection: "column", overflow: "hidden" }}>
          <Typography variant="subtitle2" sx={{ px: 2, py: 1.5, fontWeight: 600, flexShrink: 0 }}>
            Tablas registradas
          </Typography>
          <Divider />

          {loadingTables && (
            <Box sx={{ display: "flex", justifyContent: "center", py: 3 }}>
              <CircularProgress size={24} />
            </Box>
          )}
          {!loadingTables && tables.length === 0 && (
            <Typography variant="body2" color="text.secondary" sx={{ px: 2, py: 2 }}>
              No hay esquemas definidos aún. Crea uno desde Importar.
            </Typography>
          )}

          <List dense disablePadding sx={{ flex: 1, overflow: "auto" }}>
            {tables.map((tbl) => (
              <ListItemButton
                key={tbl.table_name}
                selected={selectedTable?.table_name === tbl.table_name}
                onClick={() => handleSelectTable(tbl)}
                sx={{ borderRadius: 1, mx: 0.5, mb: 0.5, pr: 0.5 }}
              >
                <StorageIcon fontSize="small" sx={{ mr: 1, color: "text.secondary", flexShrink: 0 }} />
                <ListItemText
                  primary={tbl.schema_name}
                  secondary={
                    <Box sx={{ display: "flex", gap: 0.5, mt: 0.3, flexWrap: "wrap" }}>
                      <RowCountChip count={tbl.row_count_active}    view="active" />
                      <RowCountChip count={tbl.row_count_historico}  view="historico" />
                    </Box>
                  }
                  primaryTypographyProps={{ variant: "body2", fontWeight: 500 }}
                />
                <Tooltip title="Eliminar tabla" placement="right">
                  <IconButton
                    size="small"
                    onClick={(e) => handleDeleteClick(e, tbl)}
                    sx={{ ml: 0.5, color: "error.light", opacity: 0.6, "&:hover": { opacity: 1 } }}
                  >
                    <DeleteIcon fontSize="small" />
                  </IconButton>
                </Tooltip>
              </ListItemButton>
            ))}
          </List>
        </Paper>

        {/* ── Right panel: data viewer ──────────────────────────────────── */}
        <Box sx={{ flex: 1, display: "flex", flexDirection: "column", minWidth: 0, overflow: "hidden" }}>
          {!selectedTable ? (
            <Paper sx={{ p: 4, flex: 1, display: "flex", alignItems: "center", justifyContent: "center" }}>
              <Typography color="text.secondary">
                Selecciona una tabla de la lista para ver sus datos.
              </Typography>
            </Paper>
          ) : (
            <Paper sx={{ flex: 1, display: "flex", flexDirection: "column", overflow: "hidden" }}>

              {/* Header */}
              <Box sx={{ px: 2, pt: 2, flexShrink: 0 }}>
                <Typography variant="h6">{selectedTable.schema_name}</Typography>
                <Typography variant="body2" color="text.secondary" sx={{ mb: 1 }}>
                  Tabla base: <code>{selectedTable.table_name}</code>
                  {" · "}Claves: {(selectedTable.key_columns || []).join(", ") || "—"}
                </Typography>
                <Box sx={{ display: "flex", alignItems: "center", justifyContent: "space-between", gap: 2, mb: 1 }}>
                  <Tabs value={currentView} onChange={handleViewChange}>
                    {VIEWS.map((v) => (
                      <Tab key={v} label={
                        <Box sx={{ display: "flex", alignItems: "center", gap: 1 }}>
                          {VIEW_LABELS[v]}
                          <RowCountChip count={selectedTable[`row_count_${v}`] ?? -1} view={v} />
                        </Box>
                      } />
                    ))}
                  </Tabs>
                  <TextField
                    size="small"
                    placeholder="Buscar en datos…"
                    value={searchTerm}
                    onChange={(e) => setSearchTerm(e.target.value)}
                    InputProps={{
                      startAdornment: (
                        <InputAdornment position="start">
                          <SearchIcon fontSize="small" />
                        </InputAdornment>
                      ),
                    }}
                    sx={{ width: 210, flexShrink: 0 }}
                  />
                </Box>
              </Box>

              <Divider sx={{ flexShrink: 0 }} />

              {dataError && (
                <Alert severity="error" sx={{ m: 2, flexShrink: 0 }}>{dataError}</Alert>
              )}

              {loadingInitial ? (
                <Box sx={{ display: "flex", justifyContent: "center", py: 6, flex: 1 }}>
                  <CircularProgress />
                </Box>
              ) : (
                <>
                  {/* Scrollable table ─ fills remaining vertical space */}
                  <TableContainer sx={{ flex: 1, overflow: "auto" }}>
                    <Table size="small" stickyHeader>
                      <TableHead>
                        <TableRow>
                          {columns.map((col, ci) => (
                            <TableCell
                              key={col}
                              sortDirection={sortCol === ci ? sortDir : false}
                              sx={{ fontWeight: 600, whiteSpace: "nowrap", bgcolor: "background.paper", py: 1.25 }}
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
                                  ? `Sin resultados para «${searchTerm}»`
                                  : "No hay datos en esta vista."}
                              </Typography>
                            </TableCell>
                          </TableRow>
                        ) : (
                          visibleRows.map((row, ri) => (
                            <TableRow key={ri} hover>
                              {row.map((cell, ci) => (
                                <TableCell key={ci} sx={{ whiteSpace: "nowrap", py: 1 }}>
                                  {cell === null
                                    ? <Typography variant="caption" color="text.disabled">NULL</Typography>
                                    : String(cell)}
                                </TableCell>
                              ))}
                            </TableRow>
                          ))
                        )}
                      </TableBody>
                    </Table>

                    {/* Sentinel: IntersectionObserver target + loading / end indicator */}
                    <Box
                      ref={sentinelRef}
                      sx={{
                        display: "flex",
                        justifyContent: "center",
                        alignItems: "center",
                        gap: 1,
                        py: 2,
                        color: "text.secondary",
                      }}
                    >
                      {loadingMore && <CircularProgress size={20} />}
                      {loadingMore && (
                        <Typography variant="caption">Cargando más datos…</Typography>
                      )}
                      {!hasMore && rows.length > 0 && (
                        <Typography variant="caption">
                          {rows.length.toLocaleString()} filas · fin de los datos
                        </Typography>
                      )}
                    </Box>
                  </TableContainer>

                  {/* Compact status bar */}
                  <Box
                    sx={{
                      px: 2,
                      py: 0.75,
                      flexShrink: 0,
                      borderTop: "1px solid",
                      borderColor: "divider",
                      display: "flex",
                      justifyContent: "flex-end",
                    }}
                  >
                    <Typography variant="caption" color="text.secondary">
                      {searchTerm.trim() && visibleRows.length !== rows.length
                        ? `${visibleRows.length.toLocaleString()} filtradas · ${rows.length.toLocaleString()} de ${total.toLocaleString()} cargadas`
                        : `${rows.length.toLocaleString()} de ${total.toLocaleString()} filas cargadas`}
                    </Typography>
                  </Box>
                </>
              )}
            </Paper>
          )}
        </Box>
      </Box>

      {/* ── Delete confirmation dialog ─────────────────────────────────────── */}
      <Dialog
        open={!!deleteTarget}
        onClose={() => !deleting && setDeleteTarget(null)}
        maxWidth="xs"
        fullWidth
      >
        <DialogTitle>Eliminar esquema</DialogTitle>
        <DialogContent>
          <DialogContentText>
            ¿Seguro que quieres eliminar <strong>{deleteTarget?.schema_name}</strong>?
          </DialogContentText>
          <DialogContentText sx={{ mt: 1 }}>
            Se borrarán permanentemente las tablas PostgreSQL:
          </DialogContentText>
          <Box component="ul" sx={{ mt: 0.5, pl: 2.5 }}>
            <li><code>{deleteTarget?.table_name}</code></li>
            <li><code>{deleteTarget?.table_name}_staging</code></li>
            <li><code>{deleteTarget?.table_name}_historico</code></li>
          </Box>
          <DialogContentText color="error.main" sx={{ fontWeight: 500 }}>
            Esta acción no se puede deshacer.
          </DialogContentText>
          {deleteError && <Alert severity="error" sx={{ mt: 1 }}>{deleteError}</Alert>}
        </DialogContent>
        <DialogActions>
          <Button onClick={() => setDeleteTarget(null)} disabled={deleting}>Cancelar</Button>
          <Button
            onClick={handleDeleteConfirm}
            color="error"
            variant="contained"
            disabled={deleting}
          >
            {deleting ? <CircularProgress size={18} color="inherit" /> : "Eliminar"}
          </Button>
        </DialogActions>
      </Dialog>
    </>
  );
}
