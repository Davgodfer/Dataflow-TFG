import React, { useEffect, useState, useCallback, useRef } from "react";
import {
  Box,
  Typography,
  Table,
  TableBody,
  TableCell,
  TableContainer,
  TableHead,
  TableRow,
  Paper,
  TextField,
  Stack,
  Chip,
  CircularProgress,
  Alert,
} from "@mui/material";
import useIngestionApi from "../DynamicMapper/hooks/useIngestionApi";

const STATUS_COLOR = {
  completed: "success",
  done: "success",
  failed: "error",
  processing: "info",
  pending: "default",
};

const PAGE_SIZE = 50;
const COL_COUNT = 7;

export default function ImportHistory() {
  const { fetchHistory } = useIngestionApi();

  const [rows,           setRows]           = useState([]);
  const [total,          setTotal]          = useState(0);
  const [hasMore,        setHasMore]        = useState(false);
  const [search,         setSearch]         = useState("");
  const [loadingInitial, setLoadingInitial] = useState(false);
  const [loadingMore,    setLoadingMore]    = useState(false);
  const [error,          setError]          = useState(null);

  // Refs so the IntersectionObserver callback never uses stale closures
  const nextPageRef    = useRef(2);
  const hasMoreRef     = useRef(false);
  const loadingMoreRef = useRef(false);
  const searchRef      = useRef("");
  const sentinelRef    = useRef(null);
  const observerRef    = useRef(null);

  // ── loadMore (stable; reads live values from refs) ────────────────────────
  const loadMore = useCallback(async () => {
    if (loadingMoreRef.current || !hasMoreRef.current) return;

    loadingMoreRef.current = true;
    setLoadingMore(true);
    try {
      const params = { page: nextPageRef.current, page_size: PAGE_SIZE };
      if (searchRef.current.trim()) params.search = searchRef.current.trim();
      const data = await fetchHistory(params);
      const newRows = data.results || [];
      setRows((prev) => [...prev, ...newRows]);
      const totalPages = data.total_pages
        ?? Math.ceil((data.total ?? data.count ?? 0) / PAGE_SIZE);
      const more = nextPageRef.current < totalPages;
      hasMoreRef.current = more;
      setHasMore(more);
      nextPageRef.current += 1;
    } catch {
      // silent — el usuario sigue viendo lo ya cargado
    } finally {
      loadingMoreRef.current = false;
      setLoadingMore(false);
    }
  }, [fetchHistory]);

  // ── Initial / reset load ──────────────────────────────────────────────────
  const loadInitial = useCallback(async (searchValue) => {
    searchRef.current      = searchValue;
    nextPageRef.current    = 2;
    hasMoreRef.current     = false;
    loadingMoreRef.current = false;

    setLoadingInitial(true);
    setError(null);
    setRows([]);
    setHasMore(false);
    setTotal(0);
    try {
      const params = { page: 1, page_size: PAGE_SIZE };
      if (searchValue.trim()) params.search = searchValue.trim();
      const data = await fetchHistory(params);
      setRows(data.results || []);
      const t = data.total ?? data.count ?? 0;
      setTotal(t);
      const totalPages = data.total_pages ?? Math.ceil(t / PAGE_SIZE);
      const more = 1 < totalPages;
      hasMoreRef.current = more;
      setHasMore(more);
    } catch {
      setError("No se pudo cargar el historial.");
    } finally {
      setLoadingInitial(false);
    }
  }, [fetchHistory]);

  // ── Debounce de búsqueda + carga inicial ─────────────────────────────────
  useEffect(() => {
    const t = setTimeout(() => loadInitial(search), 300);
    return () => clearTimeout(t);
  }, [search, loadInitial]);

  // ── Re-engancha el IntersectionObserver al sentinel tras cada carga ──────
  useEffect(() => {
    const el = sentinelRef.current;
    if (!el) return;
    observerRef.current?.disconnect();
    const observer = new IntersectionObserver(
      (entries) => { if (entries[0].isIntersecting) loadMore(); },
      { threshold: 0.1 }
    );
    observer.observe(el);
    observerRef.current = observer;
    return () => observer.disconnect();
  // eslint-disable-next-line react-hooks/exhaustive-deps
  }, [rows, loadMore]);

  return (
    <Box>
      <Typography variant="h5" gutterBottom>
        Historial de importaciones
      </Typography>

      <Stack direction="row" spacing={2} sx={{ mb: 2 }} alignItems="center">
        <TextField
          size="small"
          label="Buscar"
          value={search}
          onChange={(e) => setSearch(e.target.value)}
          sx={{ minWidth: 260 }}
        />
        <Typography variant="caption" color="text.secondary">
          {loadingInitial
            ? "Cargando…"
            : `Mostrando ${rows.length.toLocaleString("es-ES")} de ${total.toLocaleString("es-ES")} registros`}
        </Typography>
      </Stack>

      {error && (
        <Alert severity="error" sx={{ mb: 2 }}>
          {error}
        </Alert>
      )}

      <TableContainer
        component={Paper}
        variant="outlined"
        sx={{ maxHeight: "calc(100vh - 240px)", overflow: "auto" }}
      >
        <Table size="small" stickyHeader>
          <TableHead>
            <TableRow>
              <TableCell sx={{ fontWeight: "bold" }}>ID</TableCell>
              <TableCell sx={{ fontWeight: "bold" }}>Plantilla</TableCell>
              <TableCell sx={{ fontWeight: "bold" }}>Fichero</TableCell>
              <TableCell sx={{ fontWeight: "bold" }}>Estado</TableCell>
              <TableCell sx={{ fontWeight: "bold" }}>Filas importadas</TableCell>
              <TableCell sx={{ fontWeight: "bold" }}>Errores</TableCell>
              <TableCell sx={{ fontWeight: "bold" }}>Fecha</TableCell>
            </TableRow>
          </TableHead>
          <TableBody>
            {loadingInitial ? (
              <TableRow>
                <TableCell colSpan={COL_COUNT} align="center" sx={{ py: 4 }}>
                  <CircularProgress size={28} />
                </TableCell>
              </TableRow>
            ) : rows.length === 0 ? (
              <TableRow>
                <TableCell colSpan={COL_COUNT} align="center" sx={{ py: 4 }}>
                  Sin resultados.
                </TableCell>
              </TableRow>
            ) : (
              rows.map((row) => (
                <TableRow key={row.id} hover>
                  <TableCell>{row.id}</TableCell>
                  <TableCell>{row.template_name ?? row.template ?? "-"}</TableCell>
                  <TableCell>{row.file_name ?? row.filename ?? "-"}</TableCell>
                  <TableCell>
                    <Chip
                      label={row.status}
                      size="small"
                      color={STATUS_COLOR[row.status] || "default"}
                    />
                  </TableCell>
                  <TableCell>{row.imported_rows ?? 0}</TableCell>
                  <TableCell>{row.error_rows ?? 0}</TableCell>
                  <TableCell>
                    {row.created_at
                      ? new Date(row.created_at).toLocaleString("es-ES")
                      : "-"}
                  </TableCell>
                </TableRow>
              ))
            )}
          </TableBody>
        </Table>

        {/* Sentinel: target del IntersectionObserver + indicador de carga / fin */}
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
          {loadingMore && <Typography variant="caption">Cargando más…</Typography>}
          {!loadingMore && !hasMore && rows.length > 0 && (
            <Typography variant="caption">— Fin del historial —</Typography>
          )}
        </Box>
      </TableContainer>
    </Box>
  );
}
