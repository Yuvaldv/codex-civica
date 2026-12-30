import React from 'react';
import AccessibilityWidget from '../../components/AccessibilityWidget';
import CookieNotice from '../../components/CookieNotice';

// Docusaurus wraps every page in this component.
export default function Root({children}) {
  return <>{children}<CookieNotice /><AccessibilityWidget /></>;
}
