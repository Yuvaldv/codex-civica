import React, {useEffect, useMemo, useState} from 'react';
import {useHistory, useLocation} from '@docusaurus/router';
import useDocusaurusContext from '@docusaurus/useDocusaurusContext';
import {placeOf} from '../countryConfig';
import {useLawDate} from '../lawDate';
import {differences, headingsOf, show} from '../oldWording';
import {usePageWords} from '../usePageWords';
import {say} from '../words';
import {dayIn, useChooseDay} from './LawDatePicker';
import styles from './lawDate.module.css';

const loaded = {};
const load = path => (loaded[path] ||= fetch(path).then(answer => {
  if (!answer.ok) throw new Error(String(answer.status));
  return answer.json();
}).catch(error => { delete loaded[path]; throw error; }));

const dayBefore = day => new Date(Date.parse(day) - 864e5).toISOString().slice(0, 10);

/** What an amendment is called, with a link to the official file. */
const By = ({by}) => by.map(({name, in: where, url, what}, i) => (
  <React.Fragment key={i}>
    {i > 0 && ', '}
    {name && (url ? <a href={url} target="_blank" rel="noopener noreferrer">{name}</a> : name)}
    {where && ` (${where})`}
    {what && (name ? ` – ${what}` : what)}
  </React.Fragment>
));

/** Under the top bar, when a day is chosen: shows the law of that day and says so, or says that it cannot. */
export default function LawAtDate() {
  const day = useLawDate();
  const {pathname} = useLocation();
  const {siteConfig: {customFields: {histories}}} = useDocusaurusContext();
  const place = placeOf(pathname);
  const id = pathname.replace(/\/$/, '').split('/').pop();
  if (!day || !place || !/\d/.test(id)) return null;
  const known = ['laws', 'regulations'].includes(place.name) && histories[place.country.key] && !histories[place.country.key].without.includes(id);
  return known ? <Old key={`${id} ${day}`} day={day} file={`/history/${place.country.key}/${id}.json`} /> : <None day={day} />;
}

function Bar({children, plain}) {
  const {lang, dir} = usePageWords();
  return <div className={`law-date-bar ${styles.bar} ${plain ? styles.plain : ''}`} role="status" lang={lang} dir={dir} data-pagefind-ignore>{children}</div>;
}

function None({day}) {
  const {lang, words: {date: words}} = usePageWords();
  const choose = useChooseDay();
  return (
    <Bar plain>
      <span>{say(words.none, {day: dayIn(day, lang)})}</span>
      <button type="button" onClick={() => choose(null)}>{words.back}</button>
    </Bar>
  );
}

function Old({day, file}) {
  const {lang, words: {date: words}} = usePageWords();
  const choose = useChooseDay();
  const history = useHistory();
  const location = useLocation();
  const [data, setData] = useState(null);
  const [failed, setFailed] = useState(false);
  const [open, setOpen] = useState(false);
  const written = dayIn(day, lang);
  const unborn = data && day < data.since;
  const changed = useMemo(() => (data && !unborn ? differences(data, day) : []), [data, day, unborn]);
  const loose = (data?.loose ?? []).filter(one => day < one.until); // listed for the law, found in no section
  const unknown = changed.filter(one => one.then?.unknown).length;

  useEffect(() => { // an address that can be sent to someone; the canonical address stays without the day
    if (new URLSearchParams(location.search).get('date') !== day) history.replace({...location, search: `?date=${day}`});
  }, [day, location.pathname]);

  useEffect(() => {
    let here = true;
    let undo = null;
    const started = Date.now();
    const start = found => {
      if (!here) return;
      const headings = found.units.length ? headingsOf(found) : []; // no units: the law wasn't amended
      if (!headings) { // the text may still be on its way
        if (Date.now() - started < 5000) setTimeout(start, 100, found);
        else setFailed(true);
        return;
      }
      if (day >= found.since) undo = show(found, headings, day, {bar: (then, shown) => {
        const line = document.createElement('p');
        line.className = 'law-old-bar';
        const from = then.from > found.since ? dayIn(then.from, lang) : null;
        const until = then.to && dayIn(dayBefore(then.to), lang);
        if (then.unknown) {
          line.append(shown.from ? say(words.unknown, {day: dayIn(shown.from, lang)}) : words.unknownNow);
          if (shown.now) return line;
        } else line.append(from ? say(words.between, {from, day: until}) : say(words.until, {day: until}));
        for (const note of [then.note, then.how]) if (note) line.append(`${line.textContent.endsWith('.') ? '' : '.'} ${note}.`);
        const swap = document.createElement('button');
        Object.assign(swap, {type: 'button', textContent: words.seeNow});
        Object.assign(swap.dataset, {swap: '', now: words.seeNow, then: say(words.seeThen, {day: written})});
        line.append(' ', swap);
        return line;
      }});
      setData(found);
      if (window.location.hash) document.getElementById(decodeURIComponent(window.location.hash.slice(1)))?.scrollIntoView();
    };
    load(file).then(start).catch(() => here && setFailed(true));
    const follow = e => { // the links of the old sections aren't React's
      const link = e.target.closest?.('.law-old a[href^="/"]');
      if (!link || e.ctrlKey || e.metaKey || e.shiftKey || e.button) return;
      e.preventDefault();
      history.push(link.getAttribute('href'));
    };
    document.addEventListener('click', follow);
    return () => {
      here = false;
      undo?.();
      document.removeEventListener('click', follow);
    };
  }, [day, file, lang]);

  if (failed || !data || unborn) {
    return (
      <Bar plain>
        <span>{unborn ? say(words.unborn, {day: dayIn(data.since, lang)}) : say(failed ? words.failed : words.loading, {day: written})}</span>
        <button type="button" onClick={() => choose(null)}>{words.back}</button>
      </Bar>
    );
  }
  const goTo = ({unit, then}) => {
    setOpen(false);
    const headings = headingsOf(data);
    const at = unit.n === undefined || then ? [...document.querySelectorAll('.law-old')].find(old => old.dataset.title === unit.title) : null;
    (at ?? headings?.[unit.n])?.scrollIntoView();
  };
  return (
    <Bar>
      <div className={styles.line}>
        <span>
          <strong>{say(words.title, {day: written})}</strong>{' '}
          {changed.length === 0 ? (loose.length ? words.sameSeen : words.same) : changed.length === 1 ? words.one : say(words.count, {n: changed.length})}
          {unknown > 0 && ` ${say(words.unknowns, {n: unknown})}`}
          {loose.length > 0 && ` ${loose.length === 1 ? words.looseOne : say(words.loose, {n: loose.length})}`}
        </span>
        <span className={styles.actions}>
          {changed.length + loose.length > 0 && <button type="button" aria-expanded={open} onClick={() => setOpen(!open)}>{open ? words.close : words.since}</button>}
          <button type="button" onClick={() => choose(null)}>{words.back}</button>
        </span>
      </div>
      {open && (
        <div className={styles.since}>
          <p>{words.check}</p>
          <ul>
            {changed.map(one => (
              <li key={one.unit.title + (one.unit.n ?? 'x')}>
                {one.then || one.unit.n === undefined
                  ? <button type="button" onClick={() => goTo(one)}>{one.unit.title}</button>
                  : <strong>{one.unit.title}</strong>}
                {!one.then && <em> {words.new}</em>}
                <ul>{one.since.map(v => <li key={v.from}>{dayIn(v.from, lang)}{v.by && ': '}{v.by && <By by={v.by} />}{v.note && ` (${v.note})`}</li>)}</ul>
              </li>
            ))}
          </ul>
          {loose.length > 0 && (
            <>
              <p><strong>{words.looseTitle}</strong></p>
              <ul>{loose.map((one, i) => <li key={i}><By by={[one]} /></li>)}</ul>
            </>
          )}
        </div>
      )}
    </Bar>
  );
}
