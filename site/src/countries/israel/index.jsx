import React from 'react';
import Link from '@docusaurus/Link';
import {EndedBadge, EndedNotice, LawBadge, MissingBadge, NotYetBadge} from '../../components/ForceStatus';
import {Bubble, Bubbles} from '../../components/LawPage';
import {If, mark} from '../../components/mould';
import {CrossCheck, CrossCheckBubble, RegulationBubble, RegulationRemarks, SourceRemarks} from './CrossCheck';
import {ConsolidatedAttribution, FileAttribution, CouncilBylaw, MinistryAttribution, NewerBylaw, OriginalBylawWarning, OriginalFiles, OriginalTextAttribution, OriginalTextWarning, OriginalWarning, PendingAmendments, WikisourceAttribution} from './Notices';
import {BylawOf, EnabledBy, ExtensionOrder, Recognised, RegulationsOfLaw, Treaty} from './Regulations';

// What stands around the text on the pages of Israel; see ../pages.jsx.
export default {
  laws: {
    Labels: ({frontMatter}) => (
      <>
        {frontMatter.crosscheck !== undefined && !frontMatter.missing_text && <CrossCheckBubble result={frontMatter.crosscheck} rebuilt={frontMatter.rebuilt} />}
        {frontMatter.text_version === 'as_enacted' && <Bubble>נוסח מקורי</Bubble>}
        {frontMatter.scanned && <Bubble>זוהה אוטומטית</Bubble>}
      </>
    ),
    Top: ({frontMatter}) => (
      <>
        {frontMatter.regulations && <RegulationsOfLaw regulations={frontMatter.regulations} />}
        <OriginalTextWarning frontMatter={frontMatter} />
        <PendingAmendments frontMatter={frontMatter} />
      </>
    ),
    Bottom: ({frontMatter}) => !frontMatter.missing_text && (
      <>
        {frontMatter.crosscheck !== undefined && <CrossCheck result={frontMatter.crosscheck} rebuilt={frontMatter.rebuilt} />}
        <ConsolidatedAttribution frontMatter={frontMatter} />
        <OriginalTextAttribution frontMatter={frontMatter} />
      </>
    ),
  },
  regulations: {
    Top: () => (
      <>
        <Bubbles>
          <Bubble>{mark('kind')}</Bubble>
          <If name="year"><Bubble>{mark('year')}</Bubble></If>
          <Bubble>{mark('category')}</Bubble>
          <If name="ended"><EndedBadge label={mark('endedLabel')} /></If>
          <If name="temporaryOnly"><LawBadge law={{temporary: true}} /></If>
          <If name="consolidated"><RegulationBubble /></If>
          <If name="missing"><MissingBadge /></If>
        </Bubbles>
        <If name="warning"><OriginalWarning title={mark('warning')} note={mark('warningNote')} /></If>
        <If name="repealed"><EndedNotice kind="repealed" /></If>
        <If name="lapsed"><EndedNotice kind="expired" /></If>
        <If name="endedOn"><EndedNotice kind="expired" on={mark('endedDay')} /></If>
        <EnabledBy kind={mark('kind')} asOf={<If name="consolidated"> הנוסח כפי שהופיע במקור ביום {mark('updatedOn')}.</If>}>
          <If name="enabled">
            {' '}מכוח <ul>{'@@each enabling@@'}<li><Link to={`/laws/israel/${mark('item.id')}`}>{mark('item.name')}</Link></li>{'@@end enabling@@'}</ul>
          </If>
        </EnabledBy>
        {'@@piece notYet@@'}<NotYetBadge from="9999-12-31" />{'@@end notYet@@'}
      </>
    ),
    Bottom: () => <><OriginalFiles /><If name="found"><If name="consolidated"><RegulationRemarks /></If></If><If name="warning"><FileAttribution sourceUrl={mark('sourceUrl')} sourceName={mark('sourceName')} /></If>
      <If name="consolidated"><WikisourceAttribution sourceUrl={mark('sourceUrl')} sourceName={mark('sourceName')}
      revision={mark('revision')} revised={mark('updatedOn')}>
      <If name="booklet">
        {' '}הפרסום המקורי, בלי תיקונים מאוחרים:{' '}
        <a href={mark('gazetteUrl')} target="_blank" rel="noopener noreferrer">חוברת {mark('booklet')}</a>.
      </If>
    </WikisourceAttribution></If></>,
  },
  municipal: {
    Top: () => (
      <>
        <Bubbles>
          <Bubble>{mark('authority')}</Bubble>
          <If name="year"><Bubble>{mark('year')}</Bubble></If>
          <Bubble>{mark('category')}</Bubble>
          <If name="ended"><EndedBadge label={mark('endedLabel')} /></If>
          <If name="temporaryOnly"><LawBadge law={{temporary: true}} /></If>
          <If name="missing"><MissingBadge /></If>
          <If name="asEnacted"><Bubble>נוסח מקורי</Bubble></If>
        </Bubbles>
        <If name="repealed"><EndedNotice kind="repealed" text="לפי הרשימה של משרד הפנים, חוק העזר הזה בוטל." note={mark('endedNote')} /></If>
        <BylawOf authority={mark('authority')} authorityQuery={mark('authorityQuery')} authorityType={mark('authorityType')} district={mark('district')}
          asOf={<If name="fromMinistry"> עודכן במאגר משרד הפנים ביום {mark('updatedOn')}.</If>}
          unchecked={<If name="unchecked"> לא נבדק אם הוא בתוקף היום.</If>} />
        <If name="fromCouncil"><CouncilBylaw sourceUrl={mark('sourceUrl')} /></If>
        <If name="replacedBy"><NewerBylaw /></If>
        <If name="asEnacted"><OriginalBylawWarning later={<If name="later"> נמצאו פרסומים מאוחרים יותר, והקישורים אליהם נמצאים בתחתית הדף.</If>} day={mark('updatedOn')} /></If>
      </>
    ),
    Bottom: () => <><OriginalFiles /><If name="found"><If name="asEnacted"><FileAttribution sourceUrl={mark('sourceUrl')} sourceName={mark('sourceName')} /></If><If name="fromCouncil"><FileAttribution sourceUrl={mark('sourceUrl')} sourceName={mark('sourceName')} /></If><If name="fromMinistry"><SourceRemarks>
      הנוסח נלקח מהקובץ של משרד הפנים, ולא השווינו אותו לפרסום ברשומות. ייתכן שיש בו טעויות או תיקונים חסרים.
    </SourceRemarks><MinistryAttribution sourceUrl={mark('sourceUrl')} sourceName={mark('sourceName')} /></If></If></>,
  },
  'extension-orders': {
    Top: () => (
      <>
        <Bubbles>
          <Bubble>{mark('kind')}</Bubble>
          <If name="year"><Bubble>{mark('year')}</Bubble></If>
          <Bubble>{mark('category')}</Bubble>
          <If name="ended"><EndedBadge label={mark('endedLabel')} /></If>
          <If name="recognised"><Bubble>זוהה אוטומטית</Bubble></If>
          <If name="missing"><MissingBadge /></If>
        </Bubbles>
        <ExtensionOrder text={<If name="found"> הנוסח כפי שפורסם, בלי תיקונים מאוחרים.</If>} />
        <If name="recognised"><Recognised sourceUrl={mark('sourceUrl')} /></If>
      </>
    ),
    Bottom: () => <If name="found"><OriginalFiles /><FileAttribution sourceUrl={mark('sourceUrl')} sourceName={mark('sourceName')} /></If>,
  },
  treaties: {
    Top: () => (
      <>
        <Bubbles>
          <Bubble>{mark('kind')}<If name="number"> {mark('number')}</If></Bubble>
          <If name="year"><Bubble>{mark('year')}</Bubble></If>
          <If name="party"><Bubble>{mark('party')}</Bubble></If>
          <If name="subject"><Bubble>{mark('subject')}</Bubble></If>
          <If name="recognised"><Bubble>זוהה אוטומטית</Bubble></If>
          <If name="missing"><MissingBadge /></If>
        </Bubbles>
        <Treaty
          text={<If name="found">, הנוסח העברי</If>}
          signed={<If name="signedDay"> נחתם ביום {mark('signedDay')}.</If>}
          inForce={<If name="inForceDay"> נכנס לתוקף לגבי ישראל ביום {mark('inForceDay')}, לפי האינדקס של משרד המשפטים.</If>}
        />
        <If name="recognised"><Recognised sourceUrl={mark('sourceUrl')} /></If>
      </>
    ),
    Bottom: () => (
      <If name="found"><OriginalFiles /><FileAttribution sourceUrl={mark('sourceUrl')} sourceName={mark('sourceName')}>
        {' '}הנוסח בשפות האחרות, אם פורסם, נמצא בקובץ.
      </FileAttribution></If>
    ),
  },
};
