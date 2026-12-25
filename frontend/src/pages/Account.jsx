import { useState } from "react";

import NewPassword from "./NewPassword.jsx";

export default function Account({ me }) {
  const [saved, setSaved] = useState(false);
  return (
    <>
      <h1>My account</h1>
      <section className="card">
        <dl className="facts">
          <div><dt>Name</dt><dd>{me.full_name}</dd></div>
          <div><dt>Username</dt><dd>{me.username}</dd></div>
          <div><dt>Role</dt><dd>{me.role}</dd></div>
        </dl>
        <p className="muted">An admin can change your name or username.</p>
      </section>
      <section className="card narrow">
        <h2>Change password</h2>
        {saved && <p className="note" role="status">Your password was changed. Other devices are logged out.</p>}
        <NewPassword username={me.username} onDone={() => setSaved(true)} />
      </section>
    </>
  );
}
