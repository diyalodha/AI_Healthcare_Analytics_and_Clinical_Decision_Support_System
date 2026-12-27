import { Link } from "react-router";

import { Loaded, PageHead, Tile, useApi } from "../../components.jsx";
import { age, currentMedicines, greeting } from "../../format.js";
import { NextVisits } from "../Appointments.jsx";
import { Allergies, Medicines, VitalCards } from "../Overview.jsx";

export default function Home({ me }) {
  const url = `/patients/${me.patient_id}`;
  const person = useApi(url);
  const visits = useApi("/appointments", { status: "Scheduled", page_size: 1 });
  const prescriptions = useApi(`${url}/prescriptions`, { page_size: 100 });
  const insights = useApi("/me/insights");
  const messages = useApi("/notifications", { unread: true, page_size: 1 });
  const show = (from, value) => (from.data ? value(from.data) : "–");
  return (
    <>
      <PageHead title="My health dashboard">
        {greeting()}, {me.full_name}. Here is your health at a glance.
      </PageHead>
      <div className="tiles">
        <Tile name="Booked visits" icon="calendar" to="/appointments"
          value={show(visits, (d) => d.total)} />
        <Tile name="Current medicines" icon="prescription" tone="teal"
          to="/record?tab=prescriptions"
          value={show(prescriptions, (d) => currentMedicines(d.items).length)} />
        <Tile name="Reviewed health insights" icon="sparkle" tone="violet" to="/insights"
          value={show(insights, (d) => d.insights.length)} />
        <Tile name="New notifications" icon="bell" tone="rose" to="/notifications"
          value={show(messages, (d) => d.total)} />
      </div>
      <Loaded from={person}>{(p) => (
        <VitalCards patientId={me.patient_id} adult={age(p.date_of_birth) >= 18} />
      )}</Loaded>
      <div className="cards">
        <div className="stack">
          <NextVisits me={me} />
          <Allergies patientId={me.patient_id} />
        </div>
        <Medicines patientId={me.patient_id} to="/record" />
      </div>
      <p><Link to="/report">Health report to print or save</Link></p>
    </>
  );
}
