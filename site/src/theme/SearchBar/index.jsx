import React from 'react';
import SearchBox from '../../components/SearchBox';
import styles from '../../components/search.module.css';

export default function SearchBar() {
  return <SearchBox className={styles.navbarBox} />;
}
