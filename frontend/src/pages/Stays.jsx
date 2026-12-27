import { useState } from "react";

import { Bars, MonthChart } from "../charts.jsx";
import { Field, Loaded, useApi } from "../components.jsx";
import { day, fullMonths } from "../format.js";

/** Admissions beside discharges, and how long patients stayed. */
export default function Stays() {
  const stays = useApi("/analytics/stays");
  const [year, setYear] = useState("");
  return (
    <section>
      <h2>Discharges and length of stay</h2>
      <Loaded from={stays}>{({ months, stays: lengths, latest_admission: latest }) => {
        const full = fullMonths(months, latest);
        const years = [...new Set(full.map((m) => m.month.slice(0, 4)))].reverse();
        const shown = year ? full.filter((m) => m.month.startsWith(year))
          : full.slice(-12);
        return full.length > 0 && (
          <>
            <div className="filters">
              <Field label="Months">{(props) => (
                <select {...props} value={year} onChange={(e) => setYear(e.target.value)}>
                  <option value="">Last 12 full months</option>
                  {years.map((y) => <option key={y}>{y}</option>)}
                </select>
              )}</Field>
            </div>
            <div className="cards wide-first">
              <div className="card">
                <MonthChart caption="Admissions and discharges by month" rows={shown} />
                <small>
                  The records of admissions end on {day(latest)}. That month
                  is not complete, so it is left out.
                </small>
              </div>
              <div className="card">
                <Bars caption="Length of stay, all years" rows={lengths.map((s) => ({
                  key: s.days, name: s.days === 1 ? "1 day" : `${s.days} days`,
                  parts: [{ value: s.admissions, tone: "main" }],
                }))} />
              </div>
            </div>
          </>
        );
      }}</Loaded>
    </section>
  );
}
