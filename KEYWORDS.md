# colinde.net — keyword data

The keyword database is **`keywords.tsv`**: one row per keyword (exact
spelling), with its volume, KD and intent from the newest paste, every paste
it came from, and when it was first and last seen. Semrush (free), Keyword
Magic Tool, RO database, seeds without diacritics.

Volumes are monthly averages over the year: in season (Nov–Jan) traffic is
several times higher, the rest of the year near zero. KD is Semrush's
difficulty (0–100); for a new domain, aim under ~20 first, then ~20–30.

**Adding a paste:** save it to a file, then

```bash
python3 keywords.py add "<seed>" < paste.txt   # merge (de-duplicates)
python3 keywords.py stats                      # totals per KD band / seed
python3 keywords.py list --max-kd 15 --min-vol 100
python3 keywords.py list --grep versuri --by-kd --md
```

then add a line to the log below, and update the takeaways and TODO.md
(step 2) with what changed.

## Log

| date | seed | rows | new |
|---|---|---:|---:|
| 2026-12-13 | colinde | 100 | 100 |
| 2026-12-13 | colinde versuri | 100 | 77 |
| 2026-12-13 | colinde vechi | 13 | 11 |
| 2026-12-13 | colinde hrusca | 19 | 15 |
| 2026-12-13 | colinde stefan hrusca | 8 | 0 |
| 2026-12-13 | colind (by KD 0–26): the first 500 rows sorted by KD | 500 | 375 |
| 2026-12-13 | colinde vechi (again, sorted by KD) | 13 | 0 |

Database: 578 keywords. By KD band (keywords / searches a month): 0–14: 140 /
23,720; 15–19: 123 / 23,460; 20–24: 102 / 55,970; 25–29: 185 / 84,360; 30+:
28 / 76,170.

## Takeaways (updated 2026-12-13)

What the data says, cluster by cluster (volume / KD; volumes overlap, so the
cluster totals are rough):

- **Radio: the easiest big cluster, and the homepage already is one.** radio
  colinde 2,900 / 11, colinde radio 2,900 / 14, radio colinde romanesti 880 / 9,
  radio colinde online 590 / 11, radio online colinde 260 / 10, radio colinde
  de craciun 210 / 9: ~8,500 over 15 variants, almost all KD 9–18. The
  homepage's head title should say "radio colinde" (the H1 can stay
  "Colinde"). Skip the station names (magic fm, hot, sun).
- **Ștefan Hrușcă: a page of his own.** colinde hrusca 3,600 / 30, hrusca
  colinde 880 / 27, colinde de craciun hrusca 590 / 26, colinde stefan hrusca
  590 / 26, ștefan hrușcă colinde 590 / 26, colinde cu hrusca 390 / 26, colinde
  romanesti hrusca 390 / 26, stefan hrusca colinde 390 / 26: ~7,000 at KD
  25–30. We have 23 of his recordings. The "colaj" and "youtube" variants
  (50–140) want a YouTube video: skip.
- **Lyrics in general: a "colinde versuri" page.** colinde versuri 4,400 / 22,
  colinde de crăciun versuri 1,600 / 18, versuri colinde 1,000 / 14, colinde
  pentru copii versuri 1,000 / 18, colinde vechi versuri 590 / 14, colinde
  versuri scurte 390 / 14, colinde romanesti versuri 320 / 14, colinde
  crestine versuri 260 / 14: ~9,000 at KD 14–22. Needs the lyrics first.
- **Lyrics of single carols: KD 10–28, the long tail.** Ones we already have
  recordings of:
  - Florile dalbe: florile dalbe colind 480 / 27, colinda florile dalbe
    390 / 23, florile dalbe colind versuri 110 / 12, colind florile dalbe
    versuri 70 / 12 (+ the "iata vin colindatori florile dalbe" and "am plecat
    sa colindam florile dalbe" rows: check which carol Hrușcă's "Florile
    dalbe" is; if it is "Am plecat să colindăm", that page also targets am
    plecat sa colindam versuri 1,300 / 16);
  - Măruț, mărgăritar: noi umblam sa colindam marut margaritar versuri
    90 / 24, colinda marut margaritar versuri 50 / 13 (check whether "noi
    umblam sa colindam versuri" 1,000 / 17 is the same carol);
  - O, ce veste minunată: o ce veste minunată versuri colind 320 / 25, colinda
    o ce veste minunata versuri 90 / 18;
  - Steaua sus răsare: steaua colind 720 / 28, steaua colind versuri 110 / 17,
    colinda steaua sus rasare versuri 90 / 21;
  - Deschide ușa, creștine: colinda deschide usa crestine versuri 70 / 24.
  The other 29 of ours have no rows yet: pull them as seeds.
- **Carols we don't have, with demand:** vin colindatorii versuri 2,900 / 15 +
  iata vin colindatori (versuri) 2,900 / 28 + 1,900 / 17 (one carol);
  colindam colindam iarna (versuri) 2,400 / 23 + 1,000 / 20; am plecat sa
  colindam versuri 1,300 / 16; am pornit cu colindatul (versuri) 2,400 / 28 +
  1,000 / 26; colinda craciunului versuri 1,000 / 18; colindita (versuri)
  1,600 / 24 + 880 / 14; colindul colindelor versuri 480 / 16; capra colind
  versuri 480 / 20; dupa datin colindam 480 / 12. Each needs a recording we may
  use, and lyrics.
- **"Colinde vechi"**: 3,600 / 29, versuri 590 / 14; the variants are small
  (≤ 170). A topic list once there are lyrics: most of ours are old carols.
- **Informational, about the custom (an article, not a carol):** colindat de
  craciun 33,100 / 24 (!), cand se merge cu colindul 1,000 / 12, stea de colind
  880 / 22, colindatori 590 / 29. One well-written article ("Colindatul de
  Crăciun: când se merge, ce se cântă, steaua, capra") could take the biggest
  search in the whole set, and links to the carols.
- **Questions about when (one article, or a section of the custom one):** cand
  se merge cu colindul 1,000 / 12, pe ce data se merge cu colindul 260 / 14,
  cand se colinda 320 / 21, cand se colinda de craciun 260 / 18, de cand se
  asculta colinde 170 / 11, cand incep colindele 110 / 14, ce colinde se
  canta pe 24 decembrie 110 / 14, cu ce colind se merge pe 27 decembrie
  110 / 18, avem voie la colindat 110 / 14: ~3,800 over 23 variants, KD 10–21.
- **Poems, public domain, the cheapest pages there are:** Eminescu's
  "Colinde, colinde" (colinde colinde de mihai eminescu 480 / 14, + versuri
  110 / 12, poezia… 50 / 8: ~800, KD 8–14) and Coșbuc's "Colindătorii"
  (colindatorii de george cosbuc 210 / 11, + 70 / 14). Radu Gyr's "Colind
  ceresc" (320 / 26) is not public domain yet (d. 1975): skip the text.
- **"Colind sau colindă?" (grammar, an FAQ or a short page):** colind sau
  colinda 140 / 10, colinda sau colind 110 / 11, colinzi sau colinde
  170 / 17, colinde sau colinzi 210 / 18, plus colind / colinda / colinde dex
  140 / 22 each: ~1,000, KD 10–22.
- **The objects of the custom (for the custom article):** stea de colind
  880 / 22, stea de colindat 880 / 25, stea pentru colindat 260 / 24, colindul
  steaua 210 / 20 (~4,000); capra colind 1,000 / 26, capra de colindat
  260 / 26, colind capra 210 / 23, colindat cu ursul 90 / 25 (~2,600); traista
  de colindat 70 / 5, toba colindat 90 / 7. The "de vanzare" rows are
  shoppers: skip.
- **More carols we don't have, low KD:** dupa datini colindam (480 / 12,
  260 / 14, versuri 320 / 22: ~1,000), buna dimineata la mos ajun (versuri
  320 / 14, buna dimineata colind 320 / 22: ~900), mai e vreme de colinde
  versuri 210 / 14, sus la poarta raiului 70 / 11. And the saints' days, small
  but early in the season: colind sf andrei 170 / 15, colindul sf andrei
  210 / 22, colinda sf nicolae 260 / 15, colindul sf nicolae 260 / 15.
- **Ours, by title:** trei pastori colind 70 / 13, trei crai de la rasarit
  colind 90 / 25, colo sus pe langa luna colind 40 / 22, viflaime viflaime
  colinda 50 / 25, versuri colind steaua sus rasare 50 / 14. Small: our
  titles' searches still need their own seeds.
- **Download:** colinde download 140 / 14, download colinde 140 / 24,
  download colinde de craciun 90 / 16, descarca colinde gratis mp3 40 / 2
  (~540). Every song page already offers the MP3: say "descarcă MP3" in the
  titles / descriptions.
- **Head terms, later:** colinde 27,100 / 27, colinde de crăciun 33,100 / 42,
  colinde romanesti 9,900 / 35, colinde traditionale 2,400 / 36, colinde
  crestine 2,900 / 28. The homepage, once the site has authority.
- **Harder or not ours:** colinde pentru copii 4,400 / 38 and copii 1,900 / 31
  (a list later, with recordings for children); other artists (Fuego, Tronos,
  Georgiana Lobonț, Paula Seling, Năstăcuța Iuga, Ghiță Munteanu...:
  navigational, their own videos); "altfel de colind" 2,400 (a modern song,
  not traditional); youtube / colaj / karaoke / negativ variants; sheet music
  and chords (partituri, acorduri, tab, pian, chitara: ~2,400, but we have
  none); concerts; colinde in engleza / germana / franceza, indiene;
  drawings and pictures (desene, imagini, poze cu colindatori).
