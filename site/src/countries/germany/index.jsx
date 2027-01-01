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

// The text was read by a machine from a scan.
const Recognised = () => (
  <If name="recognised">
    <Notice title="Automatisch aus einem Scan gelesen">
      <p>Der Text kann Lesefehler enthalten, vor allem bei Zahlen, Namen und Tabellen. Maßgeblich ist das <a href={mark('originalUrl')} target="_blank" rel="noopener noreferrer">Original</a>.</p>
      <If name="anyUncertain">
        <details className={styles.uncertain}>
          <summary>Unsicher gelesene Stellen <small>{mark('uncertainCount')}</small></summary>
          <Notes of="uncertain" />
        </details>
      </If>
    </Notice>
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
        <If name="recognised"><Bubble>Aus einem Scan gelesen</Bubble></If>
      </Bubbles>
      <If name="startsOn"><Notice title={status.notYet}><p>{say(notices.notYet, {day: mark('startsOn')})}</p></Notice></If>
      <If name="anyEnding"><Notice title="Außerkrafttreten laut Quelle"><Notes of="ending" /></Notice></If>
      <If name="anyNotIncluded">
        <Notice title="Diese Änderungen sind laut Quelle im Text noch nicht berücksichtigt"><Notes of="notIncluded" /></Notice>
      </If>
      <If name="wordingFrom">
        <Notice title="Text vom Tag der Veröffentlichung">
          <p>Gesetze im Internet enthält hier nur die Überschrift. Der Text stammt aus {mark('wordingName')} ({mark('wordingFrom')}). Spätere Änderungen sind nicht eingearbeitet.</p>
        </Notice>
      </If>
      <If name="wordingAsOf">
        <Notice title="Der Text stammt aus einer anderen amtlichen Quelle">
          <p>Gesetze im Internet enthält hier nur die Überschrift. Der Text stammt aus {mark('wordingName')}. Stand laut Quelle: {mark('wordingAsOf')}.</p>
        </Notice>
      </If>
      <Recognised />
      <If name="notShown">
        <Notice title="Nicht alles ist darstellbar">
          <p>Die Quelle vermerkt im Text, dass sie einzelne Zeichen oder Teile nicht darstellen kann. Diese Vermerke stehen unverändert an ihrer Stelle.</p>
        </Notice>
      </If>
      {children}
      <dl className={styles.facts}>
        <If name="issued"><div><dt>Ausfertigungsdatum</dt><dd>{mark('issued')}</dd></div></If>
        <If name="publishedIn"><div><dt>Fundstelle</dt><dd>{mark('publishedIn')}</dd></div></If>
        <If name="hasState"><div>
          <dt>Stand laut Quelle</dt>
          <dd><If name="noState">Die Quelle nennt keine Änderung.</If><Notes of="amended" /></dd>
        </div></If>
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
        <a href={mark('originalUrl')} target="_blank" rel="noopener noreferrer">Zum Original: {mark('originalName')}</a>
      </p>
      <If name="found"><div className={layout.oglAttribution}>
        <p>
          {source.from} <a href={mark('sourceUrl')} target="_blank" rel="noopener noreferrer">{mark('sourceName')}</a>, abgerufen
          am {mark('retrieved')}. {source.converted}
        </p>
        <p>{source.unofficial} Ob der Text heute gilt, haben wir nicht geprüft.</p>
      </div></If>
    </>
  );
}

// Guidelines, agreement orders and treaties come from other sources than the laws, each with its own dates.
const Fact = ({name, title, children}) => <If name={name}><div><dt>{title}</dt><dd>{children ?? mark(name)}</dd></div></If>;

const topOf = ({notice, facts, original}) => function OtherTop() {
  return (
    <>
      <Bubbles>
        <Bubble>{mark('kind')}</Bubble>
        <If name="year"><Bubble>{mark('year')}</Bubble></If>
        <If name="recognised"><Bubble>Aus einem Scan gelesen</Bubble></If>
        <If name="missing"><MissingBadge /></If>
      </Bubbles>
      <If name="found">{notice}</If>
      <Recognised />
      <If name="annexes">
        <Notice title="Anlagen als PDF"><p>{mark('annexes')} zu diesem Text gibt es nur als PDF. Die Links im Text führen zur Quelle.</p></Notice>
      </If>
      <If name="pictures">
        <Notice title="Nicht alles ist darstellbar"><p>{mark('pictures')} fehlen hier. {original}</p></Notice>
      </If>
      <dl className={styles.facts}>
        {facts}
        <div>
          <dt>Quelle</dt>
          <dd><a href={mark('sourceUrl')} target="_blank" rel="noopener noreferrer">{mark('sourceName')}</a>, abgerufen am {mark('retrieved')}</dd>
        </div>
      </dl>
    </>
  );
};

const bottomOf = original => function OtherBottom() {
  const {source} = useWords();
  return (
    <>
      <p className={styles.original}><a href={mark('sourceUrl')} target="_blank" rel="noopener noreferrer">{original}</a></p>
      <If name="found"><div className={layout.oglAttribution}>
        <p>
          {source.from} <a href={mark('sourceUrl')} target="_blank" rel="noopener noreferrer">{mark('sourceName')}</a>, abgerufen
          am {mark('retrieved')}. {source.converted}
        </p>
        <p>{source.unofficial} Ob der Text heute gilt, haben wir nicht geprüft.</p>
      </div></If>
    </>
  );
};

const AsPublished = ({children}) => (
  <Notice title="Text vom Tag der Veröffentlichung"><p>Spätere Änderungen sind nicht eingearbeitet. {children}</p></Notice>
);
const InGazette = 'Sie stehen im Original.';

const guidelines = {
  Top: topOf({
    original: 'Die Quelle liefert sie nicht.',
    facts: <><Fact name="issued" title="Datum laut Quelle" /><Fact name="issuer" title="Herausgeber" /><Fact name="publishedIn" title="Fundstelle" /></>,
  }),
  Bottom: bottomOf('Zum Original: Verwaltungsvorschriften im Internet'),
};

const extensionOrders = {
  Top: topOf({
    original: InGazette,
    notice: <AsPublished>Ob der Tarifvertrag noch allgemeinverbindlich ist, zeigt das aktuelle Verzeichnis des Bundesministeriums für Arbeit und Soziales.</AsPublished>,
    facts: (
      <>
        <Fact name="issued" title="Datum der Bekanntmachung" /><Fact name="issuer" title="Herausgeber" />
        <Fact name="branch" title="Wirtschaftszweig" /><Fact name="publishedIn" title="Fundstelle" />
        <Fact name="listedOn" title="Verzeichnis">Aufgeführt im Verzeichnis der allgemeinverbindlichen Tarifverträge, Stand {mark('listedOn')}</Fact>
      </>
    ),
  }),
  Bottom: bottomOf('Zum Original im Bundesanzeiger (PDF)'),
};

const treaties = {
  Top: topOf({
    original: InGazette,
    notice: <AsPublished>Ob und für welche Staaten der Vertrag heute gilt, steht nicht auf dieser Seite.</AsPublished>,
    facts: (
      <>
        <Fact name="issued" title="Datum" /><Fact name="published" title="Veröffentlicht am" /><Fact name="publishedIn" title="Fundstelle" />
        <Fact name="languages" title="Weiterer Wortlaut im Original" />
      </>
    ),
  }),
  Bottom: bottomOf('Zum Original im Bundesgesetzblatt (PDF)'),
};

// A page about a state: links and a contact, no text of a law.
const states = {
  Top: () => <Bubbles><Bubble>{mark('kind')}</Bubble></Bubbles>,
  Bottom: () => (
    <p className={styles.original}>
      <a href={mark('sourceUrl')} target="_blank" rel="noopener noreferrer">Zum offiziellen Portal: {mark('sourceName')}</a>
      {' '}<small>Links und Kontaktdaten zuletzt zusammengestellt am {mark('checked')}</small>
    </p>
  ),
};

// A page about a municipality: links and a contact, no text of a law.
const municipal = {
  Top: () => <Bubbles><Bubble>{mark('state')}</Bubble><Bubble>{mark('district')}</Bubble><Bubble>{mark('kind')}</Bubble></Bubbles>,
  Bottom: () => (
    <p className={styles.original}>
      Name, Anschrift, E-Mail und Einwohnerzahl: <a href={mark('sourceUrl')} target="_blank" rel="noopener noreferrer">{mark('sourceName')}</a>, Stand 31.1.2026.
      {' '}<small><If name="website">Links und Telefon stammen von den Websites der Verwaltungen, automatisch gelesen am {mark('checked')}. </If>Dies ist keine amtliche Seite.</small>
    </p>
  ),
};

// The law of the states. The official page of each says from when this version applies.
const ofState = {
  Top: () => {
    const {status, notices} = useWords();
    return (
      <>
        <Bubbles>
          <Bubble>{mark('state')}</Bubble>
          <Bubble>{mark('kind')}</Bubble>
          <If name="year"><Bubble>{mark('year')}</Bubble></If>
          <If name="startsOn"><Bubble>{status.notYet}</Bubble></If>
          <If name="ended"><EndedBadge label={mark('endedLabel')} /></If>
        </Bubbles>
        <If name="startsOn"><Notice title={status.notYet}><p>{say(notices.notYet, {day: mark('startsOn')})}</p></Notice></If>
        <If name="onlyThere">
          <Notice title="Ein Teil steht nur in der Quelle"><p>Einzelne Anlagen, Dateien oder Bilder gibt es nur auf der offiziellen Seite. Die Links im Text führen dorthin.</p></Notice>
        </If>
        <dl className={styles.facts}>
          <Fact name="issued" title="Datum" />
          <Fact name="thisVersion" title="Fassung laut Quelle gültig ab" />
          <Fact name="statement" title="Stand laut Quelle" />
          <Fact name="classification" title="Gliederungsnummer" />
          <div>
            <dt>Quelle</dt>
            <dd><a href={mark('sourceUrl')} target="_blank" rel="noopener noreferrer">{mark('sourceName')}</a>, abgerufen am {mark('retrieved')}</dd>
          </div>
        </dl>
      </>
    );
  },
  Bottom,
};

export default {
  states,
  municipal,
  'state-laws': ofState,
  'state-regulations': ofState,
  'state-guidelines': ofState,
  'state-treaties': ofState,
  guidelines,
  'extension-orders': extensionOrders,
  treaties,
  laws: {Top: () => <Top><RegulationsNaming /></Top>, Bottom},
  regulations: {Top: () => <Top><LawsNamed /></Top>, Bottom},
  notices: {Top, Bottom},
};
