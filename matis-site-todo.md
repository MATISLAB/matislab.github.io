# MATIS Lab Website: To-Do (Google visibility, social previews, PI attribution)

Site: https://matislab.github.io/ (Astro on GitHub Pages)
Update every URL below if your final domain differs.

---

## 0. Goals

1. Show "led by Prof. Bhaswar Chakrabarti" in the right places.
2. Make link previews (LinkedIn, WhatsApp, Slack, X) show a picture.
3. Get the site indexed and ranking on Google, first for the lab name, then for model and simulation topics.

---

## 1. PI attribution ("under Bhaswar Chakrabarti")

First verify his exact title and preferred wording on his IIT Madras faculty page, and get his OK. Replace "Prof." below if needed.

| Where | Text | Priority |
|---|---|---|
| Hero, next to or under the department line | `Led by Prof. Bhaswar Chakrabarti · Department of Electrical Engineering, IIT Madras` (link his name to his faculty page) | High |
| Footer | `MATIS Laboratory · Principal Investigator: Prof. Bhaswar Chakrabarti · Dept. of Electrical Engineering · IIT Madras` | High |
| Research page, top block | A short "Principal Investigator" block with name, title and link | Medium |
| Models and Publications pages | Optional line such as "Developed under the guidance of Prof. Bhaswar Chakrabarti" | Low |
| Meta description and JSON-LD | See sections 3 and 4 | High for Google |

Checklist:
- [ ] Confirm exact title and wording
- [ ] Hero line added and linked
- [ ] Footer updated
- [ ] Research page PI block added
- [ ] Name added to meta description and JSON-LD

---

## 2. Social link previews (Open Graph)

Open Graph (OG) tags control the preview card when a link is shared. Currently missing: `og:image`.

Tasks:
- [ ] Create a preview image: **1200 × 630 px**, PNG or JPG, under 1 MB. Suggested content: the electroforming hero (TiN/HfO₂/Pt filament), "MATIS Lab" and "IIT Madras" in large text. Keep text big and centered, since platforms crop edges.
- [ ] Save it as `public/og-image.png`
- [ ] Add the tags through the shared SEO component (section 5)
- [ ] Test with https://www.opengraph.xyz/ and the LinkedIn Post Inspector
- [ ] Note: platforms cache previews, so re-scrape after changes

---

## 3. Google indexing and ranking

OG tags do not affect Google ranking. These steps do.

### 3.1 Search Console (do first)
- [ ] Go to https://search.google.com/search-console
- [ ] Add property: URL prefix `https://matislab.github.io/`
- [ ] Verify with the HTML meta tag or HTML file Google gives you (easiest on GitHub Pages)
- [ ] Submit the sitemap: `https://matislab.github.io/sitemap-index.xml`
- [ ] URL Inspection on the home page, then "Request indexing"
- [ ] Repeat for `/models`, `/resources`, `/research`, `/publications`, `/equipment`

### 3.2 Sitemap and robots.txt

```bash
npx astro add sitemap
```

`astro.config.mjs`:

```js
import { defineConfig } from 'astro/config';
import sitemap from '@astrojs/sitemap';

export default defineConfig({
  site: 'https://matislab.github.io',
  integrations: [sitemap()],
});
```

`public/robots.txt`:

```
User-agent: *
Allow: /

Sitemap: https://matislab.github.io/sitemap-index.xml
```

Checklist:
- [ ] Sitemap plugin installed and `site` set
- [ ] `robots.txt` added
- [ ] After deploy, open `/sitemap-index.xml` and confirm it loads

### 3.3 Unique titles and descriptions per page

Titles around 50-60 characters, descriptions around 150 characters. Suggested starting points:

| Page | Title | Description |
|---|---|---|
| Home | MATIS Lab, IIT Madras: RRAM, FeFET and Oxide Device Models | MATIS Lab at IIT Madras, led by Prof. Bhaswar Chakrabarti: open compact models, ngspice and Keysight ADS simulation code, and cleanroom guides for RRAM, FeFET and oxide-semiconductor devices. |
| Models | Compact Models (Verilog-A) for RRAM, FeFET, AOS FET \| MATIS Lab | Verilog-A compact models for HfO₂₋ₓ RRAM, HZO FeFET and AOS FETs, fitted for ngspice/OSDI and Keysight ADS. |
| Resources | Simulation Guides: OpenVAF, OSDI, Keysight ADS \| MATIS Lab | Step-by-step OpenVAF/OSDI compilation and Keysight ADS transient setup guides from MATIS Lab, IIT Madras. |
| Research | Research \| MATIS Lab IIT Madras | Materials and devices, neuromorphic circuits and multi-scale Ginestra-to-circuit modeling at IIT Madras. |
| Publications | Publications \| MATIS Lab IIT Madras | Journal articles and conference proceedings from MATIS Lab, IIT Madras. |
| Equipment | Equipment and Cleanroom \| MATIS Lab IIT Madras | Cascade 4-probe station, Moorfield nanoPVD-S10A sputterer and MiniLab 060 e-beam evaporator at MATIS Lab. |

Checklist:
- [ ] Every page has its own title and description (no duplicates)
- [ ] Every page has a canonical link
- [ ] Favicon added (Google shows it in mobile results)

### 3.4 Keep content crawlable
- [ ] Key text (model names, guide titles, publication list) is in the static HTML, not only injected by JavaScript
- [ ] Heavy 3D or interactive scenes have real text nearby that describes them
- [ ] Every image has meaningful `alt` text

### 3.5 Backlinks (biggest ranking factor)
- [ ] IIT Madras EE department page or PI's faculty page links to the site
- [ ] GitHub org profile (MATISLAB) and repo READMEs link to the site
- [ ] Paper PDFs, Google Scholar and ResearchGate profiles link to the site
- [ ] Collaborators' lab pages link to the site

### 3.6 Realistic timeline
- Exact name search ("MATIS Lab IIT Madras"): usually days to a few weeks after indexing
- Topic searches ("RRAM Verilog-A model ngspice"): slower, depends on backlinks and content quality

---

## 4. Structured data (JSON-LD)

Add to the home page `<head>`. Use `"employee"` unless he founded the lab, in which case use `"founder"`.

```json
{
  "@context": "https://schema.org",
  "@type": "ResearchOrganization",
  "name": "MATIS Lab",
  "alternateName": "Materials and Advanced Technologies for Integrated Systems",
  "url": "https://matislab.github.io/",
  "parentOrganization": {
    "@type": "CollegeOrUniversity",
    "name": "Indian Institute of Technology Madras"
  },
  "employee": {
    "@type": "Person",
    "name": "Bhaswar Chakrabarti",
    "jobTitle": "Principal Investigator"
  },
  "sameAs": ["https://github.com/MATISLAB"]
}
```

Checklist:
- [ ] JSON-LD added to the home page
- [ ] Validated at https://validator.schema.org/

---

## 5. Shared SEO component (Astro)

Create `src/components/SEO.astro`:

```astro
---
interface Props {
  title: string;
  description: string;
  image?: string;
  imageAlt?: string;
  type?: 'website' | 'article';
  noindex?: boolean;
  jsonLd?: Record<string, unknown>;
}

const {
  title,
  description,
  image = '/og-image.png',
  imageAlt = 'MATIS Lab, IIT Madras: TiN/HfO2/Pt RRAM filament and lab name',
  type = 'website',
  noindex = false,
  jsonLd,
} = Astro.props;

const canonicalURL = new URL(Astro.url.pathname, Astro.site);
const imageURL = new URL(image, Astro.site);
---

<title>{title}</title>
<meta name="description" content={description} />
<link rel="canonical" href={canonicalURL} />
<link rel="icon" href="/favicon.svg" type="image/svg+xml" />
{noindex && <meta name="robots" content="noindex" />}

<meta property="og:site_name" content="MATIS Lab, IIT Madras" />
<meta property="og:type" content={type} />
<meta property="og:title" content={title} />
<meta property="og:description" content={description} />
<meta property="og:url" content={canonicalURL} />
<meta property="og:image" content={imageURL} />
<meta property="og:image:width" content="1200" />
<meta property="og:image:height" content="630" />
<meta property="og:image:alt" content={imageAlt} />

<meta name="twitter:card" content="summary_large_image" />
<meta name="twitter:title" content={title} />
<meta name="twitter:description" content={description} />
<meta name="twitter:image" content={imageURL} />

{jsonLd && <script type="application/ld+json" set:html={JSON.stringify(jsonLd)} />}
```

Use it in each layout or page `<head>`:

```astro
---
import SEO from '../components/SEO.astro';

const orgJsonLd = {
  '@context': 'https://schema.org',
  '@type': 'ResearchOrganization',
  name: 'MATIS Lab',
  alternateName: 'Materials and Advanced Technologies for Integrated Systems',
  url: 'https://matislab.github.io/',
  parentOrganization: {
    '@type': 'CollegeOrUniversity',
    name: 'Indian Institute of Technology Madras',
  },
  employee: {
    '@type': 'Person',
    name: 'Bhaswar Chakrabarti',
    jobTitle: 'Principal Investigator',
  },
  sameAs: ['https://github.com/MATISLAB'],
};
---

<head>
  <meta charset="utf-8" />
  <meta name="viewport" content="width=device-width, initial-scale=1, viewport-fit=cover" />
  <SEO
    title="MATIS Lab, IIT Madras: RRAM, FeFET and Oxide Device Models"
    description="MATIS Lab at IIT Madras, led by Prof. Bhaswar Chakrabarti: open compact models, ngspice and Keysight ADS simulation code, and cleanroom guides for RRAM, FeFET and oxide-semiconductor devices."
    jsonLd={orgJsonLd}
  />
</head>
```

Checklist:
- [ ] Component created
- [ ] Used in the shared layout, with props passed per page
- [ ] Old duplicate `<title>` and meta tags removed

---

## 6. Other improvements

- [ ] Add a contact route (for example an email link in the footer or a short Contact section on the Research page)
- [ ] Add a small news/updates strip on the home page so it shows the lab is active
- [ ] Test the interactive demos on a phone and low-end laptop
- [ ] Respect `prefers-reduced-motion` for scroll and 3D animations
- [ ] Keep the skip-to-content link and keyboard search (⌘K) working after changes

---

## 7. Master checklist (in order)

1. [ ] Confirm PI title and wording with him
2. [ ] Add PI attribution (hero, footer, Research page)
3. [ ] Create `og-image.png` (1200 × 630)
4. [ ] Build and use `SEO.astro` on all pages
5. [ ] Add sitemap, `robots.txt` and the `site` URL in the Astro config
6. [ ] Add JSON-LD to the home page
7. [ ] Deploy to GitHub Pages
8. [ ] Verify in Search Console and submit the sitemap
9. [ ] Request indexing for the main pages
10. [ ] Test previews (opengraph.xyz, LinkedIn Post Inspector) and structured data (validator.schema.org)
11. [ ] Ask for backlinks (department page, GitHub org, papers, collaborators)
12. [ ] Recheck Search Console after 1-2 weeks

---

## 8. Test tools

- Open Graph preview: https://www.opengraph.xyz/
- LinkedIn Post Inspector: https://www.linkedin.com/post-inspector/
- Structured data: https://validator.schema.org/
- Google Rich Results Test: https://search.google.com/test/rich-results
- Search Console: https://search.google.com/search-console
