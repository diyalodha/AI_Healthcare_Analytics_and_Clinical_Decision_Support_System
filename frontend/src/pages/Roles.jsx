import { Loaded, Table, useApi } from "../components.jsx";

const RIGHTS = [
  ["can_view_patients", "Patient records"], ["can_view_risks", "AI risk estimates"],
  ["can_review_risks", "Review estimates"], ["can_manage_users", "Manage users"],
  ["can_view_finances", "Financial data"],
];

export default function Roles() {
  const roles = useApi("/roles");
  return (
    <>
      <h1>Permissions</h1>
      <p className="muted">
        What each role may do. The API checks this on every request. A doctor
        only sees their own patients, and an admin sees no medical records.
      </p>
      <Loaded from={roles}>{(data) => (
        <Table rows={data} rowKey={(r) => r.role} columns={[
          ["Role", (r) => <><strong>{r.role}</strong><small>{r.description}</small></>],
          ...RIGHTS.map(([key, title]) => [title, (r) => (
            r[key] ? <strong className="yes">✓ Yes</strong> : <span className="muted">No</span>
          )]),
          ["Users", (r) => r.users, "number"],
        ]} />
      )}</Loaded>
      <p className="muted">
        The rights of a role are fixed by the setup scripts, so that nobody
        can widen their own access here. Choose a user's role when you create
        the account.
      </p>
    </>
  );
}
