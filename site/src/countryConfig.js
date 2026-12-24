// Which country and collection an address belongs to, and the words for them.
import {useLocation} from '@docusaurus/router';
import COUNTRIES from './countries';
import {wordsFor} from './words';

export {COUNTRIES};
export const READY = COUNTRIES.filter(country => country.ready);

// Not anchored to the start: the address may include the site's baseUrl (/codex-civica/laws/israel/2000001).
const isUnder = (pathname, path) => pathname.endsWith(`/${path}`) || pathname.includes(`/${path}/`);

/** {country, name, collection} of a page of a collection, or null. */
export function placeOf(pathname) {
  for (const country of COUNTRIES) {
    for (const [name, collection] of Object.entries(country.collections)) {
      if (isUnder(pathname ?? '', collection.path)) return {country, name, collection};
    }
  }
  return null;
}

export const countryForPath = pathname => placeOf(pathname)?.country ?? null;

export const countryOf = key => COUNTRIES.find(country => country.key === key);

/** The country of this page. A page outside all of them speaks for the only published one, if there is one. */
export function useCountry() {
  const {pathname} = useLocation();
  return countryForPath(pathname) ?? (READY.length === 1 ? READY[0] : null);
}

export const useWords = () => wordsFor(useCountry());
