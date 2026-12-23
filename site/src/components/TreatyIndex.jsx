import React from 'react';
import {loadTreaties} from '../lawIndex';
import LawFilter from './LawFilter';

const FIELDS = {party: 'מדינה או ארגון', category: 'נושא', year: 'שנת חתימה', text: 'נוסח'};
const PARTY = {key: 'party', example: 'למשל: צרפת', missing: 'אין אמנות עם השם הזה'};
const DETAILS = ['party', 'category', 'year', 'text'];

const load = () => loadTreaties().then(treaties => treaties.map(treaty => ({
  ...treaty, text: treaty.url ? 'קובץ רשמי' : 'טקסט מלא',
})));

export default function TreatyIndex() {
  return (
    <LawFilter load={load} fields={FIELDS} details={DETAILS} suggest={PARTY} example="למשל: מסי כפל" one="אמנה אחת" many="אמנות" />
  );
}
