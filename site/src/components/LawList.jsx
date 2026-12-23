import React, {useEffect, useMemo, useState} from 'react';
import Link from '@docusaurus/Link';
import {useLocation} from '@docusaurus/router';
import {collectionOf, countryForPath} from '../countryConfig';
import {LawBadge} from './ForceStatus';
import {
  EXTENSION_ORDER_GROUPINGS, GROUPINGS, MUNICIPAL_GROUPINGS, REGULATION_GROUPINGS, TREATY_GROUPINGS, groupLaws, lawPath, loadExtensionOrders, loadLaws, loadMunicipal, loadRegulations, loadTreaties, matchText,
} from '../lawIndex';

// The sidebar. Its lists are loaded once and shared, instead of being repeated in every page.
export default function LawList({onNavigate}) {
  const {pathname} = useLocation();
  const country = countryForPath(pathname);
  if (!country) return null;

  const collection = collectionOf(pathname, country);
  const current = pathname.split('/').pop();
  const own = laws => laws.filter(l => l.country === country.key);
  const link = (to, text) => <Link to={to} className="menu__link" onClick={onNavigate}>{text}</Link>;

  if (!country.regulations) {
    return (
      <li className="law-list">
        {link(country.pathPrefix.slice(0, -1), country.indexLabel)}
        <Loaded load={loadLaws} keep={own}>{laws => <Groups laws={laws} current={current} onNavigate={onNavigate} />}</Loaded>
      </li>
    );
  }
  const section = name => ({open: collection === name, current: collection === name ? current : null, onNavigate});
  return (
    <li className="law-list">
      <Section title="חוקים" load={loadLaws} keep={own} groupings={GROUPINGS[country.key]} store="law-group" {...section('laws')}>
        {link('/laws/israel', 'כל החוקים ומדריך קריאה')}
        {link('/regulations/israel/316500', 'תקנון הכנסת')}
        {link('/upcoming', 'מה צפוי להיכנס לתוקף')}
      </Section>
      <Section title="תקנות" load={loadRegulations} groupings={REGULATION_GROUPINGS} store="regulation-group" {...section('regulations')}>
        {link('/regulations/israel', 'על אוסף התקנות')}
      </Section>
      <Section title="צווי הרחבה" load={loadExtensionOrders} groupings={EXTENSION_ORDER_GROUPINGS} store="extension-order-group" {...section('extension-orders')}>
        {link('/extension-orders/israel', 'חיפוש וסינון צווי הרחבה')}
      </Section>
      <Section title="אמנות בינלאומיות" load={loadTreaties} groupings={TREATY_GROUPINGS} store="treaty-group" find={{party: 'מצא מדינה או ארגון', category: 'מצא נושא'}} {...section('treaties')}>
        {link('/treaties/israel', 'חיפוש וסינון אמנות')}
      </Section>
      <Section title="מוניציפלי" load={loadMunicipal} groupings={MUNICIPAL_GROUPINGS} store="municipal-group" find={{authority: 'מצא רשות', category: 'מצא נושא'}} {...section('municipal')}>
        {link('/municipal/israel', 'חיפוש וסינון חוקי עזר')}
      </Section>
    </li>
  );
}

const all = laws => laws;

function Loaded({load, keep = all, children}) {
  const [laws, setLaws] = useState([]);
  useEffect(() => { load().then(setLaws); }, [load]);
  return children(keep(laws));
}

// The list is loaded, and its groups are drawn, only once the section is open.
function Section({title, load, keep, open, groupings, store, find, current, onNavigate, children}) {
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
      {children}
      <label className="law-list__by">
        סידור לפי{' '}
        <select aria-label={`סידור ה${title} לפי`} value={by} onChange={e => choose(e.target.value)}>
          {Object.entries(groupings).map(([key, label]) => <option key={key} value={key}>{label}</option>)}
        </select>
      </label>
      {find?.[by] && (
        <input type="search" className="law-list__find" aria-label={find[by]} placeholder={find[by]}
          value={query} onChange={e => setQuery(e.target.value)} />
      )}
      {(opened || open) && (
        <Loaded load={load} keep={keep}>
          {laws => <Groups laws={laws} by={by} query={query} current={current} onNavigate={onNavigate} />}
        </Loaded>
      )}
    </details>
  );
}

function Groups({laws, by, query, current, onNavigate}) {
  const every = useMemo(() => groupLaws(laws, by), [laws, by]);
  const groups = query?.trim() ? every.filter(([label]) => matchText(label, query)) : every;
  if (laws.length && !groups.length) return <p className="law-list__by">לא נמצא</p>;
  return groups.map(([label, list]) => (
    <Group key={by + label} label={label} laws={list} current={current} onNavigate={onNavigate}
      open={groups.length === 1 || list.some(l => l.id === current)} />
  ));
}

function Group({label, laws, open, current, onNavigate}) {
  const [opened, setOpened] = useState(open);
  return (
    <details open={open} onToggle={e => e.currentTarget.open && setOpened(true)}>
      <summary>{label} <small>{laws.length}</small></summary>
      {(opened || open) && (
        <ul className="menu__list">
          {laws.map(law => (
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
      )}
    </details>
  );
}
