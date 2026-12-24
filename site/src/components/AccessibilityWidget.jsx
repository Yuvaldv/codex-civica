import React, {useCallback, useEffect, useRef, useState} from 'react';
import Link from '@docusaurus/Link';
import {useLocation} from '@docusaurus/router';
import {KEY, SIZES, SPACINGS} from '../a11ySettings';
import styles from './accessibility.module.css';

const TEXT = {
  he: {
    title: 'נגישות', close: 'סגירה', reset: 'איפוס ההגדרות', statement: 'הצהרת נגישות (באנגלית)',
    size: 'גודל טקסט', smaller: 'הקטנת הטקסט', larger: 'הגדלת הטקסט',
    spacing: 'ריווח', normal: 'רגיל', wide: 'מרווח', wider: 'מרווח מאוד',
    contrast: 'ניגודיות', none: 'רגילה', dark: 'רקע שחור', light: 'רקע לבן',
    font: 'גופן קריא', links: 'הדגשת קישורים', headings: 'הדגשת כותרות', gray: 'גווני אפור',
    cursor: 'סמן גדול', still: 'עצירת תנועה', ruler: 'סרגל קריאה', mask: 'חלון קריאה', bold: 'טקסט מודגש',
    read: 'הקראת הדף', stop: 'עצירת ההקראה', readHint: 'אפשר לסמן קטע כדי להקריא רק אותו.',
  },
  en: {
    title: 'Accessibility', close: 'Close', reset: 'Reset settings', statement: 'Accessibility policy',
    size: 'Text size', smaller: 'Smaller text', larger: 'Larger text',
    spacing: 'Spacing', normal: 'Normal', wide: 'Wide', wider: 'Wider',
    contrast: 'Contrast', none: 'Normal', dark: 'Black background', light: 'White background',
    font: 'Readable font', links: 'Highlight links', headings: 'Highlight headings', gray: 'Grayscale',
    cursor: 'Large cursor', still: 'Stop motion', ruler: 'Reading ruler', mask: 'Reading window', bold: 'Bold text',
    read: 'Read page aloud', stop: 'Stop reading', readHint: 'Select a passage to hear only that.',
  },
};
const SWITCHES = ['font', 'bold', 'links', 'headings', 'ruler', 'mask', 'cursor', 'still', 'gray'];

function stored() {
  try { return JSON.parse(localStorage.getItem(KEY)) ?? {}; } catch { return {}; }
}

const Icon = () => (
  <svg viewBox="0 0 24 24" width="28" height="28" fill="currentColor" aria-hidden="true">
    <circle cx="12" cy="4" r="2.2" />
    <path d="M20.5 7.2 14.6 8.4v4.2l2 7.6a1.1 1.1 0 0 1-2.1.6L12 14.6l-2.5 6.2a1.1 1.1 0 0 1-2.1-.6l2-7.6V8.4L3.5 7.2a1 1 0 0 1 .4-1.96L10 6.4h4l6.1-1.16a1 1 0 0 1 .4 1.96z" />
  </svg>
);

/** Reads the page, or the selected passage, with a voice of the reader's own device. */
function useReader(lang) {
  const [available, setAvailable] = useState(false);
  const [reading, setReading] = useState(false);
  const run = useRef(0);
  const voiceFor = useCallback(() => window.speechSynthesis?.getVoices()
    .find(v => (lang === 'he' ? /^(he|iw)\b/i : /^en\b/i).test(v.lang)), [lang]);

  useEffect(() => {
    const synth = window.speechSynthesis;
    if (!synth) return undefined;
    const look = () => setAvailable(Boolean(voiceFor()));
    look();
    synth.addEventListener?.('voiceschanged', look);
    return () => synth.removeEventListener?.('voiceschanged', look);
  }, [voiceFor]);

  const stop = useCallback(() => {
    run.current += 1;
    window.speechSynthesis?.cancel();
    document.querySelector('[data-a11y-reading]')?.removeAttribute('data-a11y-reading');
    setReading(false);
  }, []);

  const start = useCallback(selected => {
    stop();
    const mine = run.current;
    const blocks = selected ? [{text: selected}] : [...document.querySelectorAll('main :is(h1, h2, h3, h4, p, li, td)')]
      .filter(e => e.offsetParent && !e.closest('nav') && !e.querySelector('p, li, td, h2, h3'))
      .map(e => ({element: e, text: e.innerText}));
    // Long passages are cut: some browsers go silent in the middle of them.
    const parts = blocks.flatMap(({element, text}) =>
      (text.match(/[^.;:\n]+[.;:\n]*/g) ?? []).filter(t => /[\p{L}\d]/u.test(t)).map(t => ({element, text: t})));
    if (!parts.length) return;
    setReading(true);
    const next = i => {
      if (run.current !== mine) return;
      document.querySelector('[data-a11y-reading]')?.removeAttribute('data-a11y-reading');
      if (i === parts.length) { setReading(false); return; }
      const {element, text} = parts[i];
      if (element) {
        element.setAttribute('data-a11y-reading', '');
        if (element !== parts[i - 1]?.element) element.scrollIntoView({block: 'center'});
      }
      const words = new SpeechSynthesisUtterance(text);
      words.voice = voiceFor() ?? null;
      words.lang = words.voice?.lang ?? lang;
      words.onend = () => next(i + 1);
      words.onerror = () => { if (run.current === mine) stop(); };
      window.speechSynthesis.speak(words);
    };
    next(0);
  }, [lang, stop, voiceFor]);

  useEffect(() => stop, [stop]);
  return {available, reading, start, stop};
}

/** Follows the pointer: a line to read along, or a window with the rest of the page darkened. */
function Ruler({mask}) {
  const bar = useRef(null);
  useEffect(() => {
    const move = e => { if (bar.current) bar.current.style.top = `${e.clientY}px`; };
    window.addEventListener('pointermove', move);
    window.addEventListener('pointerdown', move);
    return () => { window.removeEventListener('pointermove', move); window.removeEventListener('pointerdown', move); };
  }, []);
  return <div className={mask ? styles.mask : styles.ruler} ref={bar} data-a11y-guide={mask ? 'mask' : 'ruler'} aria-hidden="true" />;
}

export default function AccessibilityWidget() {
  const [open, setOpen] = useState(false);
  const [settings, setSettings] = useState({});
  const [lang, setLang] = useState('en');
  const {pathname} = useLocation();
  const button = useRef(null);
  const panel = useRef(null);
  const selection = useRef('');
  const t = TEXT[lang];
  const {available, reading, start, stop} = useReader(lang);

  useEffect(() => { setSettings(stored()); }, []);
  useEffect(() => stop(), [pathname, stop]);
  useEffect(() => { // the menu speaks the language of the page
    const html = document.documentElement;
    const look = () => setLang(html.lang.startsWith('he') ? 'he' : 'en');
    look();
    const observer = new MutationObserver(look);
    observer.observe(html, {attributes: true, attributeFilter: ['lang']});
    return () => observer.disconnect();
  }, []);

  const save = next => {
    const html = document.documentElement;
    for (const name of new Set([...Object.keys(settings), ...Object.keys(next)])) {
      if (next[name]) html.setAttribute(`data-a11y-${name}`, next[name]);
      else html.removeAttribute(`data-a11y-${name}`);
    }
    try {
      if (Object.keys(next).length) localStorage.setItem(KEY, JSON.stringify(next));
      else localStorage.removeItem(KEY);
    } catch {}
    setSettings(next);
  };
  const set = (name, value) => {
    const {[name]: old, ...rest} = settings;
    save(value ? {...rest, [name]: value} : rest);
  };

  const close = useCallback(() => { setOpen(false); button.current?.focus(); }, []);
  useEffect(() => {
    if (!open) return undefined;
    panel.current?.focus();
    const key = e => { if (e.key === 'Escape') close(); };
    document.addEventListener('keydown', key);
    return () => document.removeEventListener('keydown', key);
  }, [open, close]);

  const size = Math.max(0, SIZES.indexOf(settings.size ?? '100'));
  const choice = (name, options) => (
    <div className={styles.group} role="group" aria-label={t[name]}>
      <span className={styles.label}>{t[name]}</span>
      <div className={styles.row}>
        {options.map((option, i) => {
          const on = (settings[name] ?? options[0]) === option;
          return <button key={option} type="button" className={styles.option} aria-pressed={on} onClick={() => set(name, i ? option : null)}>{t[option]}</button>;
        })}
      </div>
    </div>
  );

  return (
    <div className={styles.widget} dir={lang === 'he' ? 'rtl' : 'ltr'} lang={lang} data-pagefind-ignore="all">
      {settings.ruler && <Ruler />}
      {settings.mask && <Ruler mask />}
      <button ref={button} type="button" className={styles.launcher} aria-expanded={open} aria-controls="a11y-panel"
        aria-label={t.title} title={t.title}
        onPointerDown={() => { selection.current = String(window.getSelection() ?? '').trim(); }}
        onClick={() => (open ? close() : setOpen(true))}>
        <Icon />
      </button>
      {open && (
        <section id="a11y-panel" ref={panel} tabIndex={-1} className={styles.panel} role="dialog" aria-label={t.title}>
          <header className={styles.header}>
            <Icon /><strong>{t.title}</strong>
            <button type="button" className={styles.close} onClick={close} aria-label={t.close}>✕</button>
          </header>
          <div className={styles.group} role="group" aria-label={t.size}>
            <span className={styles.label}>{t.size}</span>
            <div className={styles.row}>
              <button type="button" className={styles.option} aria-label={t.smaller} disabled={size === 0}
                onClick={() => set('size', size > 1 ? SIZES[size - 1] : null)}>−</button>
              <output className={styles.value} aria-live="polite">{SIZES[size]}%</output>
              <button type="button" className={styles.option} aria-label={t.larger} disabled={size === SIZES.length - 1}
                onClick={() => set('size', SIZES[size + 1])}>+</button>
            </div>
          </div>
          {choice('contrast', ['none', 'dark', 'light'])}
          {choice('spacing', SPACINGS)}
          <div className={styles.switches}>
            {SWITCHES.map(name => (
              <button key={name} type="button" className={styles.option} aria-pressed={Boolean(settings[name])}
                onClick={() => set(name, settings[name] ? null : 'on')}>{t[name]}</button>
            ))}
          </div>
          {available && (
            <div className={styles.group}>
              <button type="button" className={styles.option} aria-describedby="a11y-read-hint"
                onPointerDown={() => { selection.current = String(window.getSelection() ?? '').trim() || selection.current; }}
                onClick={() => { if (reading) stop(); else { start(selection.current); selection.current = ''; } }}>
                {reading ? t.stop : t.read}
              </button>
              <small id="a11y-read-hint">{t.readHint}</small>
            </div>
          )}
          <footer className={styles.footer}>
            <button type="button" className={styles.option} disabled={!Object.keys(settings).length} onClick={() => save({})}>{t.reset}</button>
            <Link to="/accessibility" onClick={() => setOpen(false)}>{t.statement}</Link>
          </footer>
        </section>
      )}
    </div>
  );
}
