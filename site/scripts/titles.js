// The title of a page in the browser and in search results. It is the name of the text, and only where another text has the
// same name also what tells the two apart, such as the year. The heading of the page stays as the source has it.
'use strict';

const LONG = 45; // longer titles go without the name of the site: search engines show about 60 letters, and name the site by themselves

const withSite = (title, site) => (title === site || title.length > LONG ? title : `${title} | ${site}`);

/** texts: [{id, name, law, data}]; apart: functions of a text, from the best; lawNames: a Set. Returns id -> title. */
function titlesOf(texts, {apart = [], apartFromLaw}, lawNames) {
  const byName = new Map();
  for (const text of texts) byName.set(text.name, [...(byName.get(text.name) ?? []), text]);
  const titles = new Map();
  for (const [name, same] of byName) {
    // The first thing that all of them have and no two share; otherwise the best that each has alone.
    const values = apart.map(of => same.map(of));
    const alone = (list, i) => list[i] && list.filter(v => v === list[i]).length === 1;
    const whole = values.find(list => list.every((_, i) => alone(list, i)));
    same.forEach(({id}, i) => {
      const mark = same.length > 1 ? (whole ?? values.find(list => alone(list, i)))?.[i] : lawNames.has(name) && apartFromLaw;
      titles.set(id, mark ? `${name} (${mark})` : name);
    });
  }
  return titles;
}

module.exports = {withSite, titlesOf};
