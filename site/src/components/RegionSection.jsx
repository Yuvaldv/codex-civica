import React, {useEffect, useState} from 'react';
import Link from '@docusaurus/Link';
import {groupLaws, loadCollection} from '../lawIndex';
import {say} from '../words';
import {Group} from './LawList';

const LONG = 40; // a longer list is divided by year

const load = (country, names) => Promise.all(names.map(async name => [name, await loadCollection(country.key, name)])).then(Object.fromEntries);

/**
 * The regions of a country (`regions` in its file) as one section of the menu: region, kind of text, year, text.
 * The regions whose law is here come first; of the others there is only the page that says where their law stands.
 */
export default function RegionSection({country, place, current, onNavigate}) {
  const {title, pages, all, about, prefix, full, parts, filter, elsewhere} = country.regions;
  const open = place === pages || place in parts;
  const [opened, setOpened] = useState(open);
  const [states, setStates] = useState([]);
  const [own, setOwn] = useState(null); // the region of the page being read
  useEffect(() => { if (opened || open) loadCollection(country.key, pages).then(setStates); }, [country, pages, opened, open]);
  useEffect(() => {
    let live = true;
    setOwn(null);
    if (place in parts && current) loadCollection(country.key, place).then(laws => live && setOwn(laws.find(({id}) => id === current)?.state ?? null));
    return () => { live = false; };
  }, [country, place, parts, current]);

  const regions = states.map(state => ({...state, name: state.name.replace(prefix, '')}));
  const page = ({id, path}, text) => (
    <Link to={path} className={`menu__link${place === pages && id === current ? ' menu__link--active' : ''}`}
      aria-current={place === pages && id === current ? 'page' : undefined} onClick={onNavigate}>{text}</Link>
  );
  return (
    <details className="law-list__section" name="law-list" open={open} onToggle={e => {
      if (e.target === e.currentTarget && e.currentTarget.open) setOpened(true);
    }}>
      <summary>{title}</summary>
      <Link to={`/${country.collections[pages].path}`} className="menu__link" onClick={onNavigate}>{all}</Link>
      {regions.filter(({name}) => full.includes(name)).map(region => (
        <RegionTexts key={region.id} region={region.name} {...{country, parts, filter, place, current, onNavigate}}
          open={region.name === own || (place === pages && region.id === current)}>
          {page(region, say(about, {name: region.name}))}
        </RegionTexts>
      ))}
      {regions.length > full.length && <p className="law-list__by">{elsewhere}</p>}
      {regions.filter(({name}) => !full.includes(name)).map(region => <React.Fragment key={region.id}>{page(region, region.name)}</React.Fragment>)}
    </details>
  );
}

function RegionTexts({country, region, parts, filter, place, current, open, onNavigate, children}) {
  const [lists, setLists] = useState(null);
  const [opened, setOpened] = useState(open);
  useEffect(() => { if (opened || open) load(country, Object.keys(parts)).then(setLists); }, [country, parts, opened, open]);
  return (
    <details open={open} onToggle={e => { if (e.target === e.currentTarget && e.currentTarget.open) setOpened(true); }}>
      <summary>{region}</summary>
      {lists && Object.entries(parts).map(([name, label]) => {
        const laws = lists[name].filter(({state}) => state === region);
        const here = name === place && laws.some(({id}) => id === current);
        return laws.length > 0 && (
          <Kind key={name} country={country} label={label} count={laws.length} open={here}>
            <Link to={`/${country.collections[name].path}?state=${encodeURIComponent(region)}`} className="menu__link" onClick={onNavigate}>{filter}</Link>
            {groupLaws(laws, laws.length > LONG ? 'year' : 'state', country).map(([group, list], i, {length}) => (
              <Group key={group} label={group} laws={list} current={here ? current : null} bare={length === 1}
                open={length === 1 || (here && list.some(({id}) => id === current))} onNavigate={onNavigate} />
            ))}
          </Kind>
        );
      })}
      {children}
    </details>
  );
}

function Kind({country, label, count, open, children}) {
  const [opened, setOpened] = useState(open);
  return (
    <details open={open} onToggle={e => { if (e.target === e.currentTarget && e.currentTarget.open) setOpened(true); }}>
      <summary>{label} <small>{count.toLocaleString(country.lang)}</small></summary>
      {(opened || open) && children}
    </details>
  );
}
