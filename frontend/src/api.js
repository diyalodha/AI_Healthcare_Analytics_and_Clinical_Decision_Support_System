// Calls to the backend, and the login token.

const BASE = "/api/v1";
const KEY = "healthcare-token";

// Kept for this browser tab only, and gone when the tab is closed.
let token = sessionStorage.getItem(KEY);
let onExpired = () => {};

export const hasToken = () => Boolean(token);
export const whenExpired = (action) => { onExpired = action; };

export function setToken(value) {
  token = value;
  if (value) sessionStorage.setItem(KEY, value);
  else sessionStorage.removeItem(KEY);
}

export class ApiError extends Error {
  constructor(status, message) {
    super(message);
    this.status = status;
  }
}

function messageFrom(status, body) {
  if (typeof body?.detail === "string") return body.detail;
  // Invalid input comes as a list, one entry per problem.
  if (Array.isArray(body?.detail)) {
    return body.detail.map((problem) => {
      const field = problem.loc?.slice(1).join(" ").replaceAll("_", " ");
      const text = problem.msg.replace(/^Value error, /, "");
      return field ? `${field}: ${text}` : text;
    }).join(". ");
  }
  return `The server could not answer (error ${status}).`;
}

async function send(path, options = {}) {
  const used = token;
  let response;
  try {
    response = await fetch(BASE + path, {
      ...options,
      headers: {
        ...(used && { Authorization: `Bearer ${used}` }),
        ...options.headers,
      },
    });
  } catch (error) {
    if (error.name === "AbortError") throw error;
    throw new ApiError(0, "The server cannot be reached. Is the API running?");
  }
  if (response.status === 204) return null;
  const body = await response.json().catch(() => null);
  options.signal?.throwIfAborted();
  if (!response.ok) {
    // Only if it is still the current login, not one from before.
    if (response.status === 401 && used && used === token) {
      setToken(null);
      onExpired();
    }
    throw new ApiError(response.status, messageFrom(response.status, body));
  }
  return body;
}

export function get(path, params = {}, signal) {
  // A list is sent as one entry for each value.
  const filled = Object.entries(params).flatMap(([key, value]) =>
    (Array.isArray(value) ? value : [value]).map((one) => [key, one])).filter(
    ([, value]) => value !== "" && value !== null && value !== undefined);
  const query = new URLSearchParams(filled).toString();
  return send(query ? `${path}?${query}` : path, { signal });
}

const withBody = (method) => (path, body) => send(path, {
  method,
  headers: { "Content-Type": "application/json" },
  body: body === undefined ? undefined : JSON.stringify(body),
});
export const post = withBody("POST");
export const patch = withBody("PATCH");

export async function logIn(username, password) {
  setToken(null);
  const answer = await send("/auth/login", {
    method: "POST",
    body: new URLSearchParams({ username, password }),
  });
  setToken(answer.access_token);
}

export async function logOut() {
  try {
    await post("/auth/logout");
  } finally {
    setToken(null);
  }
}
