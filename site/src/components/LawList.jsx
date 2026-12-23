import React, {useEffect, useState} from 'react';
import Link from '@docusaurus/Link';
import {useLocation} from '@docusaurus/router';
import {countryForPath, isRegulation} from '../countryConfig';
import {LawBadge} from './ForceStatus';
import {GROUPINGS, groupLaws, lawPath, loadLaws} from '../lawIndex';

const STORE = 'law-group';

// The sidebar list. It is loaded once and shared, instead of being repeated in every page.
export default function LawList({onNavigate}) {
  const {pathname} = useLocation();
  const country = countryForPath(pathname);
  const groupings = GROUPINGS[country?.key] ?? {};
  const [laws, setLaws] = useState([]);
  const [by, setBy] = useState(Object.keys(groupings)[0]);

  useEffect(() => {
    loadLaws().then(setLaws);
    setBy(Object.keys(groupings)[0]);
    try {
      const saved = localStorage.getItem(STORE);
      if (saved in groupings) setBy(saved);
    } catch {}
  }, [country?.key]);

  const choose = value => {
    setBy(value);
    try { localStorage.setItem(STORE, value); } catch {}
  };
  const onRegulation = isRegulation(pathname, country);
  const current = onRegulation ? null : pathname.split('/').pop();
  const own = laws.filter(l => l.country === country?.key);
  const groups = groupLaws(own, by);

  return (
    <li className="law-list">
      {country?.key === 'israel' && (
        <>
          {onRegulation
            ? <Link to="/laws/israel" className="menu__link" onClick={onNavigate}>כל החוקים ומדריך קריאה</Link>
            : <Link to="/regulations/israel" className="menu__link" onClick={onNavigate}>תקנות, צווים וכללים</Link>}
          <Link to="/upcoming" className="menu__link" onClick={onNavigate}>מה צפוי להיכנס לתוקף</Link>
        </>
      )}
      {Object.keys(groupings).length > 1 && (
        <div className="law-list__title">
          <strong>חוקים {own.length > 0 && <small>{own.length.toLocaleString('he-IL')}</small>}</strong>
          <select aria-label="סידור החוקים" value={by} onChange={e => choose(e.target.value)}>
            {Object.entries(groupings).map(([key, label]) => <option key={key} value={key}>לפי {label}</option>)}
          </select>
        </div>
      )}
      {groups.map(([label, list]) => (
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
      ))}
    </li>
  );
}
