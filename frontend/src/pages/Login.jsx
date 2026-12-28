import { useState } from "react";

import { logIn } from "../api.js";
import {
  Brand, ErrorBox, Field, PasswordInput, Pulse, useAction,
} from "../components.jsx";
import { ThemeSwitch } from "../theme.jsx";

export default function Login({ message, onLogin }) {
  const [username, setUsername] = useState("");
  const [password, setPassword] = useState("");
  const { run, busy, error } = useAction(async () => {
    await logIn(username, password);
    onLogin();
  });
  return (
    <main className="login">
      <section className="login-art">
        <Brand />
        <div>
          <p className="slogan">See the risk. See the reason. Decide together.</p>
          <p>
            <b>Sahetu</b> (<span lang="sa">सहेतु</span>) means “having a reason”.
            Estimates for seven diseases and hospital readmission, each with
            the reasons behind it. The doctor always decides.
          </p>
        </div>
        <Pulse />
      </section>
      <section className="login-form">
        <ThemeSwitch />
        <form onSubmit={(event) => {
          event.preventDefault();
          run();
        }}>
          <h1>Log in</h1>
          {message && <p className="note" role="status">{message}</p>}
          <Field label="Username">{(props) => (
            <input {...props} value={username} autoComplete="username" required
              autoFocus onChange={(e) => setUsername(e.target.value)} />
          )}</Field>
          <Field label="Password">{(props) => (
            <PasswordInput {...props} value={password} required
              autoComplete="current-password"
              onChange={(e) => setPassword(e.target.value)} />
          )}</Field>
          <ErrorBox error={error} />
          <button disabled={busy}>{busy ? "Logging in…" : "Log in"}</button>
          <small>Because every health decision deserves a reason.</small>
        </form>
      </section>
    </main>
  );
}
