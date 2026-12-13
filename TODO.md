# colinde.net — what's left

State as of 2026-12-13: 34 carols (11 Mănăstirea Cămârzani, 23 Ștefan Hrușcă,
"Crăciunul cu Hrușcă"), one page per recording (`/<artist>-<song>/`), the
shuffle player on the homepage, the A–Z list (`/colinde/`) and an About page
(`/despre/`). No lyrics yet, but every recording with an artist is indexed and
in the sitemap (`partials/indexing.html`): 37 URLs.

## SEO

The same low-authority plan as manastiri.net's TODO.md (easiest keywords
first, move up a band only once those win, link new pages from pages that
already rank). Two things are different here:

- **The season.** Searches for carols peak from late November to early
  January and are near zero the rest of the year. A new domain takes days to
  weeks to be crawled and indexed, so this season mostly lays the groundwork;
  the payoff is December 2027. Everything for next season has to be live and
  indexed by October 2027.
- **The content is the lyrics.** People search for "<colindă> versuri" far
  more than for a recording. A page with a player and a title is thin; a page
  with the full lyrics (checked by hand, not raw Whisper) is what ranks.

### Step 0: launch basics

- [x] Logo and favicons (`static/`).
- [x] About page (`content/despre/_index.md`), linked from the footer.
- [x] Canonical, meta description, `robots.txt` with the sitemap,
      `MusicRecording` JSON-LD on every song page.
- [ ] Search Console: add the domain property (DNS TXT record in Cloudflare),
      submit `https://colinde.net/sitemap.xml`, note the baseline.
- [ ] Bing Webmaster Tools: import from Search Console (Bing also feeds
      DuckDuckGo and ChatGPT search).
- [x] AboutPage JSON-LD on `/despre/`, `WebSite` + `Organization` on the
      homepage (`partials/organization_jsonld.html`); song pages are
      `isPartOf` the WebSite (was a made-up "Colinde" album).
- [x] Song pages indexed without lyrics (they have an artist), all in the
      sitemap.
- [x] Share previews (Open Graph) on every page, `twitter:card`, and
      BreadcrumbList JSON-LD (`partials/og_section.html`,
      `partials/breadcrumbs_jsonld.html`).
- [ ] Server: `absolute_redirect off;` in the nginx server block
      (`/colinde` → `http://colinde.net/colinde/` today: an extra hop through
      http).
- [ ] Dates only move with real changes (`date` / `updated` by hand).

### Step 1: lyrics (unblocks indexing)

- [ ] `uv run transcribe.py --all`, then correct every transcript by hand
      against the recording (Whisper on sung Romanian is a draft, not a text).
      A page leaves `noindex` and enters the sitemap as soon as it has real
      body text.
- [ ] Decide first: lyrics per recording or per carol (step 3). Four carols
      already exist twice (Trei păstori, Deschide ușa creștine, Pe strada din
      Viflaim, Când fost-a prunc micuț Iisus/Isus).

### Step 2: keyword data (in Romanian)

The data is **keywords.tsv** (one row per keyword, de-duplicated; merge a
paste with `python3 keywords.py add "<seed>" < paste.txt`), the log of pastes
and the takeaways are in **KEYWORDS.md**. After each paste: merge it, log it,
update the takeaways, then this step's direction.

- [x] First seeds (2026-12-13): colinde, colinde versuri, colinde vechi,
      colinde hrusca, colinde stefan hrusca, and the first 500 "colind" rows
      sorted by KD (578 keywords).
- [x] Direction (2026-12-13), easiest big wins first:
      1. the homepage's head title says "radio colinde" (~7,000 / KD 9–14);
      2. lyrics for the carols we have that people search for (Florile dalbe,
         O ce veste minunată, Steaua sus răsare, Măruț mărgăritar, Deschide
         ușa creștine; step 1);
      3. a Ștefan Hrușcă page (~7,000 / KD 25–30; step 4);
      4. a "Colinde versuri" page linking every carol with lyrics (~9,000 /
         KD 14–22), once there are some;
      5. an article on the custom, "Colindatul de Crăciun" (colindat de
         craciun 33,100 / 24, cand se merge cu colindul 1,000 / 12; step 6);
      6. carols we don't have, by demand (vin / iată vin colindători, colindăm
         colindăm iarna, am plecat să colindăm, am pornit cu colindatul, după
         datini colindăm, bună dimineața la Moș Ajun...), each only with a
         recording we may use.
      Cheap extras found in the KD-sorted rows (KD 8–22, no recording
      needed):
      - public-domain poems: Eminescu's "Colinde, colinde" (~800 / KD 8–14),
        Coșbuc's "Colindătorii" (~280 / KD 11–14);
      - "Colind sau colindă?" (~1,000 / KD 10–22);
      - a "când se merge cu colindul" section in the custom article (~3,800
        over 23 question variants / KD 10–21).
- [ ] Next seeds: each of our 34 titles + "versuri" (one Keyword Overview
      paste, up to 100), radio colinde, colinde mp3, colinde online, colinde
      de anul nou, colinde bisericesti / la manastire, colindat (the custom).
- [ ] Check which carol Hrușcă's "Florile dalbe" and "Măruț, mărgăritar" are
      ("Am plecat să colindăm" / "Noi umblăm să colindăm"?): it decides which
      searches those pages target (KEYWORDS.md, takeaways).

### Step 3: one page per question (no cannibalisation)

- [ ] Two recordings of the same carol must not compete for "<titlu>
      versuri". Likely shape (confirm with step 2): one page per carol
      (`/trei-pastori/`: the lyrics once, every recording of it, a short
      intro), and the recording pages keep artist searches ("stefan hrusca
      trei pastori") and link to the carol page.
- [x] Homepage head title: "Radio Colinde – colinde românești online,
      gratuit" (`extra.seo_title` in `content/_index.md`; H1 stays "Colinde").
- [x] Recording pages: "Trei păstori – Ștefan Hrușcă (colind, MP3)",
      switching to "(versuri, MP3)" by itself once a page has lyrics; the
      artist is also in the meta description and `og:title`.
- [x] List: "Lista de colinde românești, de la A la Z | Colinde"; About:
      "Despre colinde.net" (`extra.seo_title`, the H1s are unchanged).
- [ ] Carol pages (once they exist): "Trei păstori – versuri și audio".

### Step 4: artist and album pages

- [ ] One page per artist (`/stefan-hrusca/`): a short written intro, the
      recordings, linked from each recording page and from `/despre/`.
      Confirmed (2026-12-13): "colinde hrusca" 3,600 / 30 and its variants,
      ~7,000 / KD 25–30 together (KEYWORDS.md). Head title "Colinde Ștefan
      Hrușcă"; skip the colaj / youtube variants.
- [ ] Album pages only where people search for the album ("craciunul cu
      hrusca").

### Step 5: internal links

- [ ] Every song page links to its artist page, its carol page, and 2–3
      related carols.
- [ ] The A–Z list links carol pages once they exist.
- [x] The homepage has a short crawlable intro (`content/_index.md`): what
      the site is, links to the list and About.
- [ ] Extend the intro once artist / carol pages exist: link the artists and
      the most searched carols.

### Step 6: topic lists

- [ ] "Colinde versuri": every carol with lyrics (~9,000 / KD 14–22).
- [ ] Article "Colindatul de Crăciun": when carolers go, what is sung, the
      star, the goat (colindat de craciun 33,100 / 24, cand se merge cu
      colindul 1,000 / 12, stea de colind 880 / 22), linking the carols.
- [ ] "Colinde vechi" (3,600 / 29, versuri 590 / 14).
- [ ] Only with a written intro and only where step 2 shows demand, later:
      "colinde pentru copii" (4,400 / 38: harder), "colinde de Anul Nou"
      (480 / 26; Plugușorul, Sorcova), "colinde bisericești" / "colinde la
      mănăstire".

### Step 7: the loop

- [ ] Weekly in season (Nov–Jan), monthly otherwise: one batch of carols from
      the lowest band left, with checked lyrics, linked from related pages.
- [ ] Search Console at ~2 and ~8 weeks after each batch:
      - page 1 → move up a band;
      - indexed but stuck around positions 20–50 → longer-tail angles (mp3,
        artist + title, "colind vechi");
      - crawled, not indexed → quality: checked lyrics, a written intro.
- [ ] Backlinks: our own sites (populara.net, manastiri.net: Christmas at the
      monasteries ↔ the Mănăstirea Cămârzani recordings), parish sites,
      school / kindergarten pages that list carols for children.

### Risks

- [ ] Rights: the recordings come from YouTube, including a commercial album.
      A takedown notice (DMCA) removes the page from Google too. Prefer
      recordings with permission or clearly free ones; the lyrics of
      traditional carols are not the issue.
