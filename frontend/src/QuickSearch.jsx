import { useEffect, useRef, useState } from "react";
import { useNavigate } from "react-router";

import { get } from "./api.js";
import { age } from "./format.js";
import Icon from "./icons.jsx";
import { setTheme, THEMES } from "./theme.jsx";

/** Ctrl+K: jump to a page or patient, or run a command, from anywhere. */
export default function QuickSearch({ pages, canFindPatients, onLogOut }) {
  const dialog = useRef(null);
  const [text, setText] = useState("");
  const [patients, setPatients] = useState([]);
  const [at, setAt] = useState(0);
  const navigate = useNavigate();
  const wanted = text.trim();

  const open = () => {
    setText("");
    setAt(0);
    if (!dialog.current.open) dialog.current.showModal();
  };
  useEffect(() => {
    const onKey = (event) => {
      if ((event.ctrlKey || event.metaKey) && event.key.toLowerCase() === "k") {
        event.preventDefault();
        open();
      }
    };
    window.addEventListener("keydown", onKey);
    return () => window.removeEventListener("keydown", onKey);
  }, []);

  useEffect(() => {
    setPatients([]);
    if (!canFindPatients || wanted.length < 2) return undefined;
    const stop = new AbortController();
    // Wait for a pause in typing.
    const timer = setTimeout(() => {
      get("/patients", { search: wanted, page_size: 6 }, stop.signal)
        .then((data) => !stop.signal.aborted && setPatients(data.items))
        .catch(() => {});      // the commands still work without patients
    }, 250);
    return () => {
      clearTimeout(timer);
      stop.abort();
    };
  }, [wanted, canFindPatients]);

  const matches = (name) => name.toLowerCase().includes(wanted.toLowerCase());
  const items = [
    ...patients.map((p) => ({
      key: p.patient_id, icon: "patients",
      name: `${p.first_name} ${p.last_name}`,
      hint: `${age(p.date_of_birth)} years, ${p.city ?? p.gender}`,
      run: () => navigate(`/patients/${p.patient_id}`),
    })),
    ...[
      ...pages.map(([path, name, , icon]) => (
        { key: path, icon, name, hint: "Page", run: () => navigate(path) })),
      ...Object.entries(THEMES).map(([theme, name]) => ({
        key: theme, icon: theme, name: `${name} theme`, hint: "Appearance",
        run: () => setTheme(theme),
      })),
      { key: "logout", icon: "logout", name: "Log out", hint: "Account", run: onLogOut },
    ].filter((item) => matches(item.name)),
  ];
  const current = Math.min(at, items.length - 1);
  const choose = (item) => {
    dialog.current.close();
    item?.run();
  };
  const onKeyDown = (event) => {
    const step = { ArrowDown: 1, ArrowUp: -1 }[event.key];
    if (step && items.length) {
      event.preventDefault();
      setAt((current + step + items.length) % items.length);
    } else if (event.key === "Enter") {
      event.preventDefault();
      choose(items[current]);
    }
  };

  return (
    <>
      <button type="button" className="search-button" onClick={open}>
        <Icon name="search" />
        <span>{canFindPatients ? "Search patients and pages" : "Search pages"}</span>
        <kbd>Ctrl K</kbd>
      </button>
      <dialog ref={dialog} className="quick" aria-label="Quick search"
        onClick={(e) => e.target === dialog.current && dialog.current.close()}>
        <div className="quick-input">
          <Icon name="search" />
          <input value={text} role="combobox" aria-expanded="true"
            aria-controls="quick-list" aria-autocomplete="list"
            aria-activedescendant={items.length ? `quick-${current}` : undefined}
            aria-label={canFindPatients
              ? "Search patients and pages" : "Search pages"}
            placeholder={canFindPatients
              ? "Patient name, page or command" : "Page or command"}
            maxLength={100} onKeyDown={onKeyDown}
            onChange={(e) => {
              setText(e.target.value);
              setAt(0);
            }} />
        </div>
        <ul id="quick-list" role="listbox" aria-label="Results">
          {items.map((item, index) => (
            <li key={item.key} id={`quick-${index}`} role="option"
              aria-selected={index === current}
              onPointerMove={() => setAt(index)} onClick={() => choose(item)}>
              <Icon name={item.icon} /> {item.name} <span>{item.hint}</span>
            </li>
          ))}
        </ul>
        {!items.length && <p className="muted">Nothing found.</p>}
        <small>Arrow keys to move, Enter to open, Esc to close</small>
      </dialog>
    </>
  );
}
