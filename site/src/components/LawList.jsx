import React, {useEffect, useMemo, useState} from 'react';
import Link from '@docusaurus/Link';
import {useLocation} from '@docusaurus/router';
import {placeOf} from '../countryConfig';
import {say, wordsFor} from '../words';
import {LawBadge} from './ForceStatus';
import {groupLaws, loadCollection, matchText} from '../lawIndex';
import RegionSection from './RegionSection';

// The sidebar. Its lists are loaded once and shared, instead of being repeated in every page.
export default function LawList({onNavigate}) {
  const {pathname} = useLocation();
  const place = placeOf(pathname);
  if (!place) return null;

  const current = pathname.split('/').pop();
  return (
    <li className="law-list">
      {/* As at the top of the main menu; see navbar in docusaurus.config.ts. */}
      <Link to="https://justsocial.io" className="menu__link by-justsocial" dir="ltr">by JustSocial</Link>
      {Object.entries(place.country.collections).map(([name, collection]) => {
        const {regions} = place.country; // states and the like: their texts are in one section
        if (regions && name in regions.parts) return null;
        if (name === regions?.pages) return <RegionSection key={name} country={place.country} place={place.name} current={current} onNavigate={onNavigate} />;
        if (collection.soon) { // no texts yet, only the page that says so
          return (
            <details key={name} className="law-list__section" name="law-list" open={name === place.name}>
              <summary>{collection.title}</summary>
              {Object.entries(collection.menu.links).map(([to, text]) => <Link key={to} to={to} className="menu__link" onClick={onNavigate}>{text}</Link>)}
            </details>
          );
        }
        return (
          <Section key={collection.path} country={place.country} name={name} collection={collection} open={name === place.name}
            current={name === place.name ? current : null} onNavigate={onNavigate} />
        );
      })}
    </li>
  );
}

function Loaded({country, name, children}) {
  const [laws, setLaws] = useState([]);
  useEffect(() => { loadCollection(country.key, name).then(setLaws); }, [country, name]);
  return children(laws);
}

// The list is loaded, and its groups are drawn, only once the section is open.
function Section({country, name, collection, open, current, onNavigate}) {
  const {title, type, menu: {by: groupings, find, links}} = collection;
  const {list: words} = wordsFor(country);
  const store = `${type}-group`;
  const [by, setBy] = useState(Object.keys(groupings)[0]);
  const [opened, setOpened] = useState(open);
  const [query, setQuery] = useState('');
  useEffect(() => {
    try {
      const saved = localStorage.getItem(store);
      if (saved in groupings) setBy(saved);
    } catch {}
  }, [store, groupings]);

  const choose = value => {
    setBy(value);
    setQuery('');
    try { localStorage.setItem(store, value); } catch {}
  };

  return (
    // One shared name: opening a section closes the others.
    <details className="law-list__section" name="law-list" open={open} onToggle={e => {
      if (e.target === e.currentTarget && e.currentTarget.open) setOpened(true);
    }}>
      <summary>{title}</summary>
      {Object.entries(links).map(([to, text]) => <Link key={to} to={to} className="menu__link" onClick={onNavigate}>{text}</Link>)}
      <label className="law-list__by">
        {words.sortBy}{' '}
        <select aria-label={say(words.sortListBy, {title})} value={by} onChange={e => choose(e.target.value)}>
          {Object.entries(groupings).map(([key, label]) => <option key={key} value={key}>{label}</option>)}
        </select>
      </label>
      {find?.[by] && (
        <input type="search" className="law-list__find" aria-label={find[by]} placeholder={find[by]}
          value={query} onChange={e => setQuery(e.target.value)} />
      )}
      {(opened || open) && (
        <Loaded country={country} name={name}>
          {laws => <Groups country={country} laws={laws} by={by} query={query} current={current} onNavigate={onNavigate} />}
        </Loaded>
      )}
    </details>
  );
}

function Groups({country, laws, by, query, current, onNavigate}) {
  const every = useMemo(() => groupLaws(laws, by, country), [laws, by, country]);
  const groups = query?.trim() ? every.filter(([label]) => matchText(label, query)) : every;
  if (laws.length && !groups.length) return <p className="law-list__by">{wordsFor(country).list.notFound}</p>;
  return groups.map(([label, list]) => (
    <Group key={by + label} label={label} laws={list} current={current} onNavigate={onNavigate}
      open={groups.length === 1 || list.some(l => l.id === current)} />
  ));
}

/** bare: the list alone, without a line to open it */
export function Group({label, laws, open, current, onNavigate, bare}) {
  const [opened, setOpened] = useState(open);
  const list = (opened || open) && (
    <ul className="menu__list">
      {laws.map(law => (
        <li key={law.id} className="menu__list-item">
          <Link
            to={law.path}
            className={`menu__link${law.id === current ? ' menu__link--active' : ''}`}
            aria-current={law.id === current ? 'page' : undefined}
            onClick={onNavigate}>
            <span>{law.name} <LawBadge law={law} /></span>
          </Link>
        </li>
      ))}
    </ul>
  );
  if (bare) return list;
  return (
    <details open={open} onToggle={e => e.currentTarget.open && setOpened(true)}>
      <summary>{label} <small>{laws.length}</small></summary>
      {list}
    </details>
  );
}
