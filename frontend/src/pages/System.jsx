import { Loaded, Table, Tile, useApi } from "../components.jsx";
import { day, dayAndTime, number, sentence } from "../format.js";

function Messages() {
  const sent = useApi("/notifications/summary");
  return (
    <>
      <h2>Notifications</h2>
      <p className="muted">
        Messages that this website has shown to doctors and patients. Their text
        can be medical, so only the numbers are shown.
      </p>
      <Loaded from={sent}>{(rows) => (
        <Table rows={rows} rowKey={(r) => r.kind + r.sent_to}
          empty="No notification has been sent yet." columns={[
            ["About", (r) => r.kind],
            ["To", (r) => r.sent_to],
            ["Sent", (r) => number(r.sent), "number"],
            ["Read", (r) => number(r.seen), "number"],
            ["Latest", (r) => dayAndTime(r.latest)],
          ]} />
      )}</Loaded>
    </>
  );
}

export default function System() {
  const system = useApi("/system");
  return (
    <>
      <h1>System</h1>
      <Loaded from={system}>{(data) => {
        const missing = data.models.filter((m) => !m.file_present).length;
        const empty = data.tables.filter((t) => !t.records);
        return (
          <>
            <div className="tiles">
              <Tile name="Database answer time, ms" icon="system" tone="teal"
                value={Math.max(1, Math.round(data.database_answer_ms))} />
              <Tile name="Records, about" icon="audit"
                value={data.tables.reduce((sum, t) => sum + t.records, 0)} />
              <Tile name="Models in use" icon="analytics" tone={missing ? "rose" : "blue"}
                value={data.models.length - missing} />
            </div>
            {missing > 0 && (
              <p className="error" role="alert">
                {missing} model files are missing, so their reasons and the
                what-if lab do not work.
              </p>
            )}
            <h2>AI models</h2>
            <Table rows={data.models} rowKey={(m) => m.name} empty="No model details found." columns={[
              ["Estimates", (m) => sentence(m.name)],
              ["Version", (m) => m.version],
              ["Trained on", (m) => day(m.trained_on)],
              ["Data", (m) => m.data],
              ["Training records", (m) => number(m.training_records), "number"],
              ["Model file", (m) => (m.file_present ? "Present" : "Missing")],
            ]} />
            <h2>Login rules</h2>
            <dl className="facts card">
              <div><dt>A login ends after</dt><dd>{data.settings.token_minutes} minutes</dd></div>
              <div><dt>Wrong passwords allowed</dt><dd>{data.settings.login_max_failures}</dd></div>
              <div><dt>Then locked for</dt><dd>{data.settings.login_lock_minutes} minutes</dd></div>
            </dl>
            <p className="muted">
              These are set in the server's .env file and cannot be changed on the
              website, so that a stolen login cannot weaken them.
            </p>
            <Messages />
            <h2>Database</h2>
            <p className="muted">
              MySQL {data.database_version}. Tables that this website uses.
              MySQL estimates the number of records.
            </p>
            <Table rows={data.tables} rowKey={(t) => t.name} columns={[
              ["Table", (t) => <code>{t.name}</code>, , (t) => t.name],
              ["Records, about", (t) => number(t.records), "number", (t) => t.records],
              ["Size in MB", (t) => number(Math.round(t.megabytes)), "number", (t) => t.megabytes],
            ]} />
            {empty.length > 0 && (
              <p className="muted">
                {empty.length} tables have no records yet. They fill up when
                people use the website, for example when a doctor reviews a
                result or plans a follow-up.
              </p>
            )}
            <h2>Data imports</h2>
            <p>
              Not available: the import scripts do not save in the database
              when they ran or how many records they loaded.
            </p>
          </>
        );
      }}</Loaded>
    </>
  );
}
