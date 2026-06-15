import { useCallback } from "react";
import { apiGet, apiPost, apiPatch, apiDelete, apiPostFile } from "../../../services/api";

const BASE = "/api/ingestion";

/**
 * Custom hook that wraps every /api/ingestion/ endpoint.
 * Returns stable callback references (via useCallback) so they can be
 * safely used as effect dependencies.
 */
export default function useIngestionApi() {
  /** Fetch all available templates. */
  const fetchTemplates = useCallback(
    () => apiGet(`${BASE}/templates/`),
    []
  );

  /** Fetch the fields for a specific template. */
  const fetchTemplateFields = useCallback(
    (templateId) => apiGet(`${BASE}/templates/${templateId}/fields/`),
    []
  );

  /**
   * Upload a file for preview.
   * @param {File}         file       The file to upload
   * @param {number|string} templateId Selected template ID
   * @returns {{ job_id, detected_headers, preview_rows, ... }}
   */
  const uploadPreview = useCallback((file, templateId) => {
    const fd = new FormData();
    fd.append("file", file);
    fd.append("template_id", templateId);
    return apiPostFile(`${BASE}/upload-preview/`, fd);
  }, []);

  /**
   * Submit the column mapping and run the import (or dry-run).
   * @param {object} payload { job_id, column_mapping, extra_params }
   */
  const submitJob = useCallback(
    (payload) => apiPost(`${BASE}/jobs/`, payload),
    []
  );

  /** Poll / fetch job status and errors. */
  const fetchJobStatus = useCallback(
    (jobId) => apiGet(`${BASE}/jobs/${jobId}/`),
    []
  );

  /** Fetch paginated import history. */
  const fetchHistory = useCallback(
    (params = {}) => apiGet(`${BASE}/history/`, params),
    []
  );

  /**
   * Link an existing upload job to a schema (existing template).
   * Used in the file-first wizard when the user picks "Esquema existente".
   * @param {string} jobId         UUID of the import job
   * @param {number} templateId    ID of the DatasetTemplate
   * @param {object} columnMapping { sourceHeader: destinationField, ... }
   */
  const linkJobToSchema = useCallback(
    (jobId, templateId, columnMapping) =>
      apiPatch(`${BASE}/jobs/${jobId}/link/`, { template_id: templateId, column_mapping: columnMapping }),
    []
  );

  /** List all available user-defined schemas. */
  const fetchSchemas = useCallback(
    () => apiGet(`${BASE}/schemas/`),
    []
  );

  /**
   * Fetch all validation rules for a template (grouped by field).
   * GET /api/ingestion/schemas/{templateId}/rules/
   */
  const fetchValidationRules = useCallback(
    (templateId) => apiGet(`${BASE}/schemas/${templateId}/rules/`),
    []
  );

  /**
   * Create a validation rule for a field within a template.
   * POST /api/ingestion/schemas/{templateId}/rules/
   */
  const createValidationRule = useCallback(
    (templateId, ruleData) => apiPost(`${BASE}/schemas/${templateId}/rules/`, ruleData),
    []
  );

  /**
   * Update an existing validation rule (partial update).
   * PATCH /api/ingestion/validation-rules/{ruleId}/
   */
  const updateValidationRule = useCallback(
    (ruleId, ruleData) => apiPatch(`${BASE}/validation-rules/${ruleId}/`, ruleData),
    []
  );

  /**
   * Delete a validation rule by its pk.
   * DELETE /api/ingestion/validation-rules/{ruleId}/
   */
  const deleteValidationRule = useCallback(
    (ruleId) => apiDelete(`${BASE}/validation-rules/${ruleId}/`),
    []
  );

  /**
   * Trigger post-import validation for a completed job.
   * POST /api/ingestion/jobs/{jobId}/post-validate/
   */
  const postValidate = useCallback(
    (jobId) => apiPost(`${BASE}/jobs/${jobId}/post-validate/`, {}),
    []
  );

  // ── Cross-column rules ────────────────────────────────

  /** GET /api/ingestion/schemas/{templateId}/cross-rules/ */
  const fetchCrossRules = useCallback(
    (templateId) => apiGet(`${BASE}/schemas/${templateId}/cross-rules/`),
    []
  );

  /** POST /api/ingestion/schemas/{templateId}/cross-rules/ */
  const createCrossRule = useCallback(
    (templateId, ruleData) => apiPost(`${BASE}/schemas/${templateId}/cross-rules/`, ruleData),
    []
  );

  /** PATCH /api/ingestion/cross-rules/{ruleId}/ */
  const updateCrossRule = useCallback(
    (ruleId, ruleData) => apiPatch(`${BASE}/cross-rules/${ruleId}/`, ruleData),
    []
  );

  /** DELETE /api/ingestion/cross-rules/{ruleId}/ */
  const deleteCrossRule = useCallback(
    (ruleId) => apiDelete(`${BASE}/cross-rules/${ruleId}/`),
    []
  );

  // ── Conditional rules ─────────────────────────────────

  /** GET /api/ingestion/schemas/{templateId}/conditional-rules/ */
  const fetchConditionalRules = useCallback(
    (templateId) => apiGet(`${BASE}/schemas/${templateId}/conditional-rules/`),
    []
  );

  /** POST /api/ingestion/schemas/{templateId}/conditional-rules/ */
  const createConditionalRule = useCallback(
    (templateId, ruleData) => apiPost(`${BASE}/schemas/${templateId}/conditional-rules/`, ruleData),
    []
  );

  /** PATCH /api/ingestion/conditional-rules/{ruleId}/ */
  const updateConditionalRule = useCallback(
    (ruleId, ruleData) => apiPatch(`${BASE}/conditional-rules/${ruleId}/`, ruleData),
    []
  );

  /** DELETE /api/ingestion/conditional-rules/{ruleId}/ */
  const deleteConditionalRule = useCallback(
    (ruleId) => apiDelete(`${BASE}/conditional-rules/${ruleId}/`),
    []
  );

  return {
    fetchTemplates,
    fetchTemplateFields,
    uploadPreview,
    submitJob,
    fetchJobStatus,
    fetchHistory,
    linkJobToSchema,
    fetchSchemas,
    fetchValidationRules,
    createValidationRule,
    updateValidationRule,
    deleteValidationRule,
    postValidate,
    fetchCrossRules,
    createCrossRule,
    updateCrossRule,
    deleteCrossRule,
    fetchConditionalRules,
    createConditionalRule,
    updateConditionalRule,
    deleteConditionalRule,
  };
}
