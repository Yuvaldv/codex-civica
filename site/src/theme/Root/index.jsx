import React from 'react';
import AccessibilityWidget from '../../components/AccessibilityWidget';

// Docusaurus wraps every page in this component.
export default function Root({children}) {
  return <>{children}<AccessibilityWidget /></>;
}
