import axios from "axios";

const BASE_URL =
  process.env.REACT_APP_BACKEND_URL || "http://localhost:8000";

const client = axios.create({ baseURL: BASE_URL });

/* Attach JWT token to every request automatically */
client.interceptors.request.use((config) => {
  const token = localStorage.getItem("access_token");
  if (token) {
    config.headers.Authorization = `Bearer ${token}`;
  }
  return config;
});

/* Auto-refresh JWT on 401 — retry original request once with new token */
client.interceptors.response.use(
  (response) => response,
  async (error) => {
    const original = error.config;
    if (error.response?.status === 401 && !original._retried) {
      original._retried = true;
      const refresh = localStorage.getItem("refresh_token");
      if (refresh) {
        try {
          const res = await axios.post(`${BASE_URL}/api/token/refresh/`, { refresh });
          const newToken = res.data.access;
          localStorage.setItem("access_token", newToken);
          original.headers.Authorization = `Bearer ${newToken}`;
          return client(original);
        } catch {
          // Refresh failed — clear session and redirect to login
          localStorage.removeItem("access_token");
          localStorage.removeItem("refresh_token");
          localStorage.removeItem("username");
          window.location.href = "/TFG/login";
        }
      } else {
        window.location.href = "/TFG/login";
      }
    }
    return Promise.reject(error);
  }
);

/**
 * GET helper – returns response data directly.
 * @param {string} url   Relative URL (e.g. "/api/ingestion/templates/")
 * @param {object} params Query-string params
 */
export async function apiGet(url, params = {}) {
  const response = await client.get(url, { params });
  return response.data;
}

/**
 * POST helper (JSON body) – returns response data directly.
 * @param {string} url  Relative URL
 * @param {object} data JSON payload
 */
export async function apiPost(url, data = {}) {
  const response = await client.post(url, data);
  return response.data;
}

/**
 * PATCH helper (JSON body).
 * @param {string} url  Relative URL
 * @param {object} data JSON payload
 */
export async function apiPatch(url, data = {}) {
  const response = await client.patch(url, data);
  return response.data;
}

/**
 * DELETE helper – returns response data directly.
 * @param {string} url  Relative URL
 */
export async function apiDelete(url) {
  const response = await client.delete(url);
  return response.data;
}

/**
 * POST helper (multipart/form-data) – for file uploads.
 * @param {string}   url      Relative URL
 * @param {FormData} formData FormData instance
 */
export async function apiPostFile(url, formData) {
  const response = await client.post(url, formData, {
    headers: { "Content-Type": "multipart/form-data" },
  });
  return response.data;
}

/**
 * Dashboard stats helpers.
 * All accept optional { template_id } to scope to one table.
 */
export const apiGetStats = (params = {}) =>
  apiGet("/api/ingestion/stats/", params);

export const apiGetTimeline = (params = {}) =>
  apiGet("/api/ingestion/stats/timeline/", params);

export const apiGetErrorStats = (params = {}) =>
  apiGet("/api/ingestion/stats/errors/", params);

/** Field-level error distribution. */
export const apiGetFieldErrors = (params = {}) =>
  apiGet("/api/ingestion/stats/field-errors/", params);

/** User-defined schemas list — used by Dashboard table selector. */
export const apiGetSchemas = () =>
  apiGet("/api/ingestion/schemas/");

/** Table metadata (row counts active/staging/historico). */
export const apiGetTableMeta = () =>
  apiGet("/api/ingestion/tables/");

/** KPI aggregation over imported data with optional filters and grouping. */
export const apiGetTableKpi = (tableName, body) =>
  apiPost(`/api/ingestion/tables/${tableName}/kpi/`, body);

/** Saved Analytics chart configurations (per-user). */
export const apiListSavedCharts  = () =>
  apiGet("/api/ingestion/analytics-charts/");
export const apiSaveChart        = (body) =>
  apiPost("/api/ingestion/analytics-charts/", body);
export const apiDeleteSavedChart = (id) =>
  apiDelete(`/api/ingestion/analytics-charts/${id}/`);

export default client;
