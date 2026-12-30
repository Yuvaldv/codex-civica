import React from 'react';
import clsx from 'clsx';
import {useAnchorTargetClassName} from '@docusaurus/theme-common';
import useBrokenLinks from '@docusaurus/useBrokenLinks';
import {useWords} from '../../countryConfig';
import '@docusaurus/theme-classic/lib/theme/Heading/styles.module.css';

// The theme's heading, with a shorter link to itself: the theme repeats the whole heading in its label and its title.
export default function Heading({as: As, id, ...props}) {
  const brokenLinks = useBrokenLinks();
  const anchorTargetClassName = useAnchorTargetClassName(id);
  const {source} = useWords();
  if (As === 'h1' || !id) return <As {...props} id={undefined} />;
  brokenLinks.collectAnchor(id);
  return (
    <As {...props} className={clsx('anchor', anchorTargetClassName, props.className)} id={id}>
      {props.children}
      <a className="hash-link" href={`#${id}`} aria-label={source.linkHere}>&#8203;</a>
    </As>
  );
}
