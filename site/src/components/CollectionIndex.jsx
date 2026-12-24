import React from 'react';
import Link from '@docusaurus/Link';
import {useLocation} from '@docusaurus/router';
import {placeOf} from '../countryConfig';
import {entriesOf, groupLaws, lawPath} from '../lawIndex';
import {LawBadge} from './ForceStatus';
import LawFilter from './LawFilter';

// The list on the index page of a collection, in whichever country the page is.
//   list  the collection's file of src/generated, if the page also gives every text as a plain link:
//         the way in for search engines and for readers without scripts
export default function CollectionIndex({list}) {
  const {country, name, collection} = placeOf(useLocation().pathname);
  return (
    <LawFilter country={country} name={name}>
      {list && <Groups country={country} laws={entriesOf(country.key, name, list)} by={Object.keys(collection.menu.by)[0]} />}
    </LawFilter>
  );
}

function Groups({country, laws, by}) {
  const groups = groupLaws(laws, by, country);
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
