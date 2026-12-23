import React from 'react';
import {loadLaws, loadRegulations} from '../lawIndex';
import LawFilter from './LawFilter';

const FIELDS = {law: 'מכוח חוק', category: 'נושא', kind: 'סוג', year: 'שנת פרסום', status: 'מצב'};
const LAW = {key: 'law', example: 'למשל: הגנת הצרכן', missing: 'לא נמצא חוק מתאים'};
const DETAILS = ['kind', 'category', 'year'];

async function load() {
  const [laws, regulations] = await Promise.all([loadLaws(), loadRegulations()]);
  const names = new Map(laws.map(({id, name}) => [id, name]));
  return regulations.map(r => ({
    ...r, law: r.enabling.map(id => names.get(id)), status: r.ended ?? (r.temporary ? 'הוראת שעה' : undefined),
  }));
}

export default function RegulationIndex() {
  return (
    <LawFilter load={load} fields={FIELDS} suggest={LAW} details={DETAILS}
      example="למשל: ביטול עסקה" one="תקנה אחת" many="תקנות" />
  );
}
