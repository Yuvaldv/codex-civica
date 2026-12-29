import React from 'react';
import {useWords} from '../countryConfig';
import {EndedBadge, EndedNotice, LawBadge} from '../components/ForceStatus';
import {Bubble, Bubbles} from '../components/LawPage';
import {If, mark} from '../components/mould';
import {say} from '../words';
import styles from '../theme/DocItem/Content/styles.module.css';
import england from './england/index.jsx'; // the folder: ./england would be england.json
import germany from './germany/index.jsx';
import israel from './israel/index.jsx';

// What stands around the text on a page: {country: {collection: {Top, Bottom}}}.
//
// In a collection with `mould` (TextPage.jsx) they hold marks and take no properties, and one that a country does
// not have here gets DEFAULT. In a collection that Docusaurus builds they get {frontMatter} and are added to what
// every law page has, and Labels stands beside the labels at the top.
const PAGES = {england, germany, israel};

const DEFAULT = {
  Top: () => {
    const {notices, status} = useWords();
    return (
      <>
        <Bubbles>
          <If name="kind"><Bubble>{mark('kind')}</Bubble></If>
          <If name="year"><Bubble>{mark('year')}</Bubble></If>
          <If name="category"><Bubble>{mark('category')}</Bubble></If>
          <If name="startsOn"><Bubble>{status.notYet}</Bubble></If>
          <If name="ended"><EndedBadge label={mark('endedLabel')} /></If>
          <If name="temporaryOnly"><LawBadge law={{temporary: true}} /></If>
        </Bubbles>
        <If name="startsOn">
          <div className={styles.originalTextWarning} role="note">
            {say(notices.notYet, {day: mark('startsOn')})}<If name="partly"> {notices.partly}</If>
          </div>
        </If>
        <If name="repealed"><EndedNotice kind="repealed" /></If>
        <If name="lapsed"><EndedNotice kind="expired" /></If>
        <If name="endedOn"><EndedNotice kind="expired" on={mark('endedDay')} /></If>
      </>
    );
  },
  Bottom: () => {
    const {source} = useWords();
    return (
      <div className={styles.oglAttribution}>
        <p>
          {source.from} <a href={mark('sourceUrl')} target="_blank" rel="noopener noreferrer">{mark('sourceName')}</a>
          <If name="updatedOn">, {say(source.asOf, {day: mark('updatedOn')})}</If>
          <If name="licence"> {source.licence} {mark('licence')}.</If>
          {' '}{source.converted}
        </p>
        <p>{source.unofficial}</p>
      </div>
    );
  },
};

export const pageOf = ({country, name, collection}) => PAGES[country.key]?.[name] ?? (collection.mould ? DEFAULT : {});
