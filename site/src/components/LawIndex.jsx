import React from 'react';
import Link from '@docusaurus/Link';
import laws from '../generated/lawIndex.json';
import {LawBadge} from './ForceStatus';
import LawFilter from './LawFilter';
import {GROUPINGS, groupLaws, lawPath, words} from '../lawIndex';

const FIELDS = {category: 'נושא', ministry: 'משרד', year: 'שנה', status: 'מצב'};
const DETAILS = ['category', 'ministry', 'year'];

function status({ended, notYet}) {
  if (ended) return ended;
  return notYet && notYet.from > new Date().toISOString().slice(0, 10) ? 'טרם בתוקף' : undefined;
}

// Here the words may also be of the subject, and a law without a ministry can be found as such.
const loadIsrael = async () => laws
  .filter(law => law.country === 'israel')
  .map(law => ({
    ...law, ministry: law.ministry ?? 'ללא שיוך', status: status(law), words: words(`${law.name} ${law.category}`),
  }))
  .sort((a, b) => a.name.localeCompare(b.name, 'he'));

// Every law of a country as plain links: the way in for readers and for search engines.
export default function LawIndex({country}) {
  const groups = <LawGroups laws={laws.filter(l => l.country === country)} by={Object.keys(GROUPINGS[country])[0]} />;
  if (country !== 'israel') return groups;
  return (
    <LawFilter load={loadIsrael} fields={FIELDS} details={DETAILS} example="למשל: שכר מינימום" one="חוק אחד" many="חוקים">
      {groups}
    </LawFilter>
  );
}

export function LawGroups({laws: entries, by}) {
  const groups = groupLaws(entries, by);
  return (
    <div className="law-index">
      {groups.map(([label, list]) => (
        <details key={label} open={groups.length === 1}>
          <summary>{label} <small>{list.length}</small></summary>
          <ul>
            {list.map(law => <li key={law.id}><Link to={lawPath(law)}>{law.name}</Link> <LawBadge law={law} /></li>)}
          </ul>
        </details>
      ))}
    </div>
  );
}
