import React, {useEffect, useId, useState} from 'react';
import Link from '@docusaurus/Link';
import useBaseUrl from '@docusaurus/useBaseUrl';
import {useHistory} from '@docusaurus/router';
import {READY, useCountry} from '../countryConfig';
import {findByName, lawPath, loadCollection} from '../lawIndex';
import {say, wordsFor} from '../words';
import styles from './search.module.css';

// Suggests laws by name while typing; Enter searches inside the laws as well. On the pages of a country it
// looks there; elsewhere, in all the published ones.
export default function SearchBox({country = undefined, initial = '', className = '', autoFocus = false}) {
  const [query, setQuery] = useState(initial);
  const [lists, setLists] = useState([]);
  const [open, setOpen] = useState(false);
  const [active, setActive] = useState(-1);
  const history = useHistory();
  const here = useCountry();
  const base = useBaseUrl('/');
  const listId = useId();
  const own = country ?? here;
  const {search: words} = wordsFor(own);

  useEffect(() => setQuery(initial), [initial]);

  const matches = open ? lists.flatMap(list => findByName(list, query)).slice(0, 8) : [];
  const shown = open && query.trim() !== '';

  const load = () => Promise.all((own?.ready ? [own] : READY)
    .flatMap(({key, collections}) => Object.keys(collections).map(name => loadCollection(key, name)))).then(setLists);

  const go = path => {
    setOpen(false);
    setActive(-1);
    if (/^https:/.test(path)) window.open(path, '_blank', 'noopener');
    else history.push(base + path.replace(/^\//, ''));
  };
  const submit = e => {
    e.preventDefault();
    if (active >= 0 && matches[active]) go(lawPath(matches[active]));
    else if (query.trim()) {
      // From a page of no country, the text is searched in the country where a name fits best.
      const where = READY.length < 2 ? null : own?.ready ? own.key : matches[0]?.country;
      go(`/search?q=${encodeURIComponent(query.trim())}${where ? `&country=${where}` : ''}`);
    }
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
      dir={own?.dir ?? 'ltr'}
      className={`${styles.box} ${className}`}
      onSubmit={submit}
      onBlur={e => e.currentTarget.contains(e.relatedTarget) || setOpen(false)}>
      <input
        type="search"
        role="combobox"
        aria-label={words.box}
        aria-expanded={shown}
        aria-controls={listId}
        aria-activedescendant={active >= 0 ? `${listId}-${active}` : undefined}
        placeholder={words.box}
        autoComplete="off"
        autoFocus={autoFocus}
        className={styles.input}
        value={query}
        onFocus={() => { load(); setOpen(true); }}
        onChange={e => { setQuery(e.target.value); setOpen(true); setActive(-1); }}
        onKeyDown={onKeyDown}
      />
      {shown && (
        <div className={styles.suggestions}>
          <ul id={listId} role="listbox" aria-label={words.suggestions}>
            {matches.map((law, i) => (
              <li key={lawPath(law)} id={`${listId}-${i}`} role="option" aria-selected={i === active}>
                <Link to={lawPath(law)} dir="auto" tabIndex={-1} onClick={() => setOpen(false)}>{law.name}</Link>
              </li>
            ))}
          </ul>
          <button type="submit">{say(words.inside, {query: query.trim()})}</button>
        </div>
      )}
    </form>
  );
}
