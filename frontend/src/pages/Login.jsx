import { useState } from "react";

import { logIn } from "../api.js";
import { ErrorBox, Field, useAction } from "../components.jsx";

export default function Login({ message, onLogin }) {
  const [username, setUsername] = useState("");
  const [password, setPassword] = useState("");
  const { run, busy, error } = useAction(async () => {
    await logIn(username.trim(), password);
    onLogin();
  });
  return (
    <div className="center">
      <form className="card narrow" onSubmit={(event) => {
        event.preventDefault();
        run();
      }}>
        <div className="brand">
          <img src="/assets/icon.svg" alt="" width="36" height="36" />
          Healthcare AI
        </div>
        <h1>Log in</h1>
        {message && <p className="note" role="status">{message}</p>}
        <Field label="Username">{(props) => (
          <input {...props} value={username} autoComplete="username" required
            autoFocus onChange={(e) => setUsername(e.target.value)} />
        )}</Field>
        <Field label="Password">{(props) => (
          <input {...props} type="password" value={password} required
            autoComplete="current-password"
            onChange={(e) => setPassword(e.target.value)} />
        )}</Field>
        <ErrorBox error={error} />
        <button disabled={busy}>{busy ? "Logging in…" : "Log in"}</button>
        <small>Academic project with synthetic patients. Not for clinical use.</small>
      </form>
    </div>
  );
}
