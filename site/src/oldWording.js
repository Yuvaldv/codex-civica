// Puts the wording of a day in the page of a law, in place of the sections that were different on it.
//
// The page is not made again. Its own sections stay where React has put them and are only hidden, and the older ones
// are put before them, so that taking the day away brings back the page as it was. The histories are written by
// pipeline/israel/history_build.py: a unit is a heading with what is under it, and `n` is its place in the page.

/** Version of the unit on this day; null when the section did not exist. */
function on(unit, day) {
  const version = unit.v.find(v => v.from <= day && (!v.to || day < v.to));
  return version && (version.html || version.now || version.unknown) ? version : null;
}

/** The wording that stands in for one that isn't known: the first known one after it. */
const nearest = (unit, then) => unit.v.slice(unit.v.indexOf(then) + 1).find(v => v.html || v.now)
  ?? (unit.n === undefined ? undefined : {now: true}); // not known until today

/** [{unit, then, since}] the units that were different on this day, with every change since. */
export function differences(history, day) {
  return history.units
    .map(unit => ({unit, then: on(unit, day), since: unit.v.filter(v => v.from > day)}))
    .filter(({unit, then, since}) => (since.length || then?.unknown) && (then ? !then.now : unit.n !== undefined));
}

export const HEADINGS = 'h2,h3,h4,h5,h6';

/** The headings of the law in the page, or null when the page isn't the one that the history was made from. */
export function headingsOf(history) {
  const text = document.getElementById('page-text') ?? document.querySelector('article .markdown'); // regulations: TextPage.jsx
  const all = text ? [...text.querySelectorAll(HEADINGS)].filter(h => h.parentElement === text) : [];
  return all.length >= history.headings ? all : null;
}

/** The nodes of the unit that starts with this heading. */
function under(headings, n) {
  const nodes = [headings[n]];
  for (let node = headings[n].nextSibling; node && node !== headings[n + 1] && node.nodeName !== 'HR'; node = node.nextSibling) nodes.push(node);
  return nodes;
}

/**
 * @param bar  (then, shown) => the line above an old section, a node; `shown` is another wording when `then` isn't known. Its button `[data-swap]` shows today's wording.
 * @returns a function that puts everything back
 */
export function show(history, headings, day, {bar}) {
  const added = [];
  const hidden = [];
  const last = new Map(); // where a section that is gone comes after this one
  const conceal = (nodes, yes) => nodes.forEach(node => {
    if (node.nodeType === 1) node.hidden = yes;
  });
  for (const {unit, then} of differences(history, day)) {
    const nodes = unit.n === undefined ? [] : under(headings, unit.n);
    let old = null;
    const shown = then?.unknown ? nearest(unit, then) : then;
    if (shown?.now) { // not known, and today's wording is the nearest: it stays, under a line that says so
      old = document.createElement('div');
      old.className = 'law-old';
      old.dataset.title = unit.title;
      old.append(bar(then, shown));
      nodes[0].after(old);
      added.push(old);
      continue;
    }
    if (shown) {
      old = document.createElement('section');
      old.className = 'law-old';
      old.dataset.title = unit.title;
      const text = document.createElement('div');
      text.innerHTML = shown.html.map(line => history.lines[line]).join('\n');
      const line = bar(then, shown);
      old.append(text);
      const heading = text.querySelector(HEADINGS);
      if (heading) heading.after(line); else text.prepend(line);
      const swap = line.querySelector('[data-swap]');
      if (nodes.length && swap) {
        swap.onclick = () => {
          const now = old.classList.toggle('law-old-now');
          conceal(nodes, !now);
          [...text.children].forEach(child => { if (child !== line && child !== heading) child.hidden = now; });
          if (heading) heading.hidden = now;
          swap.textContent = now ? swap.dataset.then : swap.dataset.now;
        };
      } else if (swap) swap.remove();
    }
    if (nodes.length) {
      if (old) nodes[0].before(old);
      conceal(nodes, true);
      hidden.push(nodes);
    } else if (old) {
      const place = last.get(unit.after) ?? under(headings, unit.after).at(-1);
      place.after(old);
      last.set(unit.after, old);
    }
    if (old) added.push(old);
  }
  return () => {
    added.forEach(node => node.remove());
    hidden.forEach(nodes => conceal(nodes, false));
  };
}
