import React from 'react';
import Navbar from '@theme-original/Navbar';
import LawAtDate from '../../components/LawAtDate';

export default function NavbarWrapper(props) {
  return <><Navbar {...props} /><LawAtDate /></>;
}
