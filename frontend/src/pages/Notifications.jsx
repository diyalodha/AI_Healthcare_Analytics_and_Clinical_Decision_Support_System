import { useState } from "react";
import { Link } from "react-router";

import { post } from "../api.js";
import {
  Empty, ErrorBox, Loaded, Pager, useAction, useApi,
} from "../components.jsx";
import { dayAndTime } from "../format.js";
import Icon from "../icons.jsx";

const ICONS = { Appointment: "calendar", Prescription: "prescription",
  "AI Alert": "sparkle" };

/** Open what a message is about, and remember that it was read. */
export const markRead = (id) =>
  post("/notifications/read", { notification_id: id }).catch(() => {});

export const Message = ({ message: n, onRead }) => (
  <Link to={n.path ?? "/notifications"} onClick={() => {
    if (!n.is_read) markRead(n.notification_id).then(onRead);
  }}>
    <i className="chip blue"><Icon name={ICONS[n.kind] ?? "bell"} /></i>
    <span>{n.title}<small>{n.message}</small><small>{dayAndTime(n.sent_at)}</small></span>
    {!n.is_read && <b className="tag">New</b>}
  </Link>
);

export default function Notifications({ onRead }) {
  const [page, setPage] = useState(1);
  const messages = useApi("/notifications", { page });
  const { run, busy, error } = useAction(async () => {
    await post("/notifications/read", {});
    messages.reload();
    onRead();
  });
  return (
    <>
      <h1>Notifications</h1>
      <p className="muted">Shown on this website only. Nothing is sent by email or SMS.</p>
      <ErrorBox error={error} />
      <Loaded from={messages}>{(data) => (data.items.length ? (
        <>
          <button type="button" className="quiet" disabled={busy}
            onClick={run}>Mark all as read</button>
          <ul className="alerts card messages">{data.items.map((n) => (
            <li key={n.notification_id}><Message message={n} onRead={onRead} /></li>
          ))}</ul>
          <Pager data={data} onPage={setPage} />
        </>
      ) : <Empty>You have no notifications.</Empty>)}</Loaded>
    </>
  );
}
