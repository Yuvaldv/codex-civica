// The day chosen by the reader. It goes along from page to page (localStorage), and an address can carry it: ?date=2015-03-12.
import {useSyncExternalStore} from 'react';

const KEY = 'law-date';
export const FIRST_DAY = '2006-07-20'; // the oldest checked wording that any law has

export const today = () => new Date().toLocaleDateString('sv'); // 2026-12-31, by the reader's own clock

/** A day that can be shown, or null for today's wording. */
export function valid(day) {
  if (!/^\d{4}-\d\d-\d\d$/.test(day ?? '') || Number.isNaN(Date.parse(day)) || day >= today()) return null;
  return new Date(day).toISOString().slice(0, 10) === day ? (day < FIRST_DAY ? FIRST_DAY : day) : null;
}

let day; // undefined: not read yet
const listeners = new Set();

function read() {
  if (day === undefined) {
    const inAddress = new URLSearchParams(window.location.search).get('date');
    let kept = null;
    try { kept = localStorage.getItem(KEY); } catch {}
    day = valid(inAddress) ?? valid(kept);
    if (valid(inAddress)) keep();
  }
  return day;
}

function keep() {
  try {
    if (day) localStorage.setItem(KEY, day);
    else localStorage.removeItem(KEY);
  } catch {}
}

export function setLawDate(next) {
  day = valid(next);
  keep();
  listeners.forEach(tell => tell());
}

const subscribe = tell => {
  listeners.add(tell);
  return () => listeners.delete(tell);
};

/** The chosen day, or null. Always null in the built page: that has only the wording of today. */
export const useLawDate = () => useSyncExternalStore(subscribe, read, () => null);
