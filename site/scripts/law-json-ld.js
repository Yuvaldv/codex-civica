// What search engines are told about one law, regulation or bylaw (schema.org/Legislation).
'use strict';

const day = value => (value ? new Date(value).toISOString().slice(0, 10) : undefined);

module.exports = function lawJsonLd({law, frontMatter, country, id, url}) {
  const {law_id, register_id, title_he, long_title, publication_date, enactment_date, source_url,
    source_revised_at, source_licence} = frontMatter;
  // JSON.stringify leaves out whatever is undefined.
  return {
    '@context': 'https://schema.org',
    '@type': 'Legislation',
    name: law.name,
    alternateName: (title_he !== law.name && title_he) || long_title,
    description: law.description,
    legislationIdentifier: String(law_id || register_id || id),
    legislationType: law.kind,
    legislationDate: day(publication_date || enactment_date),
    legislationJurisdiction: law.authority
      ? {'@type': 'AdministrativeArea', name: law.authority, containedInPlace: {'@type': 'Country', name: country.jsonLdCountryName}}
      : {'@type': 'Country', name: country.jsonLdCountryName},
    legislationLegalForce: law.ended ? 'https://schema.org/NotInForce' : law.notYet
      ? `https://schema.org/${law.notYet.partly ? 'PartiallyInForce' : 'NotInForce'}`
      : law.status === 'תקף' ? 'https://schema.org/InForce' : undefined,
    about: law.category || undefined,
    dateModified: day(source_revised_at),
    isBasedOn: source_url,
    license: source_licence === 'CC BY-SA 4.0'
      ? 'https://creativecommons.org/licenses/by-sa/4.0/'
      : country.key === 'england'
        ? 'https://www.nationalarchives.gov.uk/doc/open-government-licence/version/3/'
        : undefined,
    isAccessibleForFree: true,
    inLanguage: country.lang,
    url,
  };
};
