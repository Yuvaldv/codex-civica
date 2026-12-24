// The display settings of the accessibility menu. Each one that differs from its default stands on <html> as
// data-a11y-<name>, where css/accessibility.css acts on it, and is kept in the browser's local storage.
'use strict';

const KEY = 'a11y';
const SIZES = ['100', '110', '125', '150', '175', '200'];
const SPACINGS = ['normal', 'wide', 'wider'];

// Runs in <head> before the page is painted, so the page does not jump.
const EARLY = `try{var s=JSON.parse(localStorage.getItem(${JSON.stringify(KEY)})||'{}');for(var k in s)if(/^[a-z]+$/.test(k))document.documentElement.setAttribute('data-a11y-'+k,s[k])}catch(e){}`;

module.exports = {KEY, SIZES, SPACINGS, EARLY};
