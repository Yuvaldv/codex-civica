import React, {useEffect, useId, useState} from 'react';
import Link from '@docusaurus/Link';
import useBaseUrl from '@docusaurus/useBaseUrl';
import {useHistory} from '@docusaurus/router';
import {findByName, lawPath, loadExtensionOrders, loadReadyLaws, loadMunicipal, loadRegulations, loadTreaties} from '../lawIndex';
import styles from './search.module.css';

// Suggests laws by name while typing; Enter searches inside the laws as well.
export default function SearchBox({initial = '', className = '', autoFocus = false}) {
  const [query, setQuery] = useState(initial);
  const [laws, setLaws] = useState([]);
  const [regulations, setRegulations] = useState([]);
  const [orders, setOrders] = useState([]);
  const [treaties, setTreaties] = useState([]);
  const [municipal, setMunicipal] = useState([]);
  const [open, setOpen] = useState(false);
  const [active, setActive] = useState(-1);
  const history = useHistory();
  const base = useBaseUrl('/');
  const listId = useId();

  useEffect(() => setQuery(initial), [initial]);

  const matches = open ? [laws, regulations, orders, treaties, municipal].flatMap(list => findByName(list, query)).slice(0, 8) : [];
  const shown = open && query.trim() !== '';

  const go = path => {
    setOpen(false);
    setActive(-1);
    if (/^https:/.test(path)) window.open(path, '_blank', 'noopener');
    else history.push(base + path.replace(/^\//, ''));
  };
  const submit = e => {
    e.preventDefault();
    if (active >= 0 && matches[active]) go(lawPath(matches[active]));
    else if (query.trim()) go(`/search?q=${encodeURIComponent(query.trim())}`);
  };
  const onKeyDown = e => {
    if (e.key === 'Escape') setOpen(false);
    const step = {ArrowDown: 1, ArrowUp: -1}[e.key];
    if (!step || !matches.length) return;
    e.preventDefault();
    setActive(a => Math.max(-1, Math.min(matches.length - 1, a + step)));
  };

  return (
    <form
      role="search"
      dir="rtl"
      className={`${styles.box} ${className}`}
      onSubmit={submit}
      onBlur={e => e.currentTarget.contains(e.relatedTarget) || setOpen(false)}>
      <input
        type="search"
        role="combobox"
        aria-label="חיפוש חוק · Search laws"
        aria-expanded={shown}
        aria-controls={listId}
        aria-activedescendant={active >= 0 ? `${listId}-${active}` : undefined}
        placeholder="חיפוש חוק · Search laws"
        autoComplete="off"
        autoFocus={autoFocus}
        className={styles.input}
        value={query}
        onFocus={() => { loadReadyLaws().then(setLaws); loadRegulations().then(setRegulations); loadExtensionOrders().then(setOrders); loadTreaties().then(setTreaties); loadMunicipal().then(setMunicipal); setOpen(true); }}
        onChange={e => { setQuery(e.target.value); setOpen(true); setActive(-1); }}
        onKeyDown={onKeyDown}
      />
      {shown && (
        <div className={styles.suggestions}>
          <ul id={listId} role="listbox" aria-label="חוקים לפי שם">
            {matches.map((law, i) => (
              <li key={lawPath(law)} id={`${listId}-${i}`} role="option" aria-selected={i === active}>
                <Link to={lawPath(law)} dir="auto" tabIndex={-1} onClick={() => setOpen(false)}>{law.name}</Link>
              </li>
            ))}
          </ul>
          <button type="submit">חיפוש ״{query.trim()}״ בתוך הטקסט</button>
        </div>
      )}
    </form>
  );
}
