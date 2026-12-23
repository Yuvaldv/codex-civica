import React from 'react';
import Html from '@theme-original/DocSidebarItem/Html';
import LawList from '../../../components/LawList';

export default function DocSidebarItemHtml(props) {
  if (props.item.customProps?.lawList) {
    // A "link" click also closes the drawer on mobile.
    return <LawList onNavigate={() => props.onItemClick?.({type: 'link'})} />;
  }
  return <Html {...props} />;
}
