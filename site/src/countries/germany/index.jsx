import React from 'react';
import Link from '@docusaurus/Link';
import {useWords} from '../../countryConfig';
import {EndedBadge, MissingBadge} from '../../components/ForceStatus';
import {Bubble, Bubbles} from '../../components/LawPage';
import {If, mark} from '../../components/mould';
import {say} from '../../words';
import related from '../../components/regulations.module.css';
import layout from '../../theme/DocItem/Content/styles.module.css';
import styles from './germany.module.css';

// What stands around the text on the pages of Germany; see ../pages.jsx. The marks are in scripts/countries/germany.js.

// A list of notes in the words of the source.
const Notes = ({of}) => <ul>{`@@each ${of}@@`}<li>{mark('item.text')}</li>{`@@end ${of}@@`}</ul>;

const Notice = ({title, children}) => (
  <div className={`${layout.originalTextWarning} ${styles.notice}`} role="note"><strong>{title}</strong>{children}</div>
);

// On a regulation: the laws that its opening words name.
const LawsNamed = () => (
  <If name="enabled">
    <div className={related.enabledBy} role="note">
      <strong>In der Eingangsformel genannt:</strong>{' '}
      <ul>{'@@each enabling@@'}<li><Link to={`/laws/germany/${mark('item.id')}`}>{mark('item.name')}</Link></li>{'@@end enabling@@'}</ul>
    </div>
  </If>
);

// On a law: the regulations whose opening words name it.
const RegulationsNaming = () => (
  <If name="anyRegulations">
    <details className={related.ofLaw}>
      <summary>Rechtsverordnungen, die dieses Gesetz in der Eingangsformel nennen <small>{mark('regulationsCount')}</small></summary>
      <ul>{'@@each regulations@@'}<li><Link to={`/regulations/germany/${mark('item.id')}`}>{mark('item.name')}</Link></li>{'@@end regulations@@'}</ul>
      <p>Die Liste kann unvollständig sein: Aufgenommen sind nur eindeutige Verweise. <Link to="/regulations/germany">Alle Rechtsverordnungen</Link></p>
    </details>
  </If>
);

function Top({children}) {
  const {status, notices} = useWords();
  return (
    <>
      <Bubbles>
        <Bubble>{mark('kind')}</Bubble>
        <If name="year"><Bubble>{mark('year')}</Bubble></If>
        <If name="startsOn"><Bubble>{status.notYet}</Bubble></If>
        <If name="ended"><EndedBadge label={mark('endedLabel')} /></If>
        <If name="missing"><MissingBadge /></If>
      </Bubbles>
      <If name="startsOn"><Notice title={status.notYet}><p>{say(notices.notYet, {day: mark('startsOn')})}</p></Notice></If>
      <If name="anyEnding"><Notice title="Außerkrafttreten laut Quelle"><Notes of="ending" /></Notice></If>
      <If name="anyNotIncluded">
        <Notice title="Diese Änderungen sind laut Quelle im Text noch nicht berücksichtigt"><Notes of="notIncluded" /></Notice>
      </If>
      <If name="missing"><Notice title={status.missing}><p>Die Quelle enthält nur die Überschrift, nicht den Text.</p></Notice></If>
      <If name="notShown">
        <Notice title="Nicht alles ist darstellbar">
          <p>Die Quelle vermerkt im Text, dass sie einzelne Zeichen oder Teile nicht darstellen kann. Diese Vermerke stehen unverändert an ihrer Stelle.</p>
        </Notice>
      </If>
      {children}
      <dl className={styles.facts}>
        <If name="issued"><div><dt>Ausfertigungsdatum</dt><dd>{mark('issued')}</dd></div></If>
        <If name="publishedIn"><div><dt>Fundstelle</dt><dd>{mark('publishedIn')}</dd></div></If>
        <div>
          <dt>Stand laut Quelle</dt>
          <dd><If name="noState">Die Quelle nennt keine Änderung.</If><Notes of="amended" /></dd>
        </div>
        <If name="anyRemarks"><div><dt>Hinweise der Quelle</dt><dd><Notes of="remarksOfSource" /></dd></div></If>
        <div>
          <dt>Quelle</dt>
          <dd><a href={mark('sourceUrl')} target="_blank" rel="noopener noreferrer">Gesetze im Internet</a>, abgerufen am {mark('retrieved')}</dd>
        </div>
      </dl>
    </>
  );
}

function Bottom() {
  const {source} = useWords();
  return (
    <>
      <p className={styles.original}>
        <a href={mark('sourceUrl')} target="_blank" rel="noopener noreferrer">Zum Original bei Gesetze im Internet</a>
      </p>
      <div className={layout.oglAttribution}>
        <p>
          {source.from} <a href={mark('sourceUrl')} target="_blank" rel="noopener noreferrer">{mark('sourceName')}</a>, abgerufen
          am {mark('retrieved')}. {source.converted}
        </p>
        <p>{source.unofficial} Ob der Text heute gilt, haben wir nicht geprüft.</p>
      </div>
    </>
  );
}

export default {
  laws: {Top: () => <Top><RegulationsNaming /></Top>, Bottom},
  regulations: {Top: () => <Top><LawsNamed /></Top>, Bottom},
  notices: {Top, Bottom},
};
