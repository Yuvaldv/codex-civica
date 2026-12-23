import React from 'react';
import Link from '@docusaurus/Link';
import laws from '../generated/lawIndex.json';
import {LawBadge} from './ForceStatus';
import {GROUPINGS, groupLaws, lawPath} from '../lawIndex';

// Every law of a country as plain links: the way in for readers and for search engines.
export default function LawIndex({country}) {
  return <LawGroups laws={laws.filter(l => l.country === country)} by={Object.keys(GROUPINGS[country])[0]} />;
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
