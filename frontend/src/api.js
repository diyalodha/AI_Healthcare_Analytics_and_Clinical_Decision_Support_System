// Calls to the backend. The login is a cookie that scripts cannot read, so
// this file only knows whether somebody is logged in.

const BASE = "/api/v1";
// The backend only accepts the cookie together with this header.
const FROM_WEBSITE = { "X-Requested-With": "website" };

let logins = 0;
let login = 0;       // the number of the current login, or 0
let onExpired = () => {};
// Tabs share one login. After a new one, the others must load again.
const tabs = new BroadcastChannel("healthcare-login");
tabs.onmessage = () => window.location.reload();

export const whenExpired = (action) => { onExpired = action; };
const loggedIn = () => {
  logins += 1;
  login = logins;
};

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
  const used = login;
  let response;
  try {
    response = await fetch(BASE + path, {
      ...options,
      headers: { ...FROM_WEBSITE, ...options.headers },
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
    if (response.status === 401 && used && used === login) {
      login = 0;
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

/** Who is logged in, or null. */
export async function whoAmI() {
  try {
    const user = await get("/auth/me");
    if (!login) loggedIn();
    return user;
  } catch (problem) {
    if (problem.status === 401) return null;
    throw problem;
  }
}

export async function logIn(username, password) {
  login = 0;
  await send("/auth/login", {
    method: "POST",
    body: new URLSearchParams({ username, password }),
  });
  loggedIn();
  tabs.postMessage("new login");
}

export async function logOut() {
  try {
    await post("/auth/logout");
  } finally {
    login = 0;
  }
}
