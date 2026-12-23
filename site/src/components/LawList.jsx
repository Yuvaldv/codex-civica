import React, {useEffect, useState} from 'react';
import Link from '@docusaurus/Link';
import {useLocation} from '@docusaurus/router';
import {countryForPath, isRegulation} from '../countryConfig';
import {LawBadge} from './ForceStatus';
import {GROUPINGS, REGULATION_GROUPINGS, groupLaws, lawPath, loadLaws, loadRegulations} from '../lawIndex';

// The sidebar. Its lists are loaded once and shared, instead of being repeated in every page.
export default function LawList({onNavigate}) {
  const {pathname} = useLocation();
  const country = countryForPath(pathname);
  const [laws, setLaws] = useState([]);
  const [regulations, setRegulations] = useState([]);
  useEffect(() => {
    loadLaws().then(setLaws);
    if (country?.regulations) loadRegulations().then(setRegulations);
  }, [country]);
  if (!country) return null;

  const onRegulation = isRegulation(pathname, country);
  const current = pathname.split('/').pop();
  const own = laws.filter(l => l.country === country.key);
  const link = (to, text) => <Link to={to} className="menu__link" onClick={onNavigate}>{text}</Link>;

  if (!country.regulations) {
    return (
      <li className="law-list">
        {link(country.pathPrefix.slice(0, -1), country.indexLabel)}
        <Groups laws={own} current={current} onNavigate={onNavigate} />
      </li>
    );
  }
  return (
    <li className="law-list">
      <Section title="חוקים" laws={own} open={!onRegulation} groupings={GROUPINGS[country.key]} store="law-group"
        current={onRegulation ? null : current} onNavigate={onNavigate}>
        {link('/laws/israel', 'כל החוקים ומדריך קריאה')}
        {link('/upcoming', 'מה צפוי להיכנס לתוקף')}
      </Section>
      <Section title="תקנות" laws={regulations} open={onRegulation} groupings={REGULATION_GROUPINGS} store="regulation-group"
        current={onRegulation ? current : null} onNavigate={onNavigate}>
        {link('/regulations/israel', 'על אוסף התקנות')}
      </Section>
    </li>
  );
}

function Section({title, laws, open, groupings, store, current, onNavigate, children}) {
  const [by, setBy] = useState(Object.keys(groupings)[0]);
  useEffect(() => {
    try {
      const saved = localStorage.getItem(store);
      if (saved in groupings) setBy(saved);
    } catch {}
  }, [store, groupings]);

  const choose = value => {
    setBy(value);
    try { localStorage.setItem(store, value); } catch {}
  };

  return (
    // One shared name: opening a section closes the other.
    <details className="law-list__section" name="law-list" open={open}>
      <summary>{title} {laws.length > 0 && <small>{laws.length.toLocaleString('he-IL')}</small>}</summary>
      {children}
      <label className="law-list__by">
        סידור לפי{' '}
        <select aria-label={`סידור ה${title} לפי`} value={by} onChange={e => choose(e.target.value)}>
          {Object.entries(groupings).map(([key, label]) => <option key={key} value={key}>{label}</option>)}
        </select>
      </label>
      <Groups laws={laws} by={by} current={current} onNavigate={onNavigate} />
    </details>
  );
}

function Groups({laws, by, current, onNavigate}) {
  const groups = groupLaws(laws, by);
  return groups.map(([label, list]) => (
    <details key={by + label} open={groups.length === 1 || list.some(l => l.id === current)}>
      <summary>{label} <small>{list.length}</small></summary>
      <ul className="menu__list">
        {list.map(law => (
          <li key={law.id} className="menu__list-item">
            <Link
              to={lawPath(law)}
              className={`menu__link${law.id === current ? ' menu__link--active' : ''}`}
              aria-current={law.id === current ? 'page' : undefined}
              onClick={onNavigate}>
              <span>{law.name} <LawBadge law={law} /></span>
            </Link>
          </li>
        ))}
      </ul>
    </details>
  ));
}
