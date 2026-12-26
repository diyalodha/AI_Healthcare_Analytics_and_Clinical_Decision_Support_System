import { useCallback, useEffect, useState } from "react";
import {
  Navigate, NavLink, Route, Routes, useLocation, useNavigate,
} from "react-router";

import { get, hasToken, logOut, setToken, whenExpired } from "./api.js";
import { Avatar, Brand, ErrorBox, Loading, SafetyNet } from "./components.jsx";
import Icon from "./icons.jsx";
import Account from "./pages/Account.jsx";
import Analytics from "./pages/Analytics.jsx";
import AuditLog from "./pages/AuditLog.jsx";
import Dashboard from "./pages/Dashboard.jsx";
import Doctors from "./pages/Doctors.jsx";
import Login from "./pages/Login.jsx";
import NewPassword from "./pages/NewPassword.jsx";
import Patient from "./pages/Patient.jsx";
import Patients from "./pages/Patients.jsx";
import Reviews from "./pages/Reviews.jsx";
import Roles from "./pages/Roles.jsx";
import System from "./pages/System.jsx";
import Users from "./pages/Users.jsx";
import QuickSearch from "./QuickSearch.jsx";
import { ThemeSwitch } from "./theme.jsx";

/** The pages this user may open: [path, name, page, icon].
 * The API checks every request as well. */
function pagesFor(user) {
  // Without patients or users to manage, the dashboard is the analytics.
  const onlyTotals = !user.can_view_patients && !user.can_manage_users;
  return [
    ["/", "Dashboard", onlyTotals ? <Analytics title="Dashboard" />
      : <Dashboard me={user} />, "dashboard"],
    user.can_review_risks && ["/reviews", "Reviews", <Reviews />, "reviews"],
    user.can_view_patients && ["/patients", "Patients", <Patients />, "patients"],
    user.can_manage_users && ["/users", "Users", <Users me={user} />, "users"],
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
  const [loggedIn, setLoggedIn] = useState(hasToken());
  const navigate = useNavigate();
  const { pathname } = useLocation();

  const leave = useCallback((text) => {
    setToken(null);
    setUser(null);
    setLoggedIn(false);
    setMessage(text);
  }, []);

  const loadUser = useCallback(async () => {
    setError(null);
    try {
      setUser(await get("/auth/me"));
    } catch (problem) {
      if (problem.status !== 401) setError(problem);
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

  const pages = pagesFor(user);
  const endLogin = async () => {
    await logOut().catch(() => {});
    navigate("/");
    leave("You are logged out.");
  };
  return (
    <div className="layout">
      <header className="side">
        <Brand />
        <QuickSearch pages={pages} canFindPatients={user.can_view_patients}
          onLogOut={endLogin} />
        <nav aria-label="Main">
          {pages.map(([path, name, , icon]) => (
            <NavLink key={path} to={path} end={path === "/"}>
              <Icon name={icon} />{name}
            </NavLink>
          ))}
        </nav>
        <div className="who">
          <ThemeSwitch />
          <div className="person">
            <Avatar name={user.full_name} />
            <div><strong>{user.full_name}</strong><span>{user.role}</span></div>
          </div>
          <button className="quiet" onClick={endLogin}>Log out</button>
        </div>
      </header>
      <main>
        <SafetyNet key={pathname}><Routes>
          {pages.map(([path, , page]) => (
            <Route key={path} path={path} element={page} />
          ))}
          {user.can_view_patients && (
            <Route path="/patients/:id" element={<Patient me={user} />} />
          )}
          <Route path="*" element={<Navigate to="/" replace />} />
        </Routes></SafetyNet>
        <footer>
          Academic project with synthetic patients. Estimates support a
          doctor's decision. They are not a diagnosis and are not for
          clinical use.
        </footer>
      </main>
    </div>
  );
}
