import { useState } from "react";
import { useSearchParams } from "react-router";

import { Bars } from "../charts.jsx";
import { Field, Loaded, Pager, Table, Tile, useApi } from "../components.jsx";

const bars = (rows) => rows.map(({ name, count }) => (
  { key: name, name, parts: [{ value: count, tone: "main" }] }));

export default function Pharmacy() {
  const [query, setQuery] = useSearchParams();
  const filters = {
    search: query.get("search") ?? "", drug_class: query.get("drug_class") ?? "",
  };
  const [text, setText] = useState(filters.search);
  const summary = useApi("/medications/summary");
  const list = useApi("/medications",
    { ...filters, page: Number(query.get("page")) || 1, page_size: 15 });
  const show = (changes) => setQuery(Object.fromEntries(
    Object.entries({ ...filters, ...changes }).filter(([, value]) => value)));
  return (
    <>
      <h1>Pharmacy</h1>
      <p>The hospital's medicines and how often doctors prescribed them.</p>
      <Loaded from={summary}>{(data) => (
        <>
          <div className="tiles">
            <Tile name="Medicines" icon="prescription" tone="rose" value={data.medicines} />
            <Tile name="Times prescribed" icon="audit" tone="teal" value={data.prescribed} />
            <Tile name="Classes of medicine" icon="dashboard" tone="violet" value={data.classes.length} />
          </div>
          <div className="cards">
            <section className="card"><Bars caption="Prescribed, by class" rows={bars(data.classes)} /></section>
            <section className="card"><Bars caption="Prescribed most often" rows={bars(data.top)} /></section>
          </div>
        </>
      )}</Loaded>
      <h2>Find a medicine</h2>
      <form className="filters" onSubmit={(event) => {
        event.preventDefault();
        show({ search: text.trim() });
      }}>
        <Field label="Name or generic name">{(props) => (
          <input {...props} type="search" value={text} minLength={2} maxLength={100}
            onChange={(e) => setText(e.target.value)} />
        )}</Field>
        <Field label="Class">{(props) => (
          <select {...props} value={filters.drug_class}
            onChange={(e) => show({ drug_class: e.target.value })}>
            <option value="">All</option>
            {summary.data?.classes.map(({ name }) => name).sort()
              .map((name) => <option key={name}>{name}</option>)}
          </select>
        )}</Field>
        <button>Search</button>
      </form>
      <Loaded from={list}>{(data) => (
        <>
          <Table rows={data.items} rowKey={(m) => m.medication_id}
            empty="No medicine matches." columns={[
              ["Name", (m) => m.name],
              ["Generic name", (m) => m.generic_name],
              ["Class", (m) => m.drug_class],
              ["Used for", (m) => m.used_for],
              ["Form", (m) => [m.dosage_form, m.strength].filter(Boolean).join(", ")],
            ]} />
          <Pager data={data} onPage={(page) => show({ page })} />
        </>
      )}</Loaded>
      <p className="muted">
        Stock is not shown, because the hospital's records do not contain any
        stock numbers.
      </p>
    </>
  );
}
