import React from 'react';
import {useWords} from '../../countryConfig';
import {EndedBadge, MissingBadge} from '../../components/ForceStatus';
import {Bubble, Bubbles} from '../../components/LawPage';
import {If, mark} from '../../components/mould';
import {say} from '../../words';
import layout from '../../theme/DocItem/Content/styles.module.css';
import styles from './germany.module.css';

// What stands around the text on the pages of Germany; see ../pages.jsx. The marks are in scripts/countries/germany.js.

// A list of notes in the words of the source.
const Notes = ({of}) => <ul>{`@@each ${of}@@`}<li>{mark('item.text')}</li>{`@@end ${of}@@`}</ul>;

const Notice = ({title, children}) => (
  <div className={`${layout.originalTextWarning} ${styles.notice}`} role="note"><strong>{title}</strong>{children}</div>
);

function Top() {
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
    <div className={layout.oglAttribution}>
      <p>
        {source.from} <a href={mark('sourceUrl')} target="_blank" rel="noopener noreferrer">{mark('sourceName')}</a>, abgerufen
        am {mark('retrieved')}. {source.converted}
      </p>
      <p>{source.unofficial} Ob der Text heute gilt, haben wir nicht geprüft.</p>
    </div>
  );
}

const page = {Top, Bottom};
export default {laws: page, regulations: page, notices: page};
