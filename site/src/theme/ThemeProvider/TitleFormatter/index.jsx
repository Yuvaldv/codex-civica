import React from 'react';
import {TitleFormatterProvider} from '@docusaurus/theme-common/internal';
import {withSite} from '../../../../scripts/titles';

// A mark is filled in with the whole title by scripts/text-pages.js.
const formatter = ({title, siteTitle}) => (!title ? siteTitle : title.startsWith('@@') ? title : withSite(title, siteTitle));

export default function ThemeProviderTitleFormatter({children}) {
  return <TitleFormatterProvider formatter={formatter}>{children}</TitleFormatterProvider>;
}
