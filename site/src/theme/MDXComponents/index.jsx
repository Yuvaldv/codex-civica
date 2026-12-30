import React from 'react';
import MDXComponents from '@theme-original/MDXComponents';
import {FutureNote} from '../../components/ForceStatus';

// The longest laws have thousands of items and headings. The theme writes class="" on every item, and the whole heading
// three times more in the link beside it, which made their pages too heavy for search engines (see scripts/text-pages.js).
const Li = ({className, ...props}) => (className || props.id ? <MDXComponents.li className={className} {...props} /> : <li {...props} />);

export default {...MDXComponents, FutureNote, li: Li};
