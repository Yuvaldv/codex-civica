import React from 'react';

// The marks that scripts/text-pages.js fills in; they are described there.
export const mark = name => `@@${name}@@`;
export const If = ({name, children}) => <>{`@@if ${name}@@`}{children}{`@@end ${name}@@`}</>;
