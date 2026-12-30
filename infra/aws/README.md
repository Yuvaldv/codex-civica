# The site on AWS

`codex-civica.yaml` is a CloudFormation template (region us-east-1, stack `codex-civica`). It makes a private bucket for
the files, CloudFront with https for codexcivica.org, the records of the domain, and the role that GitHub publishes with.
To change something: edit the file, then CloudFormation, the stack, Update, "Replace existing template", upload it.

Every push to `main` builds the site and publishes it (`.github/workflows/deploy.yml`). No key is kept anywhere.

A page is a file such as `laws/israel/2000450.html`, and its address has no `.html`: the function in the template adds it.
Addresses made as `<name>/index.html` get a copy named `<name>.html` (`site/scripts/short-addresses.js`).

The function also sends every other way of writing an address to the one address of the page, with a 301: `www`, the
CloudFront name, `.html`, `/index.html`, the old `/laws/<number>` and `/codex-civica/`, and `/laws` and the like, which have no page.
