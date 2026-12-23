import React from 'react';
import {loadMunicipal} from '../lawIndex';
import LawFilter from './LawFilter';

const FIELDS = {
  authority: 'רשות מקומית',
  category: 'נושא',
  year: 'שנת פרסום',
  authorityType: 'סוג רשות',
  district: 'מחוז',
};
const TOWN = {key: 'authority', example: 'למשל: חיפה', missing: 'לא נמצאה רשות מתאימה'};
const DETAILS = ['authority', 'category', 'year'];

export default function MunicipalIndex() {
  return (
    <LawFilter load={loadMunicipal} fields={FIELDS} suggest={TOWN} details={DETAILS}
      example="למשל: חניה" one="חוק עזר אחד" many="חוקי עזר" />
  );
}
