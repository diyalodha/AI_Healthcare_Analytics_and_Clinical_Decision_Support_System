import { Empty, Loaded, Table, useApi } from "../../components.jsx";
import { age, day } from "../../format.js";

export default function Profile({ me }) {
  const person = useApi(`/patients/${me.patient_id}`);
  const profile = useApi("/me/profile");
  const doctors = useApi("/me/doctors");
  const Facts = ({ facts }) => (
    <dl className="facts card">{facts.map(([name, value]) => (
      <div key={name}><dt>{name}</dt><dd>{value || "–"}</dd></div>
    ))}</dl>
  );
  return (
    <>
      <h1>My profile</h1>
      <p className="muted">
        If something is wrong, please tell the hospital. It cannot be changed here.
      </p>
      <Loaded from={person}>{(p) => (
        <Facts facts={[
          ["Name", [p.first_name, p.middle_name, p.last_name].filter(Boolean).join(" ")],
          ["Born", `${day(p.date_of_birth)} (${age(p.date_of_birth)} years)`],
          ["Gender", p.gender], ["Blood group", p.blood_group],
          ["Height", p.height_cm && `${p.height_cm} cm`],
          ["Weight", p.weight_kg && `${p.weight_kg} kg`],
          ["Registered on", day(p.registration_date)],
        ]} />
      )}</Loaded>
      <Loaded from={profile}>{(d) => (
        <>
          <h2>Contact</h2>
          <Facts facts={[["Phone", d.phone], ["Email", d.email], ["Address", d.address]]} />
          <h2>Emergency contact</h2>
          {/* The imported data names each patient as their own contact. */}
          {d.emergency_number ? (
            <Facts facts={[["Name", d.emergency_name], ["Phone", d.emergency_number],
              ["Relationship", d.emergency_relationship]]} />
          ) : <Empty>No emergency contact with a phone number is recorded.</Empty>}
          <h2>Insurance</h2>
          {d.insurance ? (
            <Table rows={d.insurance} rowKey={(i) => i.policy_number}
              empty="No insurance is recorded." columns={[
                ["Company", (i) => i.provider],
                ["Policy number", (i) => i.policy_number],
                ["Type", (i) => i.policy_type],
                ["From", (i) => day(i.starts)],
                ["Until", (i) => day(i.ends)],
                ["Status", (i) => i.status],
              ]} />
          ) : <Empty>Not available yet.</Empty>}
        </>
      )}</Loaded>
      <h2>My doctors</h2>
      <Loaded from={doctors}>{(found) => (
        <Table rows={found} rowKey={(d) => d.doctor_id}
          empty="No doctor has treated you here yet." columns={[
            ["Name", (d) => d.name],
            ["Specialty", (d) => d.specialization],
            ["Department", (d) => d.department_name],
          ]} />
      )}</Loaded>
    </>
  );
}
