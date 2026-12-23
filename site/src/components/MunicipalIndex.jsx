import React, {useDeferredValue, useEffect, useId, useMemo, useRef, useState} from 'react';
import Link from '@docusaurus/Link';
import useBaseUrl from '@docusaurus/useBaseUrl';
import {useHistory, useLocation} from '@docusaurus/router';
import {LawBadge} from './ForceStatus';
import {findByName, lawPath, loadMunicipal, matchText, subjectText, words} from '../lawIndex';
import styles from './municipal.module.css';

const PAGE = 50;
const EMPTY = {q: '', authority: '', category: '', authorityType: '', district: '', from: '', to: ''};
const COMMON = ['חניה', 'מודעות ושלטים', 'בעלי חיים', 'הוצאת אשפה', 'רוכלים', 'ביוב', 'סלילת רחובות', 'פתיחת בתי עסק וסגירתם'];

const isYear = value => /^\d{4}$/.test(value);
const matches = (law, chosen) =>
  ['authority', 'category', 'authorityType', 'district'].every(key => !chosen[key] || law[key] === chosen[key]) &&
  (!isYear(chosen.from) || law.year >= Number(chosen.from)) &&
  (!isYear(chosen.to) || (law.year && law.year <= Number(chosen.to)));

const byName = ([a], [b]) => a.localeCompare(b, 'he');
function count(laws, key) {
  const counts = new Map();
  for (const law of laws) if (law[key]) counts.set(law[key], (counts.get(law[key]) ?? 0) + 1);
  return [...counts].sort(byName);
}

const best = (counts, query, textOf = value => value) => counts
  .map(([value, n]) => ({value, n, score: matchText(textOf(value), query)}))
  .filter(m => m.score)
  .sort((a, b) => b.score - a.score || b.n - a.n);

// What the typed words may mean: a town, a subject, both ("חיפה חניה"), or the name of a bylaw.
function suggest(laws, chosen, query) {
  const typed = words(query);
  if (!typed.length) return [];
  const towns = chosen.authority ? [] : count(laws, 'authority');
  const subjects = chosen.category ? [] : count(laws, 'category');

  const both = new Map();
  for (let i = 1; i < typed.length && towns.length && subjects.length; i++) {
    const [start, end] = [typed.slice(0, i).join(' '), typed.slice(i).join(' ')];
    for (const [town, subject] of [[start, end], [end, start]]) {
      for (const {value: authority} of best(towns, town).slice(0, 3)) {
        for (const {value: category} of best(subjects, subject, subjectText).slice(0, 3)) {
          const n = laws.filter(law => law.authority === authority && law.category === category).length;
          if (n) both.set(`${authority} · ${category}`, {pick: {authority, category}, label: `${authority} · ${category}`, n});
        }
      }
    }
  }
  return [
    ['רשות ונושא', [...both.values()].slice(0, 4)],
    ['רשויות', best(towns, query).slice(0, 5).map(({value, n}) => ({pick: {authority: value}, label: value, n}))],
    ['נושאים', best(subjects, query, subjectText).slice(0, 4).map(({value, n}) => ({pick: {category: value}, label: value, n}))],
    ['חוקי עזר', findByName(laws, query).slice(0, 4).map(law => ({law, label: law.name}))],
  ].filter(([, options]) => options.length);
}

function Finder({laws, chosen, change}) {
  const [open, setOpen] = useState(false);
  const [active, setActive] = useState(-1);
  const input = useRef(null);
  const history = useHistory();
  const base = useBaseUrl('/');
  const listId = useId();
  const query = useDeferredValue(chosen.q);
  const groups = useMemo(() => (open ? suggest(laws, chosen, query) : []), [laws, chosen, query, open]);
  const options = groups.flatMap(([, list]) => list);

  const take = option => {
    setOpen(false);
    setActive(-1);
    if (option.law) history.push(base + lawPath(option.law).slice(1));
    else change({...option.pick, q: ''});
    input.current?.focus();
  };
  const onKeyDown = e => {
    if (e.key === 'Escape') setOpen(false);
    if (e.key === 'Enter') {
      e.preventDefault();
      if (options[active]) take(options[active]);
      else setOpen(false); // the words themselves already narrow the list below
    }
    if (e.key === 'Backspace' && !chosen.q) {
      const last = ['category', 'authority'].find(key => chosen[key]);
      if (last) change({[last]: ''});
    }
    const step = {ArrowDown: 1, ArrowUp: -1}[e.key];
    if (!step || !options.length) return;
    e.preventDefault();
    setActive(a => Math.max(-1, Math.min(options.length - 1, a + step)));
  };
  useEffect(() => {
    if (active >= 0) document.getElementById(`${listId}-${active}`)?.scrollIntoView({block: 'nearest'});
  }, [active, listId]);

  let at = -1;
  return (
    <div className={styles.finder}>
      <label htmlFor={`${listId}-input`}>חיפוש לפי רשות, נושא או שם</label>
      <input
        id={`${listId}-input`}
        ref={input}
        type="search"
        role="combobox"
        aria-autocomplete="list"
        aria-expanded={groups.length > 0}
        aria-controls={listId}
        aria-activedescendant={active >= 0 ? `${listId}-${active}` : undefined}
        autoComplete="off"
        placeholder={chosen.authority ? 'למשל: חניה' : chosen.category ? 'למשל: חיפה' : 'למשל: חיפה חניה'}
        value={chosen.q}
        onChange={e => { change({q: e.target.value}); setOpen(true); setActive(-1); }}
        onFocus={() => setOpen(true)}
        onBlur={() => setOpen(false)}
        onKeyDown={onKeyDown}
      />
      {groups.length > 0 && (
        <div id={listId} role="listbox" aria-label="הצעות" className={styles.suggestions}>
          {groups.map(([title, list]) => (
            <div key={title} role="group" aria-label={title}>
              <div className={styles.kind} aria-hidden="true">{title}</div>
              {list.map(option => {
                const i = ++at;
                return (
                  <div key={option.law?.id ?? option.label} id={`${listId}-${i}`} role="option" aria-selected={i === active}
                    className={styles.option} onMouseDown={e => e.preventDefault()} onClick={() => take(option)}>
                    {option.label}{option.n && <small> ({option.n})</small>}
                  </div>
                );
              })}
            </div>
          ))}
        </div>
      )}
    </div>
  );
}

// All bylaws, narrowed by town, subject, year… The choice is kept in the address, so it can be shared.
export default function MunicipalIndex() {
  const [laws, setLaws] = useState(null);
  const [chosen, setChosen] = useState(EMPTY);
  const [shown, setShown] = useState(PAGE);
  const [more, setMore] = useState(false);
  const location = useLocation();
  const query = useDeferredValue(chosen.q);

  useEffect(() => { loadMunicipal().then(setLaws); }, []);
  // On arrival, and when a link leads here again with another choice.
  useEffect(() => {
    const params = new URLSearchParams(window.location.search);
    const next = Object.fromEntries(Object.keys(EMPTY).map(key => [key, params.get(key) ?? '']));
    setChosen(next);
    setShown(PAGE);
    if (next.authorityType || next.district || next.from || next.to) setMore(true);
  }, [location.key]);

  const change = part => {
    const next = {...chosen, ...part};
    setChosen(next);
    setShown(PAGE);
    const params = new URLSearchParams(Object.entries(next).filter(([, v]) => v)).toString();
    window.history.replaceState(window.history.state, '', window.location.pathname + (params && `?${params}`));
  };

  const kept = useMemo(() => (laws ?? []).filter(law => matches(law, chosen)), [laws, chosen]);
  const found = useMemo(() => (query.trim() ? findByName(kept, query) : kept), [kept, query]);
  const towns = useMemo(() => count(laws ?? [], 'authority'), [laws]);
  const common = useMemo(() => {
    const left = new Set(kept.map(law => law.category));
    return COMMON.filter(category => left.has(category));
  }, [kept]);

  const tags = Object.entries({
    authority: chosen.authority, category: chosen.category, authorityType: chosen.authorityType,
    district: chosen.district && `מחוז ${chosen.district}`,
    from: isYear(chosen.from) && `משנת ${chosen.from}`, to: isYear(chosen.to) && `עד ${chosen.to}`,
  }).filter(([, label]) => label);
  const select = (key, label) => (
    <label>
      {label}
      <select value={chosen[key]} onChange={e => change({[key]: e.target.value})}>
        <option value="">הכול</option>
        {count(laws ?? [], key).map(([value]) => <option key={value}>{value}</option>)}
      </select>
    </label>
  );
  const year = (key, label, example) => (
    <label>
      {label}
      <input type="text" inputMode="numeric" maxLength={4} placeholder={example} value={chosen[key]}
        onChange={e => change({[key]: e.target.value.replace(/\D/g, '')})} />
    </label>
  );

  return (
    <section aria-label="חיפוש חוקי עזר">
      <div className={styles.filters}>
        <Finder laws={kept} chosen={chosen} change={change} />
        {tags.length > 0 && (
          <div className={styles.tags}>
            {tags.map(([key, label]) => (
              <button key={key} type="button" className={styles.tag} aria-label={`הסרת הסינון: ${label}`}
                onClick={() => change({[key]: ''})}>{label} <span aria-hidden="true">✕</span></button>
            ))}
          </div>
        )}
        {!chosen.category && !chosen.q && common.length > 0 && (
          <div className={styles.tags} role="group" aria-label="נושאים נפוצים">
            <span>נושאים נפוצים:</span>
            {common.map(category => (
              <button key={category} type="button" className={styles.topic} onClick={() => change({category})}>{category}</button>
            ))}
          </div>
        )}
        <details open={more} onToggle={e => setMore(e.currentTarget.open)}>
          <summary>עוד סינון</summary>
          <div className={styles.more}>
            {select('authorityType', 'סוג רשות')}
            {select('district', 'מחוז')}
            {year('from', 'משנה', '1990')}
            {year('to', 'עד שנה', '2025')}
          </div>
        </details>
        <details>
          <summary>כל הרשויות{laws && ` (${towns.length})`}</summary>
          <ul className={styles.towns}>
            {towns.map(([authority, n]) => (
              <li key={authority}>
                <button type="button" aria-pressed={chosen.authority === authority} onClick={() => change({authority, q: ''})}>
                  {authority} <small>{n}</small>
                </button>
              </li>
            ))}
          </ul>
        </details>
      </div>
      <p className={styles.count} aria-live="polite">
        {laws ? <strong>{found.length === 1 ? 'חוק עזר אחד' : `${found.length.toLocaleString('he-IL')} חוקי עזר`}</strong> : 'טוען…'}
        {Object.values(chosen).some(Boolean) && (
          <button type="button" className={styles.clear} onClick={() => change(EMPTY)}>ניקוי הסינון</button>
        )}
      </p>
      <ul className={styles.list}>
        {found.slice(0, shown).map(law => (
          <li key={law.id}>
            <Link to={lawPath(law)}>{law.name}</Link> <LawBadge law={law} />
            <small>{[law.authority, law.category, law.year].filter(Boolean).join(' · ')}</small>
          </li>
        ))}
      </ul>
      {found.length > shown && (
        <button type="button" className="button button--secondary" onClick={() => setShown(n => n + PAGE)}>עוד חוקי עזר</button>
      )}
    </section>
  );
}
