import { Loaded, Table, Tile, useApi } from "../components.jsx";
import { day, number, sentence } from "../format.js";

export default function System() {
  const system = useApi("/system");
  return (
    <>
      <h1>System</h1>
      <Loaded from={system}>{(data) => {
        const missing = data.models.filter((m) => !m.file_present).length;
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
            <h2>Database</h2>
            <p className="muted">
              MySQL {data.database_version}. Tables that this website uses.
              MySQL estimates the number of records.
            </p>
            <Table rows={data.tables} rowKey={(t) => t.name} columns={[
              ["Table", (t) => <code>{t.name}</code>],
              ["Records, about", (t) => number(t.records), "number"],
              ["Size in MB", (t) => number(Math.round(t.megabytes)), "number"],
            ]} />
          </>
        );
      }}</Loaded>
    </>
  );
}
