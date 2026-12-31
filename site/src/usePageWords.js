import {useEffect, useState} from 'react';
import {useLocation} from '@docusaurus/router';
import {countryForPath} from './countryConfig';
import {WORDS} from './words';

/** {lang, words}: the words of the page's own language, once its <html lang> is in place. */
export function usePageWords() {
  const {pathname} = useLocation();
  const [lang, setLang] = useState(() => countryForPath(pathname)?.lang ?? 'en');
  useEffect(() => {
    const read = () => setLang(document.documentElement.lang || 'en');
    read();
    const watch = new MutationObserver(read);
    watch.observe(document.documentElement, {attributeFilter: ['lang']});
    return () => watch.disconnect();
  }, [pathname]);
  return {lang, dir: lang === 'he' ? 'rtl' : 'ltr', words: WORDS[lang] ?? WORDS.en};
}
