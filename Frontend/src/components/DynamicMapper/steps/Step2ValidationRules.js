import React, { useEffect, useState, useCallback } from "react";
import {
  Box,
  Typography,
  Paper,
  Stack,
  Chip,
  Button,
  IconButton,
  CircularProgress,
  Alert,
  Divider,
  TextField,
  Select,
  MenuItem,
  ListSubheader,
  FormControl,
  FormControlLabel,
  Checkbox,
  InputLabel,
  FormHelperText,
  Collapse,
  Tooltip,
  Dialog,
  DialogTitle,
  DialogContent,
  DialogActions,
} from "@mui/material";
import AddIcon         from "@mui/icons-material/Add";
import EditIcon        from "@mui/icons-material/Edit";
import DeleteIcon      from "@mui/icons-material/Delete";
import ExpandMoreIcon  from "@mui/icons-material/ExpandMore";
import ExpandLessIcon  from "@mui/icons-material/ExpandLess";
import HelpOutlineIcon from "@mui/icons-material/HelpOutline";

// ── Rule type constants ────────────────────────────────────────────────────────
// Rules are grouped for the dropdown. Each item may declare:
//   - notFor: array of field_types where the rule must be hidden
// Each group may declare:
//   - onlyFor: array of field_types where the whole group is shown (all others hide it)

const RULE_GROUPS_PRE = [
  {
    label: "Restricciones generales",
    desc: "Reglas que aplican a casi cualquier tipo de campo.",
    items: [
      { value: "required",       label: "Campo obligatorio",   desc: "Rechaza valores vacíos o nulos.",                                example: "Útil para identificadores, nombres, emails…" },
      { value: "_min_bound",     label: "Valor mínimo",        notFor: ["boolean"], desc: "Para texto: número mínimo de caracteres. Para números/fechas/horas: valor mínimo aceptado.", example: "edad ≥ 18, fecha ≥ 2026-01-01" },
      { value: "_max_bound",     label: "Valor máximo",        notFor: ["boolean"], desc: "Para texto: número máximo de caracteres. Para números/fechas/horas: valor máximo aceptado.", example: "código ≤ 10 car., precio ≤ 1000" },
      { value: "regex",          label: "Expresión regular",   desc: "Patrón a validar contra el valor (representación textual).",     example: "matrícula: ^[A-Z]{2}\\d{4}$" },
      { value: "allowed_values", label: "Valores permitidos",  desc: "Whitelist de valores aceptados.",                                example: "estado ∈ {ACTIVO, INACTIVO}" },
      { value: "unique_batch",   label: "Único en el lote",    desc: "Detecta duplicados en el archivo importado (a nivel de campo).", example: "evita 2 filas con el mismo email" },
    ],
  },
  {
    label: "Formatos estándar",
    onlyFor: ["string"],
    desc: "Validadores de formato. Comprueban formato + alcanzabilidad real (DNS/HTTP).",
    items: [
      { value: "email_reachable", label: "Email",  desc: "Valida formato usuario@dominio.tld y que el dominio tenga MX (DNS).", example: "david@upm.es → MX OK" },
      { value: "url_reachable",   label: "URL",    desc: "Valida formato http(s)://… y que el servidor responda (HTTP HEAD).",   example: "https://example.com → 200 OK" },
    ],
  },
  {
    label: "Documentos e identificadores (España)",
    onlyFor: ["string"],
    desc: "Validadores con dígito de control (no solo regex).",
    items: [
      { value: "dni_format",         label: "DNI",            desc: "8 dígitos + letra de control (mod-23).",                          example: "12345678Z" },
      { value: "nie_format",         label: "NIE",            desc: "X/Y/Z + 7 dígitos + letra (mod-23 tras sustituir prefijo).",       example: "X1234567L" },
      { value: "cif_format",         label: "CIF (empresa)",  desc: "Letra de organización + 7 dígitos + dígito o letra de control.",   example: "A28015865" },
      { value: "iban_format",        label: "IBAN",           desc: "ISO 13616 mod-97. Acepta cualquier país, ignora espacios.",        example: "ES91 2100 0418 4502 0005 1332" },
      { value: "postal_code_format", label: "Código Postal",  desc: "5 dígitos + provincia 01-52.",                                     example: "28001 (Madrid)" },
      { value: "plate_format",       label: "Matrícula",      desc: "Formato post-2000: 4 dígitos + 3 consonantes válidas.",            example: "1234 BCD" },
    ],
  },
  {
    label: "Restricciones temporales",
    onlyFor: ["date", "datetime", "time"],
    desc: "Define ventanas de días y horas válidas (ej: jornada laboral).",
    items: [
      { value: "time_interval", label: "Jornada laboral / intervalo", desc: "Filtra por días de la semana y franja horaria. Soporta intervalos que cruzan medianoche.", example: "L-V 08:00-18:00; turno noche 22:00-06:00" },
    ],
  },
  {
    label: "Estadística (lote)",
    onlyFor: ["integer", "decimal", "date", "datetime", "time"],
    desc: "Detecta valores atípicos respecto al resto del archivo importado. Recomendado severidad warning.",
    items: [
      { value: "statistical_outlier", label: "Outlier estadístico", desc: "Z-score, IQR o desviación porcentual.", example: "z-score umbral=3 sobre 'precio'" },
    ],
  },
];

// Weekdays (Python convention: Mon=0..Sun=6) — Spanish single-letter labels.
const WEEKDAYS = [
  { value: 0, label: "L" },
  { value: 1, label: "M" },
  { value: 2, label: "X" },
  { value: 3, label: "J" },
  { value: 4, label: "V" },
  { value: 5, label: "S" },
  { value: 6, label: "D" },
];

const OUTLIER_METHODS = [
  { value: "zscore",        label: "Z-score (distribución normal)", defaultThreshold: 3 },
  { value: "iqr",           label: "IQR (cuartiles)",                defaultThreshold: 1.5 },
  { value: "pct_deviation", label: "Desviación porcentual",          defaultThreshold: 20 },
];

const RULE_GROUPS_POST = [
  {
    label: "Post-importación",
    desc: "Se evalúan tras escribir en BD, consultando la tabla activa.",
    items: [
      { value: "unique_table",  label: "Único en la tabla activa",     desc: "Detecta duplicados en el campo respecto a los datos ya almacenados.",   example: "DNI ya registrado en otra importación previa" },
      { value: "ref_integrity", label: "Integridad referencial (FK)",  desc: "Comprueba que el valor existe como PK/UK en otra tabla.",               example: "código_programa debe existir en programas.codigo" },
    ],
  },
];

/** Returns the visible items of a group given a field_type, or [] if the group is hidden. */
function visibleItems(group, fieldType) {
  if (group.onlyFor && !group.onlyFor.includes(fieldType)) return [];
  return group.items.filter((it) => !it.notFor || !it.notFor.includes(fieldType));
}

/** Render one group as [<ListSubheader/>, ...<MenuItem/>] or [] when no item is visible. */
function renderRuleGroup(group, fieldType, keyPrefix) {
  const items = visibleItems(group, fieldType);
  if (items.length === 0) return [];
  return [
    <ListSubheader key={`${keyPrefix}-h-${group.label}`} sx={{ lineHeight: "30px", fontSize: "0.72rem", color: "text.secondary", textTransform: "uppercase", letterSpacing: 0.5 }}>
      {group.label}
    </ListSubheader>,
    ...items.map((it) => (
      <MenuItem key={it.value} value={it.value}>{it.label}</MenuItem>
    )),
  ];
}

const SEVERITY_OPTIONS = [
  { value: "error",   label: "Error (bloquea fila)" },
  { value: "warning", label: "Aviso" },
];

const RULE_TYPE_LABELS = {
  required:            "Campo obligatorio",
  min_length:          "Longitud mínima",
  max_length:          "Longitud máxima",
  min_value:           "Valor mínimo",
  max_value:           "Valor máximo",
  regex:               "Expresión regular",
  allowed_values:      "Valores permitidos",
  unique_batch:        "Único en el lote",
  unique_table:        "Único en tabla activa",
  ref_integrity:       "Integridad referencial",
  email_format:        "Formato de email (solo sintaxis)",
  email_reachable:     "Email (formato + MX)",
  url_format:          "Formato de URL (solo sintaxis)",
  url_reachable:       "URL (formato + alcanzable)",
  dni_format:          "DNI (España)",
  nie_format:          "NIE (España)",
  cif_format:          "CIF (España)",
  iban_format:         "IBAN",
  postal_code_format:  "Código Postal (España)",
  plate_format:        "Matrícula (España)",
  time_interval:       "Intervalo temporal",
  statistical_outlier: "Outlier estadístico",
};

// ── Rule type resolution ───────────────────────────────────────────────────────

function resolveRuleType(virtualType, fieldType) {
  if (virtualType === "_min_bound") return fieldType === "string" ? "min_length" : "min_value";
  if (virtualType === "_max_bound") return fieldType === "string" ? "max_length" : "max_value";
  return virtualType;
}

/** Maps a stored backend rule_type back to the virtual dropdown value. */
function toVirtualType(ruleType) {
  if (ruleType === "min_length" || ruleType === "min_value") return "_min_bound";
  if (ruleType === "max_length" || ruleType === "max_value") return "_max_bound";
  return ruleType;
}

// ── Form state helpers ─────────────────────────────────────────────────────────

function emptyForm(fieldId, fieldType = "string") {
  return {
    template_field:        fieldId,
    rule_type:             "required",
    severity:              "error",
    custom_message:        "",
    _fieldType:            fieldType,
    _paramMin:             "",
    _paramMax:             "",
    _paramPattern:         "",
    _paramValues:          "",
    _paramRefTable:        "",
    _paramRefColumn:       "",
    _paramWeekdays:        [],
    _paramTimeFrom:        "",
    _paramTimeTo:          "",
    _paramAllowOvernight:  false,
    _paramMethod:          "zscore",
    _paramThreshold:       "3",
  };
}

/** Pre-fill form state from an existing stored rule (for editing). */
function ruleToForm(rule, fieldType) {
  const p = rule.params || {};
  const base = {
    ...emptyForm(rule.template_field, fieldType),
    rule_type:      toVirtualType(rule.rule_type),
    severity:       rule.severity,
    custom_message: rule.custom_message || "",
  };
  if (rule.rule_type === "min_length" || rule.rule_type === "min_value") {
    base._paramMin = p.min !== undefined ? String(p.min) : "";
  } else if (rule.rule_type === "max_length" || rule.rule_type === "max_value") {
    base._paramMax = p.max !== undefined ? String(p.max) : "";
  } else if (rule.rule_type === "regex") {
    base._paramPattern = p.pattern || "";
  } else if (rule.rule_type === "allowed_values") {
    base._paramValues = (p.values || []).join(", ");
  } else if (rule.rule_type === "ref_integrity") {
    base._paramRefTable  = p.ref_table  || "";
    base._paramRefColumn = p.ref_column || "";
  } else if (rule.rule_type === "time_interval") {
    base._paramWeekdays       = Array.isArray(p.weekdays) ? p.weekdays : [];
    base._paramTimeFrom       = p.time_from || "";
    base._paramTimeTo         = p.time_to   || "";
    base._paramAllowOvernight = !!p.allow_overnight;
  } else if (rule.rule_type === "statistical_outlier") {
    base._paramMethod    = p.method || "zscore";
    base._paramThreshold = p.threshold !== undefined ? String(p.threshold) : "";
  }
  return base;
}

// ── Build params from form helpers ─────────────────────────────────────────────

function buildParams(form) {
  const real = resolveRuleType(form.rule_type, form._fieldType);
  switch (real) {
    case "min_length": return form._paramMin !== "" ? { min: Number(form._paramMin) } : {};
    case "max_length": return form._paramMax !== "" ? { max: Number(form._paramMax) } : {};
    case "min_value": {
      if (form._paramMin === "") return {};
      return { min: _formatDatetimeParam(form._paramMin, form._fieldType) };
    }
    case "max_value": {
      if (form._paramMax === "") return {};
      return { max: _formatDatetimeParam(form._paramMax, form._fieldType) };
    }
    case "regex":          return form._paramPattern ? { pattern: form._paramPattern } : {};
    case "allowed_values": return { values: form._paramValues.split(",").map((v) => v.trim()).filter(Boolean) };
    case "ref_integrity":  return { ref_table: form._paramRefTable, ref_column: form._paramRefColumn };
    case "time_interval": {
      const params = {};
      if (form._paramWeekdays && form._paramWeekdays.length > 0) params.weekdays = form._paramWeekdays;
      if (form._paramTimeFrom) params.time_from = form._paramTimeFrom;
      if (form._paramTimeTo)   params.time_to   = form._paramTimeTo;
      if (form._paramAllowOvernight) params.allow_overnight = true;
      return params;
    }
    case "statistical_outlier": {
      const params = { method: form._paramMethod || "zscore" };
      if (form._paramThreshold !== "") params.threshold = Number(form._paramThreshold);
      return params;
    }
    default: return {};
  }
}

function _formatDatetimeParam(val, fieldType) {
  if (!val) return val;
  if (fieldType === "datetime" && val.includes("T")) {
    const [datePart, timePart] = val.split("T");
    const timeWithSeconds = timePart.length === 5 ? `${timePart}:00` : timePart;
    return `${datePart} ${timeWithSeconds}`;
  }
  return val;
}

function paramsLabel(ruleType, params) {
  if (!params || Object.keys(params).length === 0) return null;
  switch (ruleType) {
    case "min_length":     return `≥ ${params.min} car.`;
    case "max_length":     return `≤ ${params.max} car.`;
    case "min_value":      return `≥ ${params.min}`;
    case "max_value":      return `≤ ${params.max}`;
    case "regex":          return params.pattern;
    case "allowed_values": return (params.values || []).slice(0, 3).join(", ") + (params.values?.length > 3 ? "…" : "");
    case "ref_integrity":  return `→ ${params.ref_table}.${params.ref_column}`;
    case "time_interval": {
      const parts = [];
      if (params.weekdays && params.weekdays.length > 0) {
        parts.push(params.weekdays.map((d) => WEEKDAYS[d]?.label || "?").join(""));
      }
      if (params.time_from || params.time_to) {
        parts.push(`${params.time_from || "?"}–${params.time_to || "?"}`);
      }
      if (params.allow_overnight) parts.push("(↻)");
      return parts.join(" · ") || null;
    }
    case "statistical_outlier":
      return `${params.method}${params.threshold !== undefined ? ` · ${params.threshold}` : ""}`;
    default: return JSON.stringify(params);
  }
}

// ── Main component ─────────────────────────────────────────────────────────────

export default function Step2ValidationRules({
  selectedSchema,
  fetchFields,
  fetchRules,
  createRule,
  updateRule,
  deleteRule,
  fetchCrossRules,
  createCrossRule,
  updateCrossRule,
  deleteCrossRule,
  fetchConditionalRules,
  createConditionalRule,
  updateConditionalRule,
  deleteConditionalRule,
  onSkip,
}) {
  const [loading, setLoading]           = useState(true);
  const [error, setError]               = useState(null);
  const [rulesByField, setRulesByField] = useState({});
  const [fields, setFields]             = useState([]);

  // Add-new form state
  const [openFormFor, setOpenFormFor]   = useState(null);   // field.id | null
  const [form, setForm]                 = useState(null);
  const [saving, setSaving]             = useState(false);
  const [formError, setFormError]       = useState(null);

  // Edit existing rule state
  const [editingRuleId, setEditingRuleId] = useState(null); // rule.id | null
  const [editForm, setEditForm]           = useState(null);
  const [editSaving, setEditSaving]       = useState(false);
  const [editError, setEditError]         = useState(null);

  // Collapsed field cards (only relevant when rules exist)
  const [collapsed, setCollapsed] = useState({});

  // Delete error feedback
  const [deleteError, setDeleteError] = useState(null);

  // User guide modal
  const [guideOpen, setGuideOpen] = useState(false);

  const templateId = selectedSchema?.id;

  const loadRules = useCallback(async () => {
    if (!templateId) return;
    setLoading(true);
    setError(null);
    try {
      const [rulesResp, fieldsResp] = await Promise.all([
        fetchRules(templateId),
        fetchFields(templateId),
      ]);
      const grouped = {};
      (rulesResp || []).forEach((r) => {
        if (!grouped[r.template_field]) grouped[r.template_field] = [];
        grouped[r.template_field].push(r);
      });
      setRulesByField(grouped);
      setFields(Array.isArray(fieldsResp) ? fieldsResp : []);
    } catch {
      setError("No se pudieron cargar las reglas de validación.");
    } finally {
      setLoading(false);
    }
  }, [templateId, fetchRules, fetchFields]);

  useEffect(() => { loadRules(); }, [loadRules]);

  // ── Add new ───────────────────────────────────────────────────────────────────
  const handleOpenForm = (field) => {
    setEditingRuleId(null);
    setEditForm(null);
    setOpenFormFor(field.id);
    setForm(emptyForm(field.id, field.field_type));
    setFormError(null);
  };

  const handleCloseForm = () => { setOpenFormFor(null); setForm(null); setFormError(null); };

  const handleFormChange = (key, value) => {
    setForm((prev) => {
      const next = { ...prev, [key]: value };
      if (key === "rule_type") {
        next._paramMin = ""; next._paramMax = ""; next._paramPattern = "";
        next._paramValues = ""; next._paramRefTable = ""; next._paramRefColumn = "";
        next._paramWeekdays = []; next._paramTimeFrom = ""; next._paramTimeTo = "";
        next._paramAllowOvernight = false;
        next._paramMethod = "zscore"; next._paramThreshold = "3";
      }
      return next;
    });
  };

  const handleSave = async () => {
    setSaving(true); setFormError(null);
    try {
      const payload = {
        template_field: form.template_field,
        rule_type:      resolveRuleType(form.rule_type, form._fieldType),
        severity:       form.severity,
        custom_message: form.custom_message,
        params:         buildParams(form),
      };
      const newRule = await createRule(templateId, payload);
      setRulesByField((prev) => {
        const fid = form.template_field;
        return { ...prev, [fid]: [...(prev[fid] || []), newRule] };
      });
      handleCloseForm();
    } catch (err) {
      const d = err.response?.data;
      const msg = d?.params || d?.non_field_errors || d?.detail || "Error al guardar la regla.";
      setFormError(Array.isArray(msg) ? msg.join(" ") : msg);
    } finally {
      setSaving(false);
    }
  };

  // ── Edit existing ─────────────────────────────────────────────────────────────
  const handleStartEdit = (rule, field) => {
    setOpenFormFor(null); setForm(null); setFormError(null);
    setEditingRuleId(rule.id);
    setEditForm(ruleToForm(rule, field.field_type));
    setEditError(null);
  };

  const handleCancelEdit = () => { setEditingRuleId(null); setEditForm(null); setEditError(null); };

  const handleEditFormChange = (key, value) => {
    setEditForm((prev) => {
      const next = { ...prev, [key]: value };
      if (key === "rule_type") {
        next._paramMin = ""; next._paramMax = ""; next._paramPattern = "";
        next._paramValues = ""; next._paramRefTable = ""; next._paramRefColumn = "";
        next._paramWeekdays = []; next._paramTimeFrom = ""; next._paramTimeTo = "";
        next._paramAllowOvernight = false;
        next._paramMethod = "zscore"; next._paramThreshold = "3";
      }
      return next;
    });
  };

  const handleSaveEdit = async () => {
    setEditSaving(true); setEditError(null);
    try {
      const payload = {
        rule_type:      resolveRuleType(editForm.rule_type, editForm._fieldType),
        severity:       editForm.severity,
        custom_message: editForm.custom_message,
        params:         buildParams(editForm),
      };
      const updated = await updateRule(editingRuleId, payload);
      const fid = editForm.template_field;
      setRulesByField((prev) => ({
        ...prev,
        [fid]: (prev[fid] || []).map((r) => (r.id === editingRuleId ? updated : r)),
      }));
      handleCancelEdit();
    } catch (err) {
      const d = err.response?.data;
      const msg = d?.params || d?.non_field_errors || d?.detail || "Error al guardar los cambios.";
      setEditError(Array.isArray(msg) ? msg.join(" ") : msg);
    } finally {
      setEditSaving(false);
    }
  };

  // ── Delete ────────────────────────────────────────────────────────────────────
  const handleDelete = async (ruleId, fieldId) => {
    if (editingRuleId === ruleId) handleCancelEdit();
    setDeleteError(null);
    try {
      await deleteRule(ruleId);
      setRulesByField((prev) => ({
        ...prev,
        [fieldId]: (prev[fieldId] || []).filter((r) => r.id !== ruleId),
      }));
    } catch (err) {
      const msg = err.response?.data?.detail || "No se pudo eliminar la regla. Inténtalo de nuevo.";
      setDeleteError(msg);
    }
  };

  if (loading) {
    return (
      <Box sx={{ textAlign: "center", py: 6 }}>
        <CircularProgress />
        <Typography sx={{ mt: 2 }}>Cargando reglas de validación...</Typography>
      </Box>
    );
  }
  if (error) return <Alert severity="error">{error}</Alert>;

  return (
    <Box>
      <Stack direction="row" alignItems="center" spacing={1} sx={{ mb: 0.5 }}>
        <Typography variant="h6">2. Definir reglas de validación</Typography>
        <Tooltip title="Abrir guía de reglas">
          <IconButton size="small" onClick={() => setGuideOpen(true)} aria-label="Abrir guía">
            <HelpOutlineIcon fontSize="small" />
          </IconButton>
        </Tooltip>
      </Stack>
      <Typography variant="body2" color="text.secondary" sx={{ mb: 2 }}>
        Define las reglas aplicadas a cada campo durante la importación.
        Las reglas <strong>pre-importación</strong> se evalúan fila a fila antes de escribir en BD.
        Las reglas <strong>post-importación</strong> (unicidad en tabla, FK) se evalúan tras el merge.
        Este paso es <strong>opcional</strong>. Pulsa el icono <HelpOutlineIcon sx={{ fontSize: 14, verticalAlign: "middle" }}/> para abrir la guía detallada.
      </Typography>

      <RuleGuideDialog open={guideOpen} onClose={() => setGuideOpen(false)} />

      {fetchCrossRules && (
        <CrossColumnRulesSection
          templateId={templateId}
          fields={fields}
          fetchCrossRules={fetchCrossRules}
          createCrossRule={createCrossRule}
          updateCrossRule={updateCrossRule}
          deleteCrossRule={deleteCrossRule}
        />
      )}

      {fetchConditionalRules && (
        <ConditionalRulesSection
          templateId={templateId}
          fields={fields}
          fetchConditionalRules={fetchConditionalRules}
          createConditionalRule={createConditionalRule}
          updateConditionalRule={updateConditionalRule}
          deleteConditionalRule={deleteConditionalRule}
        />
      )}

      <Stack spacing={2}>
        {deleteError && (
          <Alert severity="error" onClose={() => setDeleteError(null)}>{deleteError}</Alert>
        )}
        {fields.length === 0 && (
          <Alert severity="info">El esquema no tiene campos. Define el esquema primero.</Alert>
        )}

        {fields.map((field) => {
          const fieldId    = field.id;
          const rules      = rulesByField[fieldId] || [];
          const isAddOpen  = openFormFor === fieldId;
          const hasRules   = rules.length > 0;
          const isCollapsed = collapsed[fieldId];

          return (
            <Paper key={fieldId} variant="outlined" sx={{ p: 2 }}>
              {/* ── Field header ── */}
              <Stack direction="row" alignItems="center" justifyContent="space-between">
                <Stack direction="row" spacing={1} alignItems="center" flexWrap="wrap">
                  <Typography variant="subtitle2" sx={{ fontFamily: "monospace" }}>
                    {field.destination_field}
                  </Typography>
                  <Chip label={field.field_type} size="small" variant="outlined" />
                  {field.is_required && (
                    <Chip label="obligatorio" size="small" color="error" variant="outlined" />
                  )}
                  {hasRules && (
                    <Chip
                      label={`${rules.length} regla${rules.length > 1 ? "s" : ""}`}
                      size="small" color="primary" variant="outlined"
                    />
                  )}
                </Stack>
                <Stack direction="row" spacing={0.5}>
                  <Button
                    size="small"
                    startIcon={<AddIcon />}
                    onClick={() => isAddOpen ? handleCloseForm() : handleOpenForm(field)}
                    variant={isAddOpen ? "outlined" : "text"}
                  >
                    {isAddOpen ? "Cancelar" : "Añadir regla"}
                  </Button>
                  {/* Only show collapse toggle when there are rules to collapse */}
                  {hasRules && (
                    <IconButton
                      size="small"
                      onClick={() => setCollapsed((p) => ({ ...p, [fieldId]: !p[fieldId] }))}
                    >
                      {isCollapsed ? <ExpandMoreIcon /> : <ExpandLessIcon />}
                    </IconButton>
                  )}
                </Stack>
              </Stack>

              {/* ── Existing rules (only when there are some) ── */}
              {hasRules && (
                <Collapse in={!isCollapsed}>
                  <Box sx={{ mt: 1 }}>
                    <Divider sx={{ mb: 1 }} />
                    <Stack spacing={0.5}>
                      {rules.map((rule) => (
                        <React.Fragment key={rule.id}>
                          {/* Rule row */}
                          <Stack
                            direction="row" alignItems="center" justifyContent="space-between"
                            sx={{ px: 1, py: 0.5, borderRadius: 1, bgcolor: editingRuleId === rule.id ? "action.selected" : "action.hover" }}
                          >
                            <Stack direction="row" spacing={1} alignItems="center" flexWrap="wrap">
                              <Typography variant="body2" sx={{ fontFamily: "monospace", fontSize: "0.78rem" }}>
                                {RULE_TYPE_LABELS[rule.rule_type] || rule.rule_type}
                              </Typography>
                              {paramsLabel(rule.rule_type, rule.params) && (
                                <Typography variant="caption" color="text.secondary">
                                  {paramsLabel(rule.rule_type, rule.params)}
                                </Typography>
                              )}
                              <Chip
                                label={rule.severity}
                                size="small"
                                color={rule.severity === "error" ? "error" : "warning"}
                                variant="outlined"
                              />
                              <Chip
                                label={rule.phase === "post" ? "post-import" : "pre-import"}
                                size="small"
                                color={rule.phase === "post" ? "info" : "default"}
                                variant="outlined"
                              />
                            </Stack>
                            <Stack direction="row" spacing={0.5}>
                              <IconButton
                                size="small"
                                onClick={() => editingRuleId === rule.id ? handleCancelEdit() : handleStartEdit(rule, field)}
                                color={editingRuleId === rule.id ? "primary" : "default"}
                              >
                                <EditIcon fontSize="small" />
                              </IconButton>
                              <IconButton size="small" color="error" onClick={() => handleDelete(rule.id, fieldId)}>
                                <DeleteIcon fontSize="small" />
                              </IconButton>
                            </Stack>
                          </Stack>

                          {/* Inline edit form */}
                          {editingRuleId === rule.id && editForm && (
                            <RuleForm
                              form={editForm}
                              onChange={handleEditFormChange}
                              onSave={handleSaveEdit}
                              onCancel={handleCancelEdit}
                              saving={editSaving}
                              error={editError}
                              fieldName={field.destination_field}
                              isEdit
                            />
                          )}
                        </React.Fragment>
                      ))}
                    </Stack>
                  </Box>
                </Collapse>
              )}

              {/* ── Add-new form ── */}
              {isAddOpen && (
                <RuleForm
                  form={form}
                  onChange={handleFormChange}
                  onSave={handleSave}
                  onCancel={handleCloseForm}
                  saving={saving}
                  error={formError}
                  fieldName={field.destination_field}
                />
              )}
            </Paper>
          );
        })}
      </Stack>

      <Box sx={{ mt: 3, display: "flex", justifyContent: "flex-end" }}>
        <Button variant="outlined" onClick={onSkip}>Saltar este paso</Button>
      </Box>
    </Box>
  );
}

// ── Shared rule form (add + edit) ──────────────────────────────────────────────

function RuleForm({ form, onChange, onSave, onCancel, saving, error, fieldName, isEdit = false }) {
  return (
    <Box sx={{ mt: 1.5, p: 2, bgcolor: "background.default", borderRadius: 1, border: "1px dashed", borderColor: isEdit ? "primary.main" : "divider" }}>
      <Typography variant="caption" color="text.secondary" display="block" gutterBottom>
        {isEdit ? `Editando regla en "${fieldName}"` : `Nueva regla para "${fieldName}"`}
      </Typography>
      <Stack spacing={2}>
        <Stack direction={{ xs: "column", sm: "row" }} spacing={2}>
          <FormControl size="small" sx={{ minWidth: 240 }}>
            <InputLabel>Tipo de regla</InputLabel>
            <Select
              label="Tipo de regla"
              value={form.rule_type}
              onChange={(e) => onChange("rule_type", e.target.value)}
              MenuProps={{ PaperProps: { sx: { maxHeight: 420 } } }}
            >
              {RULE_GROUPS_PRE.flatMap((g) => renderRuleGroup(g, form._fieldType, "pre"))}
              {RULE_GROUPS_POST.flatMap((g) => renderRuleGroup(g, form._fieldType, "post"))}
            </Select>
          </FormControl>

          <FormControl size="small" sx={{ minWidth: 180 }}>
            <InputLabel>Severidad</InputLabel>
            <Select
              label="Severidad"
              value={form.severity}
              onChange={(e) => onChange("severity", e.target.value)}
            >
              {SEVERITY_OPTIONS.map((s) => (
                <MenuItem key={s.value} value={s.value}>{s.label}</MenuItem>
              ))}
            </Select>
          </FormControl>
        </Stack>

        <RuleParamsFields form={form} onChange={onChange} />

        <TextField
          size="small" fullWidth
          label="Mensaje personalizado (opcional)"
          value={form.custom_message}
          onChange={(e) => onChange("custom_message", e.target.value)}
          placeholder="Si está vacío se genera automáticamente"
        />

        {error && <Alert severity="error">{error}</Alert>}

        <Stack direction="row" spacing={1} justifyContent="flex-end">
          <Button size="small" onClick={onCancel} disabled={saving}>Cancelar</Button>
          <Button size="small" variant="contained" onClick={onSave} disabled={saving}>
            {saving ? <CircularProgress size={16} /> : isEdit ? "Guardar cambios" : "Guardar regla"}
          </Button>
        </Stack>
      </Stack>
    </Box>
  );
}

// ── Dynamic param inputs ───────────────────────────────────────────────────────

function RuleParamsFields({ form, onChange }) {
  const { rule_type, _fieldType } = form;

  if (rule_type === "_min_bound")
    return <BoundInput bound="min" fieldType={_fieldType} value={form._paramMin} onChange={(v) => onChange("_paramMin", v)} />;

  if (rule_type === "_max_bound")
    return <BoundInput bound="max" fieldType={_fieldType} value={form._paramMax} onChange={(v) => onChange("_paramMax", v)} />;

  if (rule_type === "regex") {
    const pattern = form._paramPattern;
    let regexError = null;
    if (pattern) { try { new RegExp(pattern); } catch { regexError = "Expresión regular inválida."; } }
    return (
      <TextField size="small" fullWidth required
        label="Expresión regular (pattern)"
        value={pattern}
        onChange={(e) => onChange("_paramPattern", e.target.value)}
        error={!!regexError}
        helperText={regexError || "Ejemplo: ^[A-Z]{2}\\d{4}$"}
      />
    );
  }

  if (rule_type === "allowed_values")
    return (
      <TextField size="small" fullWidth required
        label="Valores permitidos (separados por coma)"
        value={form._paramValues}
        onChange={(e) => onChange("_paramValues", e.target.value)}
        helperText="Ejemplo: ACTIVO, INACTIVO, PENDIENTE"
      />
    );

  if (rule_type === "ref_integrity")
    return (
      <Stack direction={{ xs: "column", sm: "row" }} spacing={2}>
        <TextField size="small" required label="Tabla referenciada"
          value={form._paramRefTable} onChange={(e) => onChange("_paramRefTable", e.target.value)}
          helperText="Nombre exacto de la tabla en BD" />
        <TextField size="small" required label="Columna referenciada"
          value={form._paramRefColumn} onChange={(e) => onChange("_paramRefColumn", e.target.value)}
          helperText="Columna PK/UK en esa tabla" />
      </Stack>
    );

  if (rule_type === "time_interval")
    return <TimeIntervalParams form={form} onChange={onChange} />;

  if (rule_type === "statistical_outlier")
    return <OutlierParams form={form} onChange={onChange} />;

  const hints = {
    required:           "Sin parámetros adicionales.",
    unique_batch:       "Sin parámetros. Detecta valores duplicados dentro del lote importado.",
    unique_table:       "Sin parámetros. Detecta valores duplicados en la tabla activa tras el merge.",
    email_format:       "Sin parámetros. Valida solo el formato (usuario@dominio.tld). No comprueba si el dominio existe.",
    email_reachable:    "Doble validación: 1) formato usuario@dominio.tld, 2) que el dominio tenga registro MX (DNS). Recomendado para campos reales.",
    url_format:         "Sin parámetros. Valida solo el formato (http://, https:// o ftp://). No comprueba si el servidor responde.",
    url_reachable:      "Doble validación: 1) formato http(s)://…, 2) que el servidor responda (HTTP HEAD). Recomendado para enlaces reales.",
    dni_format:         "Sin parámetros. Valida DNI español: 8 dígitos + letra de control (algoritmo mod-23).",
    nie_format:         "Sin parámetros. Valida NIE español: prefijo X/Y/Z + 7 dígitos + letra de control.",
    cif_format:         "Sin parámetros. Valida CIF de empresa española: letra de organización + 7 dígitos + dígito/letra de control.",
    iban_format:        "Sin parámetros. Valida IBAN según ISO 13616 (mod-97). Acepta cualquier país. Se ignoran espacios.",
    postal_code_format: "Sin parámetros. Valida código postal español: 5 dígitos con prefijo de provincia 01-52.",
    plate_format:       "Sin parámetros. Valida matrícula española post-2000: 4 dígitos + 3 letras consonantes (sin vocales, Ñ ni Q).",
  };
  return hints[rule_type] ? <FormHelperText>{hints[rule_type]}</FormHelperText> : null;
}

function BoundInput({ bound, fieldType, value, onChange }) {
  const isMin = bound === "min";
  if (fieldType === "string")
    return (
      <TextField size="small" required sx={{ maxWidth: 260 }}
        label={isMin ? "Número mínimo de caracteres" : "Número máximo de caracteres"}
        type="number" inputProps={{ min: 0, step: 1 }}
        value={value} onChange={(e) => onChange(e.target.value)}
        helperText={isMin ? "Longitud mínima del texto" : "Longitud máxima del texto"} />
    );
  if (fieldType === "integer")
    return (
      <TextField size="small" required sx={{ maxWidth: 220 }}
        label={isMin ? "Valor mínimo (entero)" : "Valor máximo (entero)"}
        type="number" inputProps={{ step: 1 }}
        value={value} onChange={(e) => onChange(e.target.value)} />
    );
  if (fieldType === "decimal")
    return (
      <TextField size="small" required sx={{ maxWidth: 220 }}
        label={isMin ? "Valor mínimo (decimal)" : "Valor máximo (decimal)"}
        type="number" inputProps={{ step: "any" }}
        value={value} onChange={(e) => onChange(e.target.value)}
        helperText="Usa punto como separador decimal" />
    );
  if (fieldType === "date")
    return (
      <TextField size="small" required sx={{ maxWidth: 220 }}
        label={isMin ? "Fecha mínima" : "Fecha máxima"}
        type="date" value={value} onChange={(e) => onChange(e.target.value)}
        InputLabelProps={{ shrink: true }} />
    );
  if (fieldType === "datetime")
    return (
      <TextField size="small" required sx={{ maxWidth: 260 }}
        label={isMin ? "Fecha y hora mínima" : "Fecha y hora máxima"}
        type="datetime-local" value={value} onChange={(e) => onChange(e.target.value)}
        InputLabelProps={{ shrink: true }} />
    );
  if (fieldType === "time")
    return (
      <TextField size="small" required sx={{ maxWidth: 200 }}
        label={isMin ? "Hora mínima" : "Hora máxima"}
        type="time" value={value} onChange={(e) => onChange(e.target.value)}
        InputLabelProps={{ shrink: true }}
        helperText="Formato HH:MM" />
    );
  if (fieldType === "latitude" || fieldType === "longitude") {
    const range = fieldType === "latitude" ? "[-90, 90]" : "[-180, 180]";
    return (
      <TextField size="small" required sx={{ maxWidth: 220 }}
        label={isMin ? "Valor mínimo" : "Valor máximo"}
        type="number" inputProps={{ step: "any" }}
        value={value} onChange={(e) => onChange(e.target.value)}
        helperText={`Rango válido: ${range}`} />
    );
  }
  return (
    <FormHelperText sx={{ color: "text.disabled" }}>
      Valor mínimo/máximo no aplicable al tipo &ldquo;{fieldType}&rdquo;.
    </FormHelperText>
  );
}

// ── Time-interval params ────────────────────────────────────────────────

function TimeIntervalParams({ form, onChange }) {
  const selected = form._paramWeekdays || [];

  const toggleWeekday = (day) => {
    const next = selected.includes(day)
      ? selected.filter((d) => d !== day)
      : [...selected, day].sort((a, b) => a - b);
    onChange("_paramWeekdays", next);
  };

  return (
    <Stack spacing={1.5}>
      <Box>
        <Typography variant="caption" color="text.secondary">
          Días de la semana (vacío = todos)
        </Typography>
        <Stack direction="row" spacing={0.5} sx={{ mt: 0.5, flexWrap: "wrap" }}>
          {WEEKDAYS.map((d) => (
            <Chip
              key={d.value}
              label={d.label}
              size="small"
              clickable
              color={selected.includes(d.value) ? "primary" : "default"}
              variant={selected.includes(d.value) ? "filled" : "outlined"}
              onClick={() => toggleWeekday(d.value)}
              sx={{ minWidth: 36 }}
            />
          ))}
        </Stack>
      </Box>
      <Stack direction={{ xs: "column", sm: "row" }} spacing={2} alignItems={{ sm: "center" }}>
        <TextField size="small" sx={{ maxWidth: 160 }}
          label="Hora desde" type="time"
          value={form._paramTimeFrom}
          onChange={(e) => onChange("_paramTimeFrom", e.target.value)}
          InputLabelProps={{ shrink: true }} />
        <TextField size="small" sx={{ maxWidth: 160 }}
          label="Hora hasta" type="time"
          value={form._paramTimeTo}
          onChange={(e) => onChange("_paramTimeTo", e.target.value)}
          InputLabelProps={{ shrink: true }} />
        <FormControlLabel
          control={
            <Checkbox
              size="small"
              checked={!!form._paramAllowOvernight}
              onChange={(e) => onChange("_paramAllowOvernight", e.target.checked)}
            />
          }
          label={
            <Typography variant="body2">Cruza medianoche (ej: 22:00–06:00)</Typography>
          }
        />
      </Stack>
      <FormHelperText>
        Todos los parámetros son opcionales. Sin días seleccionados se aceptan todos.
        Sin horas se ignora la franja horaria.
      </FormHelperText>
    </Stack>
  );
}

// ── Cross-column rules section ─────────────────────────────

const CROSS_OPERATORS = [
  { value: "lt",  label: "<",  desc: "menor que" },
  { value: "lte", label: "≤",  desc: "menor o igual que" },
  { value: "gt",  label: ">",  desc: "mayor que" },
  { value: "gte", label: "≥",  desc: "mayor o igual que" },
  { value: "eq",  label: "=",  desc: "igual que" },
  { value: "neq", label: "≠",  desc: "distinto de" },
];

function CrossColumnRulesSection({
  templateId, fields,
  fetchCrossRules, createCrossRule, updateCrossRule, deleteCrossRule,
}) {
  const [rules, setRules]       = useState([]);
  const [loading, setLoading]   = useState(true);
  const [error, setError]       = useState(null);
  const [adding, setAdding]     = useState(false);
  const [form, setForm]         = useState(null);
  const [saving, setSaving]     = useState(false);
  const [formError, setFormError] = useState(null);

  const load = useCallback(async () => {
    if (!templateId) return;
    setLoading(true); setError(null);
    try {
      const data = await fetchCrossRules(templateId);
      setRules(Array.isArray(data) ? data : []);
    } catch {
      setError("No se pudieron cargar las reglas entre columnas.");
    } finally {
      setLoading(false);
    }
  }, [templateId, fetchCrossRules]);

  useEffect(() => { load(); }, [load]);

  const handleStartAdd = () => {
    setAdding(true);
    setFormError(null);
    setForm({
      field_a:  fields[0]?.id ?? "",
      operator: "lte",
      field_b:  fields[1]?.id ?? "",
      severity: "error",
      custom_message: "",
    });
  };
  const handleCancelAdd = () => { setAdding(false); setForm(null); setFormError(null); };

  const handleSave = async () => {
    if (!form) return;
    setSaving(true); setFormError(null);
    try {
      const created = await createCrossRule(templateId, form);
      setRules((prev) => [...prev, created]);
      handleCancelAdd();
    } catch (err) {
      const d = err.response?.data;
      const msg = d?.field_b || d?.operator || d?.detail || "No se pudo guardar la regla.";
      setFormError(Array.isArray(msg) ? msg.join(" ") : msg);
    } finally {
      setSaving(false);
    }
  };

  const handleDelete = async (ruleId) => {
    try {
      await deleteCrossRule(ruleId);
      setRules((prev) => prev.filter((r) => r.id !== ruleId));
    } catch {
      setError("No se pudo eliminar la regla.");
    }
  };

  const handleToggleSeverity = async (rule) => {
    const next = rule.severity === "error" ? "warning" : "error";
    try {
      const updated = await updateCrossRule(rule.id, { severity: next });
      setRules((prev) => prev.map((r) => (r.id === rule.id ? updated : r)));
    } catch {
      setError("No se pudo actualizar la regla.");
    }
  };

  if (loading) return null;   // Quietly absent on first render — main step shows its own spinner
  if (fields.length < 2) return null;   // Cross-column needs at least 2 fields

  return (
    <Paper variant="outlined" sx={{ p: 2, mb: 2, borderColor: "primary.light" }}>
      <Stack direction="row" alignItems="center" justifyContent="space-between" sx={{ mb: 1 }}>
        <Stack direction="row" spacing={1} alignItems="center">
          <Typography variant="subtitle2">Reglas entre columnas</Typography>
          <Chip label={`${rules.length}`} size="small" color="primary" variant="outlined" />
        </Stack>
        <Button size="small" startIcon={<AddIcon />} onClick={handleStartAdd}
                disabled={adding}>
          Añadir relación
        </Button>
      </Stack>
      <Typography variant="caption" color="text.secondary" display="block" sx={{ mb: 1 }}>
        Compara dos campos del mismo registro (ej: <code>fecha_inicio ≤ fecha_fin</code>).
      </Typography>

      {error && <Alert severity="error" onClose={() => setError(null)} sx={{ mb: 1 }}>{error}</Alert>}

      {rules.length === 0 && !adding && (
        <Typography variant="body2" color="text.disabled" sx={{ fontStyle: "italic", py: 0.5 }}>
          No hay reglas entre columnas definidas.
        </Typography>
      )}

      <Stack spacing={0.5}>
        {rules.map((r) => (
          <Stack key={r.id} direction="row" alignItems="center" justifyContent="space-between"
                 sx={{ px: 1, py: 0.5, borderRadius: 1, bgcolor: "action.hover" }}>
            <Stack direction="row" spacing={1} alignItems="center" flexWrap="wrap">
              <Typography variant="body2" sx={{ fontFamily: "monospace", fontSize: "0.8rem" }}>
                {r.field_a_name} {r.operator_symbol} {r.field_b_name}
              </Typography>
              <Chip
                label={r.severity}
                size="small"
                color={r.severity === "error" ? "error" : "warning"}
                variant="outlined"
                clickable
                onClick={() => handleToggleSeverity(r)}
              />
              {r.custom_message && (
                <Typography variant="caption" color="text.secondary">
                  «{r.custom_message}»
                </Typography>
              )}
            </Stack>
            <IconButton size="small" color="error" onClick={() => handleDelete(r.id)}>
              <DeleteIcon fontSize="small" />
            </IconButton>
          </Stack>
        ))}
      </Stack>

      {adding && form && (
        <Box sx={{ mt: 1.5, p: 2, bgcolor: "background.default", borderRadius: 1, border: "1px dashed", borderColor: "divider" }}>
          <Typography variant="caption" color="text.secondary" display="block" gutterBottom>
            Nueva regla entre columnas
          </Typography>
          <Stack spacing={2}>
            <Stack direction={{ xs: "column", sm: "row" }} spacing={2}>
              <FormControl size="small" sx={{ minWidth: 200 }}>
                <InputLabel>Campo A</InputLabel>
                <Select
                  label="Campo A"
                  value={form.field_a}
                  onChange={(e) => setForm({ ...form, field_a: e.target.value })}
                >
                  {fields.map((f) => (
                    <MenuItem key={f.id} value={f.id}>
                      {f.destination_field} <Typography component="span" variant="caption" color="text.secondary">&nbsp;({f.field_type})</Typography>
                    </MenuItem>
                  ))}
                </Select>
              </FormControl>
              <FormControl size="small" sx={{ minWidth: 120 }}>
                <InputLabel>Operador</InputLabel>
                <Select
                  label="Operador"
                  value={form.operator}
                  onChange={(e) => setForm({ ...form, operator: e.target.value })}
                >
                  {CROSS_OPERATORS.map((op) => (
                    <MenuItem key={op.value} value={op.value}>
                      {op.label} ({op.desc})
                    </MenuItem>
                  ))}
                </Select>
              </FormControl>
              <FormControl size="small" sx={{ minWidth: 200 }}>
                <InputLabel>Campo B</InputLabel>
                <Select
                  label="Campo B"
                  value={form.field_b}
                  onChange={(e) => setForm({ ...form, field_b: e.target.value })}
                >
                  {fields.map((f) => (
                    <MenuItem key={f.id} value={f.id} disabled={f.id === form.field_a}>
                      {f.destination_field} <Typography component="span" variant="caption" color="text.secondary">&nbsp;({f.field_type})</Typography>
                    </MenuItem>
                  ))}
                </Select>
              </FormControl>
              <FormControl size="small" sx={{ minWidth: 140 }}>
                <InputLabel>Severidad</InputLabel>
                <Select
                  label="Severidad"
                  value={form.severity}
                  onChange={(e) => setForm({ ...form, severity: e.target.value })}
                >
                  <MenuItem value="error">Error (bloquea)</MenuItem>
                  <MenuItem value="warning">Aviso</MenuItem>
                </Select>
              </FormControl>
            </Stack>
            <TextField size="small" fullWidth
              label="Mensaje personalizado (opcional)"
              value={form.custom_message}
              onChange={(e) => setForm({ ...form, custom_message: e.target.value })}
              placeholder="Si está vacío se genera uno automático"
            />
            {formError && <Alert severity="error">{formError}</Alert>}
            <Stack direction="row" spacing={1} justifyContent="flex-end">
              <Button size="small" onClick={handleCancelAdd} disabled={saving}>Cancelar</Button>
              <Button size="small" variant="contained" onClick={handleSave}
                      disabled={saving || !form.field_a || !form.field_b || form.field_a === form.field_b}>
                {saving ? <CircularProgress size={16} /> : "Guardar regla"}
              </Button>
            </Stack>
          </Stack>
        </Box>
      )}
    </Paper>
  );
}

// ── Conditional rules section ──────────────────────────────

const COND_OPERATORS = [
  { value: "eq",           label: "=",            desc: "igual a",       requiresValue: true  },
  { value: "neq",          label: "≠",            desc: "distinto de",   requiresValue: true  },
  { value: "lt",           label: "<",            desc: "menor que",     requiresValue: true  },
  { value: "lte",          label: "≤",            desc: "menor o igual", requiresValue: true  },
  { value: "gt",           label: ">",            desc: "mayor que",     requiresValue: true  },
  { value: "gte",          label: "≥",            desc: "mayor o igual", requiresValue: true  },
  { value: "is_empty",     label: "está vacío",   desc: "es nulo o vacío", requiresValue: false },
  { value: "is_not_empty", label: "tiene valor",  desc: "no nulo",         requiresValue: false },
];

const COND_ASSERTIONS = [
  { value: "required",       label: "es obligatorio",         params: "none"     },
  { value: "must_be_empty",  label: "debe estar vacío",       params: "none"     },
  { value: "min_value",      label: "valor mínimo",           params: "min"      },
  { value: "max_value",      label: "valor máximo",           params: "max"      },
  { value: "allowed_values", label: "valores permitidos",     params: "values"   },
];

function ConditionalRulesSection({
  templateId, fields,
  fetchConditionalRules, createConditionalRule, updateConditionalRule, deleteConditionalRule,
}) {
  const [rules, setRules]       = useState([]);
  const [loading, setLoading]   = useState(true);
  const [error, setError]       = useState(null);
  const [adding, setAdding]     = useState(false);
  const [form, setForm]         = useState(null);
  const [saving, setSaving]     = useState(false);
  const [formError, setFormError] = useState(null);

  const load = useCallback(async () => {
    if (!templateId) return;
    setLoading(true); setError(null);
    try {
      const data = await fetchConditionalRules(templateId);
      setRules(Array.isArray(data) ? data : []);
    } catch {
      setError("No se pudieron cargar las reglas condicionales.");
    } finally {
      setLoading(false);
    }
  }, [templateId, fetchConditionalRules]);

  useEffect(() => { load(); }, [load]);

  const handleStartAdd = () => {
    setAdding(true);
    setFormError(null);
    setForm({
      condition_field:    fields[0]?.id ?? "",
      condition_operator: "eq",
      condition_value:    "",
      target_field:       fields[1]?.id ?? fields[0]?.id ?? "",
      target_assertion:   "required",
      target_params:      {},
      severity:           "error",
      custom_message:     "",
    });
  };
  const handleCancelAdd = () => { setAdding(false); setForm(null); setFormError(null); };

  const handleSave = async () => {
    if (!form) return;
    setSaving(true); setFormError(null);
    try {
      const payload = { ...form };
      // Clean condition_value when operator does not need it
      const opSpec = COND_OPERATORS.find((o) => o.value === payload.condition_operator);
      if (opSpec && !opSpec.requiresValue) payload.condition_value = "";
      // Clean target_params for assertions that don't take any
      const aSpec = COND_ASSERTIONS.find((a) => a.value === payload.target_assertion);
      if (aSpec && aSpec.params === "none") payload.target_params = {};

      const created = await createConditionalRule(templateId, payload);
      setRules((prev) => [...prev, created]);
      handleCancelAdd();
    } catch (err) {
      const d = err.response?.data;
      const msg = d?.condition_value || d?.target_params || d?.target_field || d?.detail || "No se pudo guardar la regla.";
      setFormError(Array.isArray(msg) ? msg.join(" ") : msg);
    } finally {
      setSaving(false);
    }
  };

  const handleDelete = async (ruleId) => {
    try {
      await deleteConditionalRule(ruleId);
      setRules((prev) => prev.filter((r) => r.id !== ruleId));
    } catch {
      setError("No se pudo eliminar la regla.");
    }
  };

  const handleToggleSeverity = async (rule) => {
    const next = rule.severity === "error" ? "warning" : "error";
    try {
      const updated = await updateConditionalRule(rule.id, { severity: next });
      setRules((prev) => prev.map((r) => (r.id === rule.id ? updated : r)));
    } catch {
      setError("No se pudo actualizar la regla.");
    }
  };

  if (loading) return null;
  if (fields.length < 1) return null;

  return (
    <Paper variant="outlined" sx={{ p: 2, mb: 2, borderColor: "secondary.light" }}>
      <Stack direction="row" alignItems="center" justifyContent="space-between" sx={{ mb: 1 }}>
        <Stack direction="row" spacing={1} alignItems="center">
          <Typography variant="subtitle2">Reglas condicionales</Typography>
          <Chip label={`${rules.length}`} size="small" color="secondary" variant="outlined" />
        </Stack>
        <Button size="small" startIcon={<AddIcon />} onClick={handleStartAdd} disabled={adding}>
          Añadir condición
        </Button>
      </Stack>
      <Typography variant="caption" color="text.secondary" display="block" sx={{ mb: 1 }}>
        "Si pasa A, entonces B…" La asserción solo se evalúa cuando la condición se cumple.
      </Typography>

      {error && <Alert severity="error" onClose={() => setError(null)} sx={{ mb: 1 }}>{error}</Alert>}

      {rules.length === 0 && !adding && (
        <Typography variant="body2" color="text.disabled" sx={{ fontStyle: "italic", py: 0.5 }}>
          No hay reglas condicionales definidas.
        </Typography>
      )}

      <Stack spacing={0.5}>
        {rules.map((r) => (
          <Stack key={r.id} direction="row" alignItems="center" justifyContent="space-between"
                 sx={{ px: 1, py: 0.5, borderRadius: 1, bgcolor: "action.hover" }}>
            <Stack direction="row" spacing={1} alignItems="center" flexWrap="wrap">
              <Typography variant="body2" sx={{ fontFamily: "monospace", fontSize: "0.78rem" }}>
                <Typography component="span" variant="caption" sx={{ color: "primary.main", mr: 0.5 }}>SI</Typography>
                {r.condition_field_name} {r.operator_symbol}
                {r.condition_operator !== "is_empty" && r.condition_operator !== "is_not_empty"
                  ? <Typography component="span" sx={{ color: "text.secondary", ml: 0.5 }}>{`"${r.condition_value}"`}</Typography>
                  : null}
                <Typography component="span" variant="caption" sx={{ color: "primary.main", mx: 0.5 }}>ENTONCES</Typography>
                {r.target_field_name}
                <Typography component="span" sx={{ color: "text.secondary", ml: 0.5 }}>{r.assertion_label}</Typography>
                {paramsLabelCondition(r.target_assertion, r.target_params)}
              </Typography>
              <Chip
                label={r.severity}
                size="small"
                color={r.severity === "error" ? "error" : "warning"}
                variant="outlined"
                clickable
                onClick={() => handleToggleSeverity(r)}
              />
              {r.custom_message && (
                <Typography variant="caption" color="text.secondary">«{r.custom_message}»</Typography>
              )}
            </Stack>
            <IconButton size="small" color="error" onClick={() => handleDelete(r.id)}>
              <DeleteIcon fontSize="small" />
            </IconButton>
          </Stack>
        ))}
      </Stack>

      {adding && form && (
        <ConditionalRuleForm
          form={form}
          onChange={(key, value) => setForm((prev) => ({ ...prev, [key]: value }))}
          onSave={handleSave}
          onCancel={handleCancelAdd}
          saving={saving}
          error={formError}
          fields={fields}
        />
      )}
    </Paper>
  );
}

function paramsLabelCondition(assertion, params) {
  if (!params) return null;
  if (assertion === "min_value" && params.min !== undefined)
    return <Typography component="span" variant="caption" color="text.secondary" sx={{ ml: 0.5 }}>{` (≥ ${params.min})`}</Typography>;
  if (assertion === "max_value" && params.max !== undefined)
    return <Typography component="span" variant="caption" color="text.secondary" sx={{ ml: 0.5 }}>{` (≤ ${params.max})`}</Typography>;
  if (assertion === "allowed_values" && Array.isArray(params.values))
    return <Typography component="span" variant="caption" color="text.secondary" sx={{ ml: 0.5 }}>{` (∈ ${params.values.slice(0,3).join(", ")}${params.values.length > 3 ? "…" : ""})`}</Typography>;
  return null;
}

function ConditionalRuleForm({ form, onChange, onSave, onCancel, saving, error, fields }) {
  const opSpec      = COND_OPERATORS.find((o) => o.value === form.condition_operator);
  const aSpec       = COND_ASSERTIONS.find((a) => a.value === form.target_assertion);
  const targetField = fields.find((f) => f.id === form.target_field);

  const setParam = (key, value) => {
    onChange("target_params", { ...(form.target_params || {}), [key]: value });
  };

  return (
    <Box sx={{ mt: 1.5, p: 2, bgcolor: "background.default", borderRadius: 1, border: "1px dashed", borderColor: "divider" }}>
      <Typography variant="caption" color="text.secondary" display="block" gutterBottom>
        Nueva regla condicional
      </Typography>
      <Stack spacing={2}>
        {/* SI <campo> <op> <valor> */}
        <Stack direction={{ xs: "column", sm: "row" }} spacing={2} alignItems={{ sm: "center" }}>
          <Typography variant="caption" color="primary.main" sx={{ fontWeight: 600, minWidth: 28 }}>SI</Typography>
          <FormControl size="small" sx={{ minWidth: 180 }}>
            <InputLabel>Campo condición</InputLabel>
            <Select
              label="Campo condición"
              value={form.condition_field}
              onChange={(e) => onChange("condition_field", e.target.value)}
            >
              {fields.map((f) => (
                <MenuItem key={f.id} value={f.id}>
                  {f.destination_field}{" "}
                  <Typography component="span" variant="caption" color="text.secondary">({f.field_type})</Typography>
                </MenuItem>
              ))}
            </Select>
          </FormControl>
          <FormControl size="small" sx={{ minWidth: 180 }}>
            <InputLabel>Operador</InputLabel>
            <Select
              label="Operador"
              value={form.condition_operator}
              onChange={(e) => onChange("condition_operator", e.target.value)}
            >
              {COND_OPERATORS.map((op) => (
                <MenuItem key={op.value} value={op.value}>
                  {op.label} <Typography component="span" variant="caption" color="text.secondary">&nbsp;({op.desc})</Typography>
                </MenuItem>
              ))}
            </Select>
          </FormControl>
          {opSpec?.requiresValue && (
            <TextField size="small" sx={{ minWidth: 160 }}
              label="Valor"
              value={form.condition_value}
              onChange={(e) => onChange("condition_value", e.target.value)}
            />
          )}
        </Stack>

        {/* ENTONCES <campo> <asserción> <params> */}
        <Stack direction={{ xs: "column", sm: "row" }} spacing={2} alignItems={{ sm: "center" }}>
          <Typography variant="caption" color="primary.main" sx={{ fontWeight: 600, minWidth: 80 }}>ENTONCES</Typography>
          <FormControl size="small" sx={{ minWidth: 180 }}>
            <InputLabel>Campo objetivo</InputLabel>
            <Select
              label="Campo objetivo"
              value={form.target_field}
              onChange={(e) => onChange("target_field", e.target.value)}
            >
              {fields.map((f) => (
                <MenuItem key={f.id} value={f.id}>
                  {f.destination_field}{" "}
                  <Typography component="span" variant="caption" color="text.secondary">({f.field_type})</Typography>
                </MenuItem>
              ))}
            </Select>
          </FormControl>
          <FormControl size="small" sx={{ minWidth: 200 }}>
            <InputLabel>Asserción</InputLabel>
            <Select
              label="Asserción"
              value={form.target_assertion}
              onChange={(e) => { onChange("target_assertion", e.target.value); onChange("target_params", {}); }}
            >
              {COND_ASSERTIONS.map((a) => (
                <MenuItem key={a.value} value={a.value}>{a.label}</MenuItem>
              ))}
            </Select>
          </FormControl>

          {aSpec?.params === "min" && (
            <TextField size="small" sx={{ maxWidth: 180 }}
              label={targetField?.field_type === "date" || targetField?.field_type === "datetime" || targetField?.field_type === "time" ? "Mínimo" : "Mínimo (numérico)"}
              type={targetField?.field_type === "date" ? "date"
                  : targetField?.field_type === "datetime" ? "datetime-local"
                  : targetField?.field_type === "time" ? "time"
                  : "number"}
              inputProps={{ step: "any" }}
              value={form.target_params?.min ?? ""}
              onChange={(e) => setParam("min", e.target.value)}
              InputLabelProps={{ shrink: true }}
            />
          )}
          {aSpec?.params === "max" && (
            <TextField size="small" sx={{ maxWidth: 180 }}
              label={targetField?.field_type === "date" || targetField?.field_type === "datetime" || targetField?.field_type === "time" ? "Máximo" : "Máximo (numérico)"}
              type={targetField?.field_type === "date" ? "date"
                  : targetField?.field_type === "datetime" ? "datetime-local"
                  : targetField?.field_type === "time" ? "time"
                  : "number"}
              inputProps={{ step: "any" }}
              value={form.target_params?.max ?? ""}
              onChange={(e) => setParam("max", e.target.value)}
              InputLabelProps={{ shrink: true }}
            />
          )}
          {aSpec?.params === "values" && (
            <TextField size="small" fullWidth
              label="Valores permitidos (separados por coma)"
              value={(form.target_params?.values || []).join(", ")}
              onChange={(e) => setParam("values", e.target.value.split(",").map((v) => v.trim()).filter(Boolean))}
              helperText="Ejemplo: ACTIVO, INACTIVO"
            />
          )}
        </Stack>

        <Stack direction={{ xs: "column", sm: "row" }} spacing={2}>
          <FormControl size="small" sx={{ minWidth: 140 }}>
            <InputLabel>Severidad</InputLabel>
            <Select
              label="Severidad"
              value={form.severity}
              onChange={(e) => onChange("severity", e.target.value)}
            >
              <MenuItem value="error">Error (bloquea)</MenuItem>
              <MenuItem value="warning">Aviso</MenuItem>
            </Select>
          </FormControl>
          <TextField size="small" fullWidth
            label="Mensaje personalizado (opcional)"
            value={form.custom_message}
            onChange={(e) => onChange("custom_message", e.target.value)}
            placeholder="Si está vacío se genera uno automático"
          />
        </Stack>

        {error && <Alert severity="error">{error}</Alert>}
        <Stack direction="row" spacing={1} justifyContent="flex-end">
          <Button size="small" onClick={onCancel} disabled={saving}>Cancelar</Button>
          <Button size="small" variant="contained" onClick={onSave}
                  disabled={saving || !form.condition_field || !form.target_field}>
            {saving ? <CircularProgress size={16} /> : "Guardar regla"}
          </Button>
        </Stack>
      </Stack>
    </Box>
  );
}

// ── Rule guide dialog ──────────────────────────────────────────────────

function RuleGuideDialog({ open, onClose }) {
  return (
    <Dialog open={open} onClose={onClose} fullWidth maxWidth="md" scroll="paper">
      <DialogTitle>Guía de reglas de validación</DialogTitle>
      <DialogContent dividers>
        <Typography variant="body2" color="text.secondary" gutterBottom>
          Las reglas se aplican a cada fila durante el dry-run y la importación.
          La <strong>severidad</strong> determina si una regla bloquea la fila
          (<em>error</em>) o solo deja constancia (<em>warning</em>).
        </Typography>

        <Typography variant="subtitle2" sx={{ mt: 2, mb: 1, fontWeight: 600 }}>
          Reglas pre-importación
        </Typography>
        <Typography variant="caption" color="text.secondary" display="block" sx={{ mb: 1 }}>
          Se evalúan antes de escribir en BD, fila a fila.
        </Typography>
        {RULE_GROUPS_PRE.map((g) => (
          <RuleGuideGroup key={g.label} group={g} />
        ))}

        <Typography variant="subtitle2" sx={{ mt: 3, mb: 1, fontWeight: 600 }}>
          Reglas entre columnas (cross-column)
        </Typography>
        <Typography variant="caption" color="text.secondary" display="block" sx={{ mb: 1 }}>
          Comparan dos campos del mismo registro tras coercer ambos. Se gestionan
          en la sección "Reglas entre columnas" arriba del listado de campos.
          Operadores: <code>&lt;</code>, <code>≤</code>, <code>&gt;</code>, <code>≥</code>,
          <code>=</code>, <code>≠</code>. Si los tipos no son comparables (string vs número),
          la regla se ignora silenciosamente sin bloquear la fila.
        </Typography>
        <Paper variant="outlined" sx={{ p: 1.5, mb: 1 }}>
          <Typography variant="body2" sx={{ fontWeight: 600 }}>Ejemplos típicos</Typography>
          <Box component="ul" sx={{ pl: 3, m: 0, "& li": { fontSize: "0.85rem", color: "text.secondary", mb: 0.3 } }}>
            <li><code>fecha_inicio ≤ fecha_fin</code> — orden cronológico</li>
            <li><code>salario_min &lt; salario_max</code> — rangos coherentes</li>
            <li><code>nivel_padre &lt; nivel_hijo</code> — jerarquías</li>
            <li><code>codigo_origen ≠ codigo_destino</code> — evitar bucles</li>
          </Box>
        </Paper>

        <Typography variant="subtitle2" sx={{ mt: 3, mb: 1, fontWeight: 600 }}>
          Reglas condicionales (if-then)
        </Typography>
        <Typography variant="caption" color="text.secondary" display="block" sx={{ mb: 1 }}>
          Aplican una asserción a un campo <strong>solo si</strong> se cumple una condición sobre otro
          (o el mismo) campo. La diferencia con las cross-column es la semántica de implicación:
          si la condición es falsa, la asserción no se evalúa. Operadores de condición:
          <code>=</code>, <code>≠</code>, <code>&lt;</code>, <code>≤</code>, <code>&gt;</code>, <code>≥</code>,
          <code>está vacío</code>, <code>tiene valor</code>. Asserciones:
          <code>required</code>, <code>must_be_empty</code>, <code>min_value</code>,
          <code>max_value</code>, <code>allowed_values</code>.
        </Typography>
        <Paper variant="outlined" sx={{ p: 1.5, mb: 1 }}>
          <Typography variant="body2" sx={{ fontWeight: 600 }}>Ejemplos típicos</Typography>
          <Box component="ul" sx={{ pl: 3, m: 0, "& li": { fontSize: "0.85rem", color: "text.secondary", mb: 0.3 } }}>
            <li><code>SI tipo_contrato = "externo" ENTONCES empresa_proveedora es obligatorio</code></li>
            <li><code>SI tiene_descuento = true ENTONCES porcentaje_descuento min_value 0.01</code></li>
            <li><code>SI estado = "ACTIVO" ENTONCES fecha_baja debe estar vacío</code></li>
            <li><code>SI pais = "ES" ENTONCES divisa allowed_values [EUR]</code></li>
            <li><code>SI codigo tiene valor ENTONCES cif es obligatorio</code></li>
          </Box>
        </Paper>

        <Typography variant="subtitle2" sx={{ mt: 3, mb: 1, fontWeight: 600 }}>
          Reglas post-importación
        </Typography>
        <Typography variant="caption" color="text.secondary" display="block" sx={{ mb: 1 }}>
          Se ejecutan tras el merge contra la tabla activa, en bloque.
        </Typography>
        {RULE_GROUPS_POST.map((g) => (
          <RuleGuideGroup key={g.label} group={g} />
        ))}

        <Typography variant="subtitle2" sx={{ mt: 3, mb: 1, fontWeight: 600 }}>
          Consejos
        </Typography>
        <Box component="ul" sx={{ pl: 3, m: 0, "& li": { fontSize: "0.85rem", color: "text.secondary", mb: 0.5 } }}>
          <li>El selector de tipo de regla se filtra automáticamente según el tipo del campo: solo verás opciones aplicables.</li>
          <li>Si dejas el mensaje personalizado vacío, se genera uno automático en español.</li>
          <li>Para validaciones que pueden producir falsos positivos (ej: outliers estadísticos), elige severidad <strong>warning</strong>: se reportan pero no bloquean la fila.</li>
          <li>Una sola fila puede acumular varias reglas violadas; todas se mostrarán en el dry-run.</li>
        </Box>
      </DialogContent>
      <DialogActions>
        <Button onClick={onClose}>Cerrar</Button>
      </DialogActions>
    </Dialog>
  );
}

function RuleGuideGroup({ group }) {
  return (
    <Paper variant="outlined" sx={{ p: 1.5, mb: 1 }}>
      <Typography variant="body2" sx={{ fontWeight: 600 }}>
        {group.label}
      </Typography>
      {group.desc && (
        <Typography variant="caption" color="text.secondary" display="block" sx={{ mb: 1 }}>
          {group.desc}
          {group.onlyFor && ` · Solo aplica a: ${group.onlyFor.join(", ")}`}
        </Typography>
      )}
      <Stack spacing={0.5} sx={{ mt: 0.5 }}>
        {group.items.map((it) => (
          <Box key={it.value} sx={{ pl: 1, borderLeft: "2px solid", borderColor: "divider" }}>
            <Typography variant="body2" sx={{ fontFamily: "monospace", fontSize: "0.8rem" }}>
              {it.label}
              {it.notFor && (
                <Typography component="span" variant="caption" color="text.disabled" sx={{ ml: 1 }}>
                  (no aplica a {it.notFor.join(", ")})
                </Typography>
              )}
            </Typography>
            {it.desc && (
              <Typography variant="caption" color="text.secondary" display="block">
                {it.desc}
              </Typography>
            )}
            {it.example && (
              <Typography variant="caption" color="primary.main" display="block" sx={{ fontFamily: "monospace", fontSize: "0.72rem" }}>
                ej: {it.example}
              </Typography>
            )}
          </Box>
        ))}
      </Stack>
    </Paper>
  );
}

// ── Statistical outlier params ──────────────────────────────────────────

function OutlierParams({ form, onChange }) {
  const method = form._paramMethod || "zscore";
  const helpByMethod = {
    zscore:        "Marca filas cuyo z-score supere el umbral. Recomendado para distribuciones aproximadamente normales. Umbral típico: 3.",
    iqr:           "Marca filas fuera de [Q1 − k·IQR, Q3 + k·IQR]. Robusto frente a valores extremos. Umbral típico: 1.5.",
    pct_deviation: "Marca filas que se desvían más de X % de la media. Sencillo e intuitivo. Umbral típico: 20 (%).",
  };

  const handleMethodChange = (newMethod) => {
    const def = OUTLIER_METHODS.find((m) => m.value === newMethod);
    onChange("_paramMethod", newMethod);
    if (def) onChange("_paramThreshold", String(def.defaultThreshold));
  };

  return (
    <Stack spacing={1.5}>
      <Stack direction={{ xs: "column", sm: "row" }} spacing={2}>
        <FormControl size="small" sx={{ minWidth: 280 }}>
          <InputLabel>Método</InputLabel>
          <Select
            label="Método"
            value={method}
            onChange={(e) => handleMethodChange(e.target.value)}
          >
            {OUTLIER_METHODS.map((m) => (
              <MenuItem key={m.value} value={m.value}>{m.label}</MenuItem>
            ))}
          </Select>
        </FormControl>
        <TextField size="small" sx={{ maxWidth: 160 }}
          label="Umbral" type="number" inputProps={{ step: "any" }}
          value={form._paramThreshold}
          onChange={(e) => onChange("_paramThreshold", e.target.value)} />
      </Stack>
      <FormHelperText>
        {helpByMethod[method]} Se recomienda severidad <strong>warning</strong> —
        un outlier no siempre es un error.
      </FormHelperText>
    </Stack>
  );
}
