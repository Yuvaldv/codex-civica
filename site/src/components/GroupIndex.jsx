import React from 'react';
import Link from '@docusaurus/Link';

/** The links from the page of a collection to the pages of its groups. groups: a part of src/generated/<country>/groups.json. */
export default function GroupIndex({groups}) {
  return (
    <div className="law-index">
      {groups.map(({by, label, pages}) => (label ? (
        <details key={by}>
          <summary>{label} <small>{pages.length}</small></summary>
          <ul>{pages.map(({name, path, count}) => <li key={path}><Link to={path}>{name}</Link> <small>{count}</small></li>)}</ul>
        </details>
      ) : pages.map(({name, path, count}) => <p key={path}><Link to={path}>{name}</Link> <small>{count}</small></p>)))}
    </div>
  );
}
