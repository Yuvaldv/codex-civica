import React from 'react';
import {loadExtensionOrders} from '../lawIndex';
import LawFilter from './LawFilter';

const FIELDS = {category: 'נושא', year: 'שנה', text: 'נוסח', status: 'מצב'};
const DETAILS = ['category', 'year', 'text'];

const load = () => loadExtensionOrders().then(orders => orders.map(order => ({
  ...order, text: order.url ? 'קובץ PDF רשמי' : 'טקסט מלא', status: order.ended,
})));

export default function ExtensionOrderIndex() {
  return (
    <LawFilter load={load} fields={FIELDS} details={DETAILS} example="למשל: דמי הבראה" one="צו הרחבה אחד" many="צווי הרחבה" />
  );
}
