import { useCallback, useEffect, useState } from "react";
import {
  Navigate, Route, Routes, useLocation, useNavigate,
} from "react-router";

import { logOut, whenExpired, whoAmI } from "./api.js";
import { ErrorBox, Loading, SafetyNet } from "./components.jsx";
import Account from "./pages/Account.jsx";
import Analytics from "./pages/Analytics.jsx";
import Appointments from "./pages/Appointments.jsx";
import AuditLog from "./pages/AuditLog.jsx";
import Departments from "./pages/admin/Departments.jsx";
import Directory from "./pages/admin/Directory.jsx";
import Dashboard from "./pages/Dashboard.jsx";
import DecisionSupport from "./pages/doctor/DecisionSupport.jsx";
import Doctors from "./pages/Doctors.jsx";
import Lab from "./pages/Lab.jsx";
import Login from "./pages/Login.jsx";
import NewPassword from "./pages/NewPassword.jsx";
import Notifications from "./pages/Notifications.jsx";
import Home from "./pages/patient/Home.jsx";
import Insights from "./pages/patient/Insights.jsx";
import Profile from "./pages/patient/Profile.jsx";
import Patient from "./pages/Patient.jsx";
import Patients from "./pages/Patients.jsx";
import Pharmacy from "./pages/Pharmacy.jsx";
import Report from "./pages/Report.jsx";
import Reviews from "./pages/Reviews.jsx";
import Roles from "./pages/Roles.jsx";
import System from "./pages/System.jsx";
import Users from "./pages/Users.jsx";
import Shell from "./Shell.jsx";

/** The pages this user may open: [path, name, page, icon].
 * The API checks every request as well. */
function pagesFor(user, onRead) {
  const notifications = ["/notifications", "Notifications",
    <Notifications onRead={onRead} />, "bell"];
  if (user.patient_id) {
    return [
      ["/", "Dashboard", <Home me={user} />, "dashboard"],
      ["/record", "My record", <Patient me={user} />, "directory"],
      ["/appointments", "Appointments", <Appointments me={user} />, "calendar"],
      ["/insights", "Health insights", <Insights />, "sparkle"],
      notifications,
      ["/profile", "My profile", <Profile me={user} />, "users"],
      ["/account", "My account", <Account me={user} />, "account"],
    ];
  }
  // Without patients or users to manage, the dashboard is the analytics.
  const onlyTotals = !user.can_view_patients && !user.can_manage_users;
  return [
    ["/", "Dashboard", onlyTotals ? <Analytics title="Dashboard" />
      : <Dashboard me={user} />, "dashboard"],
    user.can_view_risks && ["/decision-support", "AI decision support",
      <DecisionSupport me={user} />, "sparkle"],
    user.can_review_risks && ["/reviews", "Reviews", <Reviews />, "reviews"],
    user.can_view_patients && ["/patients", "Patients", <Patients />, "patients"],
    !onlyTotals && ["/appointments", "Appointments", <Appointments me={user} />, "calendar"],
    user.doctor_id && notifications,
    ["/lab", "Lab", <Lab />, "lab"],
    ["/pharmacy", "Pharmacy", <Pharmacy />, "prescription"],
    user.can_manage_users && ["/users", "Users", <Users me={user} />, "users"],
    user.can_manage_users && ["/directory", "Patient directory", <Directory />, "directory"],
    user.can_manage_users && ["/departments", "Departments", <Departments />, "departments"],
    user.can_manage_users && ["/doctors", "Doctors", <Doctors />, "doctors"],
    user.can_manage_users && ["/roles", "Permissions", <Roles />, "roles"],
    user.can_manage_users && ["/audit-log", "Audit log", <AuditLog />, "audit"],
    !onlyTotals && ["/analytics", "Analytics", <Analytics />, "analytics"],
    user.can_manage_users && ["/system", "System", <System />, "system"],
    ["/account", "My account", <Account me={user} />, "account"],
  ].filter(Boolean);
}

export default function App() {
  const [user, setUser] = useState(null);
  const [error, setError] = useState(null);
  const [message, setMessage] = useState("");
  const [loggedIn, setLoggedIn] = useState(true);     // until the API says no
  const [readCount, setReadCount] = useState(0);
  const onRead = useCallback(() => setReadCount((n) => n + 1), []);
  const navigate = useNavigate();
  const { pathname } = useLocation();

  const leave = useCallback((text) => {
    setUser(null);
    setLoggedIn(false);
    setMessage(text);
  }, []);

  const loadUser = useCallback(async () => {
    setError(null);
    try {
      const found = await whoAmI();
      setUser(found);
      if (!found) setLoggedIn(false);
    } catch (problem) {
      setError(problem);
    }
  }, []);

  useEffect(() => {
    whenExpired(() => leave("Your login has ended. Please log in again."));
  }, [leave]);
  useEffect(() => {
    if (loggedIn) loadUser();
  }, [loggedIn, loadUser]);

  if (!loggedIn) {
    return <Login message={message} onLogin={() => {
      setMessage("");
      setLoggedIn(true);
    }} />;
  }
  if (error) {
    return <div className="center"><ErrorBox error={error} retry={loadUser} /></div>;
  }
  if (!user) return <div className="center"><Loading /></div>;
  if (user.must_change_password) {
    return (
      <div className="center">
        <div className="card narrow">
          <h1>Choose your own password</h1>
          <p>You logged in with a temporary password. Replace it to continue.</p>
          <NewPassword username={user.username} onDone={loadUser} />
        </div>
      </div>
    );
  }

  const pages = pagesFor(user, onRead);
  const endLogin = async () => {
    await logOut().catch(() => {});
    navigate("/");
    leave("You are logged out.");
  };
  return (
    <Shell user={user} pages={pages} onLogOut={endLogin}
      read={{ count: readCount, more: onRead }}>
      <SafetyNet key={pathname}><Routes>
        {pages.map(([path, , page]) => (
          <Route key={path} path={path} element={page} />
        ))}
        {user.can_view_patients && (
          <>
            <Route path="/patients/:id" element={<Patient me={user} />} />
            <Route path="/patients/:id/report" element={<Report me={user} />} />
          </>
        )}
        {user.patient_id && <Route path="/report" element={<Report me={user} />} />}
        <Route path="*" element={<Navigate to="/" replace />} />
      </Routes></SafetyNet>
      <footer>
        Academic project with synthetic patients. Estimates support a
        doctor's decision. They are not a diagnosis and are not for
        clinical use.
      </footer>
    </Shell>
  );
}
