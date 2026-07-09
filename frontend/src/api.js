const BASE = "/api";

async function request(path, options = {}) {
  const timeout = options._timeout || 60000;
  delete options._timeout;
  const controller = new AbortController();
  const timer = setTimeout(() => controller.abort(), timeout);
  try {
    const res = await fetch(`${BASE}${path}`, {
      headers: { "Content-Type": "application/json" },
      signal: controller.signal,
      ...options,
    });
    if (!res.ok) {
      let detail = res.statusText;
      try {
        const body = await res.json();
        detail = body.detail || detail;
      } catch (e) {
        /* ignore */
      }
      throw new Error(detail);
    }
    if (res.status === 204) return null;
    return await res.json();
  } finally {
    clearTimeout(timer);
  }
}

export const api = {
  // Articles
  listArticles: () => request("/articles"),
  createArticle: (title, raw_text) =>
    request("/articles", {
      method: "POST",
      body: JSON.stringify({ title, raw_text }),
    }),
  getArticle: (id) => request(`/articles/${id}`),
  deleteArticle: (id) => request(`/articles/${id}`, { method: "DELETE" }),

  // Training state
  getState: (id) => request(`/training/${id}/state`),
  advanceStage: (id, stage) =>
    request(`/training/${id}/advance`, {
      method: "POST",
      body: JSON.stringify({ stage }),
    }),
  advanceLayer: (id) =>
    request(`/training/${id}/advance_layer`, { method: "POST" }),

  // Grading
  gradeSegment: (id, segment_id, recognized_text) =>
    request(`/training/${id}/grade`, {
      method: "POST",
      body: JSON.stringify({ segment_id, recognized_text }),
    }),
  reciteLayer: (id, recognized_text) =>
    request(`/training/${id}/recite`, {
      method: "POST",
      body: JSON.stringify({ recognized_text }),
    }),
  finalRecite: (id, recognized_text) =>
    request(`/training/${id}/final_recite`, {
      method: "POST",
      body: JSON.stringify({ recognized_text }),
    }),

  // Cross-layer review
  getCrossReview: (id) => request(`/training/${id}/cross_review`),
  clearReview: (id, segmentId) =>
    request(`/training/${id}/clear_review/${segmentId}`, { method: "POST" }),
  unclearReview: (id, segmentId) =>
    request(`/training/${id}/unclear_review/${segmentId}`, { method: "POST" }),
};
