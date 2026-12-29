import React from 'react';
import Content from '@theme-original/DocItem/Content';
import {useDoc} from '@docusaurus/plugin-content-docs/client';
import {placeOf} from '../../../countryConfig';
import {pageOf} from '../../../countries/pages';
import {EndedNotice, NotYetNotice} from '../../../components/ForceStatus';
import {LawMetaBubbles, LawSeoHead} from '../../../components/LawPage';
import {wordsFor} from '../../../words';
import styles from './styles.module.css';

export default function DocItemContentWrapper(props) {
  const {frontMatter, metadata} = useDoc();
  if (metadata.id === 'page') return <Content {...props} />; // the mould of TextPage.jsx
  const place = placeOf(metadata.permalink);
  if (!place) return <Content {...props} />;

  const {country} = place;
  const {law} = frontMatter;
  const {notices} = wordsFor(country);
  // The index page of a collection with a mould is not one of its texts.
  const {Labels, Top, Bottom} = place.collection.mould ? {} : pageOf(place);
  return (
    <>
      {!country.ready && (
        <div className={styles.originalTextWarning} role="note" dir={country.dir}>
          <strong>{notices.draftTitle}</strong> {notices.draft}
        </div>
      )}
      <LawSeoHead frontMatter={frontMatter} metadata={metadata} />
      <LawMetaBubbles law={law} missing={frontMatter.missing_text}>{Labels && <Labels frontMatter={frontMatter} />}</LawMetaBubbles>
      {law?.notYet && <NotYetNotice {...law.notYet} />}
      {law?.ended && <EndedNotice {...law.ended} />}
      {Top && <Top frontMatter={frontMatter} />}
      {/* Only the law itself is searched, not the notices around it. */}
      <div
        className={['consolidated', 'as_enacted'].includes(frontMatter.text_version) ? 'law-consolidated' : undefined}
        data-pagefind-filter={law ? `type:${place.collection.type}` : undefined}
        data-pagefind-body={law && country.ready && !frontMatter.missing_text ? '' : undefined}>
        <Content {...props} />
      </div>
      {Bottom && <Bottom frontMatter={frontMatter} />}
    </>
  );
}
