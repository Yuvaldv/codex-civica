import React from 'react';
import LawDatePicker from '../../components/LawDatePicker';
import SearchBox from '../../components/SearchBox';
import styles from '../../components/search.module.css';

// Beside the search stands the day whose wording is shown: both are in the top bar of every page.
export default function SearchBar() {
  return <div className={styles.navbarTools}><LawDatePicker /><SearchBox className={styles.navbarBox} /></div>;
}
