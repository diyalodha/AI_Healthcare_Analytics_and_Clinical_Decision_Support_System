import { useEffect, useRef, useState } from "react";
import { Link, NavLink, useLocation } from "react-router";

import { Avatar, Brand, Empty, useApi } from "./components.jsx";
import { Feedback } from "./feedback.jsx";
import { number } from "./format.js";
import Icon from "./icons.jsx";
import { Message } from "./pages/Notifications.jsx";
import QuickSearch from "./QuickSearch.jsx";
import { ThemeSwitch, ThemeToggle } from "./theme.jsx";

const SMALL = "healthcare-small-menu";
// Shown in the top bar as well, if the user may open them.
const SHORTCUTS = ["/patients", "/decision-support", "/reviews",
  "/appointments", "/pharmacy", "/users", "/analytics", "/record", "/insights"];
const CHECK_AGAIN = 120_000;

/** A button that opens a small window; the browser closes it with Esc or a
 * click elsewhere, and a followed link closes it as well. */
function PopUp({ id, label, className, iconOnly, button, children }) {
  const box = useRef(null);
  return (
    <>
      <button type="button" className={className} popoverTarget={id}
        aria-label={iconOnly ? label : undefined} title={label}>{button}</button>
      <div ref={box} id={id} popover="auto" className="pop" role="group"
        aria-label={label}
        onClick={(e) => e.target.closest("a") && box.current.hidePopover()}>
        {children}
      </div>
    </>
  );
}

function Alerts({ alerts, messages, onRead }) {
  const found = alerts.data ?? [];
  const unread = messages.data?.items ?? [];
  const count = found.length + (messages.data?.total ?? 0);
  return (
    <PopUp id="alerts" className="round" iconOnly button={(
      <><Icon name="bell" />{count > 0 && <b className="count">{count > 99 ? "99+" : count}</b>}</>
    )} label={count ? `Alerts, ${count}` : "Alerts"}>
      <h2>Alerts</h2>
      {alerts.error && <p className="muted">{alerts.error.message}</p>}
      {messages.error && <p className="muted">{messages.error.message}</p>}
      {(alerts.data ?? messages.data) && !count && <Empty>Nothing needs your attention.</Empty>}
      <ul className="alerts">
        {found.map((a) => (
          <li key={a.title}>
            <Link to={a.path}>
              <i className={`chip ${{ High: "rose", Medium: "amber" }[a.priority] ?? "blue"}`}>
                <Icon name={a.priority === "Low" ? "bell" : "alert"} />
              </i>
              <span>{a.title}<small>{a.priority} priority</small></span>
              <strong>{number(a.count)}</strong>
            </Link>
          </li>
        ))}
        {unread.map((n) => (
          <li key={n.notification_id}><Message message={n} onRead={onRead} /></li>
        ))}
      </ul>
      {messages.data && <Link to="/notifications">All notifications</Link>}
    </PopUp>
  );
}

/** The way back from this page. */
function Breadcrumbs({ pages, pathname }) {
  const page = pages.find(([path]) => path !== "/"
    && (pathname === path || pathname.startsWith(`${path}/`)));
  if (!page) return null;
  const [path, name] = page;
  const inside = pathname !== path;
  return (
    <nav aria-label="Breadcrumb" className="crumbs">
      <ol>
        <li><Link to="/">Home</Link></li>
        <li>{inside ? <Link to={path}>{name}</Link>
          : <span aria-current="page">{name}</span>}</li>
        {inside && <li><span aria-current="page">Record</span></li>}
      </ol>
    </nav>
  );
}

/** Top bar and side menu around every page. */
export default function Shell({ user, pages, onLogOut, read, children }) {
  const [small, setSmall] = useState(localStorage.getItem(SMALL) === "yes");
  const [open, setOpen] = useState(false);     // on a phone
  const { pathname } = useLocation();
  const alerts = useApi(user.patient_id ? null : "/alerts");
  // Messages go to doctors and patients. read counts what was just read.
  const messages = useApi(user.patient_id || user.doctor_id
    ? "/notifications" : null, { unread: true, page_size: 5 }, read.count);
  const { reload } = alerts;
  const { reload: reloadMessages } = messages;

  useEffect(() => {
    setOpen(false);
    const timer = setInterval(() => {
      reload();
      reloadMessages();
    }, CHECK_AGAIN);
    return () => clearInterval(timer);
  }, [pathname, reload, reloadMessages]);

  const resize = () => {
    localStorage.setItem(SMALL, small ? "no" : "yes");
    setSmall(!small);
  };
  // High alerts are also shown beside the page that they lead to.
  const urgent = (path) => (alerts.data ?? [])
    .filter((a) => a.priority === "High" && a.path.split("?")[0] === path)
    .reduce((sum, a) => sum + a.count, 0);

  return (
    <div className={small ? "layout small" : "layout"}>
      <header className="top">
        <button type="button" className="round for-phone" aria-expanded={open}
          aria-controls="menu" aria-label="Menu" onClick={() => setOpen(!open)}>
          <Icon name="menu" />
        </button>
        <Brand />
        <nav aria-label="Shortcuts" className="shortcuts">
          {pages.filter(([path]) => SHORTCUTS.includes(path)).slice(0, 5)
            .map(([path, name, , icon]) => (
              <NavLink key={path} to={path} className={`tint-${icon}`}>
                <Icon name={icon} />{name}
              </NavLink>
            ))}
        </nav>
        <QuickSearch pages={pages} canFindPatients={user.can_view_patients}
          onLogOut={onLogOut} />
        <Alerts alerts={alerts} messages={messages} onRead={read.more} />
        <ThemeToggle />
        <PopUp id="me" className="me" label={`Account of ${user.full_name}`}
          button={(
            <>
              <Avatar name={user.full_name} />
              <span><i className="unseen">Account:</i><strong>{user.full_name}</strong><small>{user.role}</small></span>
              <Icon name="down" />
            </>
          )}>
          <div className="person">
            <Avatar name={user.full_name} />
            <div><strong>{user.full_name}</strong><span>{user.role}</span></div>
          </div>
          <ThemeSwitch />
          <Link to="/account">Password and account</Link>
          <button type="button" className="quiet" onClick={onLogOut}>
            <Icon name="logout" /> Log out
          </button>
        </PopUp>
      </header>
      <div id="menu" className={open ? "side open" : "side"}>
        <nav aria-label="Main">
          {pages.map(([path, name, , icon]) => {
            const count = urgent(path);
            return (
              <NavLink key={path} to={path} end={path === "/"}
                className={`tint-${icon}`} title={small ? name : undefined}>
                <Icon name={icon} /><span className="name">{name}</span>
                {count > 0 && (
                  <b className="count" title={`${number(count)} urgent`}>
                    {count > 99 ? "99+" : count}
                  </b>
                )}
              </NavLink>
            );
          })}
        </nav>
        <button type="button" className="resize" onClick={resize}
          title={small ? "Larger menu" : undefined}>
          <Icon name="collapse" />
          <span className="name">{small ? "Larger menu" : "Smaller menu"}</span>
        </button>
      </div>
      <main>
        <Breadcrumbs pages={pages} pathname={pathname} />
        {children}
      </main>
      <Feedback />
    </div>
  );
}
