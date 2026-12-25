import { useState } from "react";

import { logIn, post } from "../api.js";
import { ErrorBox, Field, useAction } from "../components.jsx";

/** Changing a password ends every login, so this logs in again. */
export default function NewPassword({ username, onDone }) {
  const empty = { current: "", next: "", repeat: "" };
  const [values, setValues] = useState(empty);
  const { run, busy, error } = useAction(async () => {
    if (values.next !== values.repeat) {
      throw new Error("The new passwords do not match.");
    }
    await post("/auth/change-password", {
      current_password: values.current, new_password: values.next,
    });
    await logIn(username, values.next);
    setValues(empty);
    onDone();
  });
  const input = (name, autoComplete) => (props) => (
    <input {...props} type="password" required autoComplete={autoComplete}
      minLength={name === "current" ? undefined : 12} maxLength={128}
      value={values[name]}
      onChange={(e) => setValues({ ...values, [name]: e.target.value })} />
  );
  return (
    <form onSubmit={(event) => {
      event.preventDefault();
      run();
    }}>
      <Field label="Current password">{input("current", "current-password")}</Field>
      <Field label="New password" hint="At least 12 characters">
        {input("next", "new-password")}</Field>
      <Field label="Repeat the new password">{input("repeat", "new-password")}</Field>
      <ErrorBox error={error} />
      <button disabled={busy}>{busy ? "Saving…" : "Change password"}</button>
    </form>
  );
}
