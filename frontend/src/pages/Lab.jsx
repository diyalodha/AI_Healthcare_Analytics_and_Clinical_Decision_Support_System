import { Bars } from "../charts.jsx";
import { Loaded, Table, Tile, useApi } from "../components.jsx";
import { number } from "../format.js";

export default function Lab() {
  const tests = useApi("/lab-tests");
  return (
    <>
      <h1>Lab</h1>
      <p>The tests that the laboratory offers, and how often each was done.</p>
      <Loaded from={tests}>{(data) => (
        <>
          <div className="tiles">
            <Tile name="Tests offered" icon="lab" tone="violet" value={data.length} />
            <Tile name="Results on record" icon="audit" tone="teal"
              value={data.reduce((sum, t) => sum + t.results, 0)} />
          </div>
          <section className="card">
            <Bars caption="Results by test" rows={data.map((t) => ({
              key: t.lab_test_id, name: t.name,
              parts: [{ value: t.results, tone: "main" }],
            }))} />
          </section>
          <h2>Normal ranges</h2>
          <Table rows={data} rowKey={(t) => t.lab_test_id} columns={[
            ["Test", (t) => t.name, , (t) => t.name],
            ["Category", (t) => t.category],
            ["Sample", (t) => t.sample_type],
            ["Normal range", (t) => t.reference_range && `${t.reference_range} ${t.unit ?? ""}`],
            ["Results", (t) => number(t.results), "number", (t) => t.results],
          ]} />
        </>
      )}</Loaded>
    </>
  );
}
