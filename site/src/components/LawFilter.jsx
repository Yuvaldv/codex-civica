import React, {useDeferredValue, useEffect, useId, useMemo, useState} from 'react';
import Link from '@docusaurus/Link';
import {useLocation} from '@docusaurus/router';
import {say, wordsFor} from '../words';
import {LawBadge} from './ForceStatus';
import {findByName, lawPath, loadForFilter, matchText} from '../lawIndex';
import styles from './lawFilter.module.css';

const PAGE = 50;
// Most fields hold one value; the laws a regulation was made under may be several.
const valuesOf = (law, key) => [law[key] ?? []].flat().filter(Boolean).map(String);

// `chosen` has the typed words as q, and a value or '' for each field.
const matches = (law, chosen, except) =>
  Object.keys(chosen).every(key => key === 'q' || key === except || !chosen[key] || valuesOf(law, key).includes(chosen[key]));

// The choices of one filter, given the others, with how many laws each leaves.
function choices(laws, chosen, key, lang) {
  const counts = new Map();
  for (const law of laws) {
    if (matches(law, chosen, key)) for (const value of valuesOf(law, key)) counts.set(value, (counts.get(value) ?? 0) + 1);
  }
  return [...counts].sort(([a], [b]) => (key === 'year' ? b - a : a.localeCompare(b, lang)));
}

const best = (counts, query) => counts
  .map(([value, n]) => ({value, n, score: matchText(value, query)}))
  .filter(m => m.score)
  .sort((a, b) => b.score - a.score || b.n - a.n);

// A field that suggests while typing. Only a value from the list can be chosen.
function Field({label, example, missing, value, counts, onChoose}) {
  const [text, setText] = useState(value);
  const [open, setOpen] = useState(false);
  const [active, setActive] = useState(0);
  const listId = useId();
  useEffect(() => setText(value), [value]);

  const shown = open && text.trim() !== '' && text !== value;
  const options = useMemo(() => (shown ? best(counts, text).slice(0, 8) : []), [shown, counts, text]);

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

// A collection, narrowed by words and fields. The choice is kept in the address, so it can be shared.
// The country file describes it:
//   one, many the name of what is listed: חוק אחד, חוקים
//   filter    fields    {key: label}, each a list to choose from
//             suggest   {key, example, missing}: a field with too many values for a list, which suggests while typing
//             details   the fields shown beside each name
//   children  shown in place of the results as long as nothing is chosen
export default function LawFilter({country, name, children}) {
  const {one, many, filter: {fields, suggest, example, details}} = country.collections[name];
  const {list: terms} = wordsFor(country);
  const empty = useMemo(() => Object.fromEntries(['q', ...Object.keys(fields)].map(key => [key, ''])), [fields]);
  const [laws, setLaws] = useState(null);
  const [chosen, setChosen] = useState(empty);
  const [shown, setShown] = useState(PAGE);
  const location = useLocation();
  const query = useDeferredValue(chosen.q);

  useEffect(() => { loadForFilter(country.key, name).then(setLaws); }, [country, name]);
  // On arrival, and when a link leads here again with another choice.
  useEffect(() => {
    const params = new URLSearchParams(window.location.search);
    setChosen(Object.fromEntries(Object.keys(empty).map(key => [key, params.get(key) ?? ''])));
    setShown(PAGE);
  }, [location.key, empty]);

  const choose = (key, value) => {
    const next = {...chosen, [key]: value};
    setChosen(next);
    setShown(PAGE);
    const params = new URLSearchParams(Object.entries(next).filter(([, v]) => v));
    window.history.replaceState(window.history.state, '', window.location.pathname + (params.size ? `?${params}` : ''));
  };

  const options = useMemo(
    () => Object.fromEntries(Object.keys(fields).map(key => [key, choices(laws ?? [], chosen, key, country.lang)])),
    [laws, chosen, fields, country],
  );
  const found = useMemo(() => {
    const kept = (laws ?? []).filter(law => matches(law, chosen));
    return query.trim() ? findByName(kept, query) : kept;
  }, [laws, chosen, query]);

  const idle = children && !Object.values(chosen).some(Boolean);

  return (
    <section aria-label={say(terms.searchIn, {many})}>
      <div className={styles.filters}>
        <label className={styles.name}>
          {terms.wordsOf}
          <input type="search" value={chosen.q} onChange={e => choose('q', e.target.value)} placeholder={example} />
        </label>
        {suggest && (
          <Field label={fields[suggest.key]} example={suggest.example} missing={suggest.missing}
            value={chosen[suggest.key]} counts={options[suggest.key]} onChoose={value => choose(suggest.key, value)} />
        )}
        {Object.entries(fields).filter(([key]) => key !== suggest?.key).map(([key, label]) => (
          <label key={key}>
            {label}
            <select value={chosen[key]} onChange={e => choose(key, e.target.value)}>
              <option value="">{terms.all}</option>
              {chosen[key] && !options[key].some(([v]) => v === chosen[key]) && <option>{chosen[key]}</option>}
              {options[key].map(([value, count]) => <option key={value} value={value}>{value} ({count})</option>)}
            </select>
          </label>
        ))}
      </div>
      {idle ? children : (
        <>
          <p className={styles.count} aria-live="polite">
            {laws ? <strong>{found.length === 1 ? one : `${found.length.toLocaleString(country.locale.replace('_', '-'))} ${many}`}</strong> : terms.loading}
            {Object.values(chosen).some(Boolean) && (
              <button type="button" className={styles.clear} onClick={() => {
                setChosen(empty);
                setShown(PAGE);
                window.history.replaceState(window.history.state, '', window.location.pathname);
              }}>{terms.clear}</button>
            )}
          </p>
          <ul className={styles.list}>
            {found.slice(0, shown).map(law => (
              <li key={law.id}>
                <Link to={lawPath(law)}>{law.name}</Link> <LawBadge law={law} />
                <small>{details.flatMap(key => law[key]).filter(Boolean).join(' · ')}</small>
              </li>
            ))}
          </ul>
          {found.length > shown && (
            <button type="button" className="button button--secondary" onClick={() => setShown(n => n + PAGE)}>{say(terms.more, {many})}</button>
          )}
        </>
      )}
    </section>
  );
}
