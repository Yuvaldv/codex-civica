import React from 'react';
import styles from '../../theme/DocItem/Content/styles.module.css';

// Sourced verbatim from https://www.legislation.gov.uk/contributors — additional
// attribution legislation.gov.uk requires on top of the standard OGL v3 notice,
// for content contributed by a named third party rather than Crown-authored directly.
// None of the current England batch triggers these (dc:publisher is uniformly
// "Statute Law Database"), but the branch is real and sourced, not speculative.
const PUBLISHER_ATTRIBUTIONS = {
  'Westlaw UK': 'Westlaw UK derived from Crown Copyright material and contributed to legislation.gov.uk.',
  'British History Online': 'British History Online derived from Crown Copyright material and contributed to legislation.gov.uk.',
};

function OglAttribution({frontMatter}) {
  const extra = frontMatter.publisher && PUBLISHER_ATTRIBUTIONS[frontMatter.publisher];

  return (
    <div className={styles.oglAttribution}>
      <p>
        Contains public sector information from{' '}
        <a href="https://www.legislation.gov.uk/" target="_blank" rel="noopener noreferrer">
          legislation.gov.uk
        </a>
        , licensed under the{' '}
        <a
          href="https://www.nationalarchives.gov.uk/doc/open-government-licence/version/3/"
          target="_blank"
          rel="noopener noreferrer">
          Open Government Licence v3.0
        </a>
        .
      </p>
      {extra && <p>{extra}</p>}
    </div>
  );
}

export default {laws: {Bottom: OglAttribution}};
