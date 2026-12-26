// Short messages in the corner, and questions before a sensitive step.
// Both can be used from anywhere; Shell shows them.

import { useEffect, useRef, useSyncExternalStore } from "react";

import Icon from "./icons.jsx";

const SHOWN_FOR = 8000;

/** A value that components can watch. */
function store(value) {
  const watchers = new Set();
  return {
    get: () => value,
    set: (next) => {
      value = next;
      watchers.forEach((changed) => changed());
    },
    watch: (changed) => {
      watchers.add(changed);
      return () => watchers.delete(changed);
    },
  };
}
const useStore = ({ watch, get }) => useSyncExternalStore(watch, get);

const messages = store([]);
const question = store(null);
let last = 0;

const close = (id) =>
  messages.set(messages.get().filter((m) => m.id !== id));

/** Tell the user that something was done. */
export function toast(text) {
  last += 1;
  messages.set([...messages.get().slice(-2), { id: last, text }]);
}

/** Ask first. Gives true only if the user agrees. */
export const confirm = (details) => new Promise((resolve) => {
  question.set({ ...details, resolve });
});

function Message({ id, text }) {
  const timer = useRef(null);
  const wait = () => { timer.current = setTimeout(() => close(id), SHOWN_FOR); };
  const stay = () => clearTimeout(timer.current);
  useEffect(() => {
    wait();
    return stay;
  }, []);
  return (
    <div className="toast" onPointerEnter={stay} onPointerLeave={wait}>
      <Icon name="done" /><span>{text}</span>
      <button type="button" className="round" aria-label="Close message"
        onClick={() => close(id)}><Icon name="close" /></button>
    </div>
  );
}

function Question({ title, text, action, resolve }) {
  const box = useRef(null);
  useEffect(() => box.current.showModal(), []);
  const answer = (agreed) => {
    question.set(null);
    resolve(agreed);
  };
  return (
    <dialog ref={box} className="ask" aria-labelledby="ask-title"
      onCancel={() => answer(false)}>
      <h2 id="ask-title">{title}</h2>
      <p>{text}</p>
      <div className="buttons">
        <button type="button" className="quiet" autoFocus
          onClick={() => answer(false)}>Cancel</button>
        <button type="button" className="danger"
          onClick={() => answer(true)}>{action}</button>
      </div>
    </dialog>
  );
}

export function Feedback() {
  const shown = useStore(messages);
  const asked = useStore(question);
  return (
    <>
      <div className="toasts" role="status">
        {shown.map((m) => <Message key={m.id} {...m} />)}
      </div>
      {asked && <Question {...asked} />}
    </>
  );
}
