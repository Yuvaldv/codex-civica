import React, {useDeferredValue, useEffect, useId, useMemo, useState} from 'react';
import Link from '@docusaurus/Link';
import {useLocation} from '@docusaurus/router';
import {LawBadge} from './ForceStatus';
import {findByName, lawPath, loadMunicipal, matchText, subjectText} from '../lawIndex';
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

// A field that suggests while typing. Only a value from the list can be chosen.
function Field({label, example, missing, value, counts, textOf, onChoose}) {
  const [text, setText] = useState(value);
  const [open, setOpen] = useState(false);
  const [active, setActive] = useState(0);
  const listId = useId();
  useEffect(() => setText(value), [value]);

  const shown = open && text.trim() !== '' && text !== value;
  const options = useMemo(() => (shown ? best(counts, text, textOf).slice(0, 8) : []), [shown, counts, text, textOf]);

  const take = option => {
    setOpen(false);
    setText(option.value);
    onChoose(option.value);
  };
  const onKeyDown = e => {
    if (!shown) return;
    if (e.key === 'Escape') setOpen(false);
    if (e.key === 'Enter' && options[active]) {
      e.preventDefault();
      take(options[active]);
    }
    const step = {ArrowDown: 1, ArrowUp: -1}[e.key];
    if (!step || !options.length) return;
    e.preventDefault();
    setActive(a => Math.max(0, Math.min(options.length - 1, a + step)));
  };

  return (
    <div className={styles.finder}>
      <label htmlFor={`${listId}-input`}>{label}</label>
      <input
        id={`${listId}-input`}
        type="search"
        role="combobox"
        aria-autocomplete="list"
        aria-expanded={shown}
        aria-controls={listId}
        aria-activedescendant={options.length ? `${listId}-${active}` : undefined}
        autoComplete="off"
        placeholder={example}
        value={text}
        onChange={e => {
          setText(e.target.value);
          setOpen(true);
          setActive(0);
          if (!e.target.value && value) onChoose('');
        }}
        onFocus={e => e.target.select()}
        onBlur={() => { setOpen(false); setText(value); }}
        onKeyDown={onKeyDown}
      />
      {shown && (
        <div id={listId} role="listbox" aria-label={label} className={styles.suggestions}>
          {options.map((option, i) => (
            <div key={option.value} id={`${listId}-${i}`} role="option" aria-selected={i === active}
              className={styles.option} onMouseDown={e => e.preventDefault()} onClick={() => take(option)}>
              {option.value} <small>({option.n})</small>
            </div>
          ))}
          {!options.length && <div className={styles.kind}>{missing}</div>}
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
    if (next.q || next.authorityType || next.district || next.from || next.to) setMore(true);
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
  // Each field offers only what the other choices leave.
  const offered = key => count((laws ?? []).filter(law => matches(law, {...chosen, [key]: ''})), key);
  const offeredTowns = useMemo(() => offered('authority'), [laws, chosen]);
  const offeredSubjects = useMemo(() => offered('category'), [laws, chosen]);
  const common = useMemo(() => {
    const left = new Set(kept.map(law => law.category));
    return COMMON.filter(category => left.has(category));
  }, [kept]);

  const tags = Object.entries({
    q: chosen.q.trim() && `״${chosen.q.trim()}״`, authorityType: chosen.authorityType,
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
        <div className={styles.fields}>
          <Field label="רשות" example="למשל: חיפה" missing="לא נמצאה רשות מתאימה"
            value={chosen.authority} counts={offeredTowns} onChoose={authority => change({authority})} />
          <Field label="נושא" example="למשל: חניה" missing="לא נמצא נושא מתאים" textOf={subjectText}
            value={chosen.category} counts={offeredSubjects} onChoose={category => change({category})} />
        </div>
        {tags.length > 0 && (
          <div className={styles.tags}>
            {tags.map(([key, label]) => (
              <button key={key} type="button" className={styles.tag} aria-label={`הסרת הסינון: ${label}`}
                onClick={() => change({[key]: ''})}>{label} <span aria-hidden="true">✕</span></button>
            ))}
          </div>
        )}
        {!chosen.category && common.length > 0 && (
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
            <label>
              מילים מהשם
              <input type="search" value={chosen.q} onChange={e => change({q: e.target.value})} />
            </label>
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
                <button type="button" aria-pressed={chosen.authority === authority} onClick={() => change({authority})}>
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
