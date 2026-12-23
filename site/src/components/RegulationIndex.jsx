import React from 'react';
import regulations from '../generated/regulationIndex.json';
import {LawGroups} from './LawIndex';

// Every regulation as a plain link, by subject.
export default function RegulationIndex() {
  return <LawGroups laws={regulations} by="category" />;
}
