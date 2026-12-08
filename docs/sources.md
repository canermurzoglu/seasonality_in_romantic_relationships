# Data sources and provenance

Every external value in `config/` is listed here with where it came from and when.

## Google search share (countries.yaml → `google_share_pct`)

StatCounter Global Stats, "Search Engine Market Share", all platforms, **September 2026**
(latest full month shown), accessed **2026-10-18**. One month, not a 12-month average: the
public page shows only the latest month. Open item: replace with a 12-month average from the
StatCounter CSV export (it only affects the `low` flag of TR and JP, which were kept anyway).

| ISO2 | Google % | URL |
|---|---|---|
| DE | 87.84 | https://gs.statcounter.com/search-engine-market-share/all/germany |
| NL | 89.14 | https://gs.statcounter.com/search-engine-market-share/all/netherlands |
| GB | 91.39 | https://gs.statcounter.com/search-engine-market-share/all/united-kingdom |
| US | 85.19 | https://gs.statcounter.com/search-engine-market-share/all/united-states-of-america |
| PL | 89.56 | https://gs.statcounter.com/search-engine-market-share/all/poland |
| BR | 88.41 | https://gs.statcounter.com/search-engine-market-share/all/brazil |
| AR | 93.82 | https://gs.statcounter.com/search-engine-market-share/all/argentina |
| AU | 87.90 | https://gs.statcounter.com/search-engine-market-share/all/australia |
| ZA | 91.75 | https://gs.statcounter.com/search-engine-market-share/all/south-africa |
| TR | 73.42 | https://gs.statcounter.com/search-engine-market-share/all/turkey |
| EG | 96.41 | https://gs.statcounter.com/search-engine-market-share/all/egypt |
| ID | 92.26 | https://gs.statcounter.com/search-engine-market-share/all/indonesia |
| IN | 96.63 | https://gs.statcounter.com/search-engine-market-share/all/india |
| JP | 59.27 | https://gs.statcounter.com/search-engine-market-share/all/japan (Bing 31.41%) |

Flag rule: `ok` if share ≥ `settings.quality.min_google_share_pct` (80), else `low`.
Result: TR and JP are `low`. `cuffing validate-config` enforces that the flags match the rule.

## Population centroids (countries.yaml → `lat`, `lon`)

All 14 countries: population-weighted centroid of all populated places with ≥ 15,000
inhabitants in GeoNames `cities15000` (CC BY 4.0, https://download.geonames.org/export/dump/),
downloaded 2026-10-18, excluding city sections and historical places. The
same file gives the 8 weather points per country (largest cities, each weighted by the
population of the cities nearest to it). This replaced the Phase 0 values (US Census Bureau
and Statistics Bureau of Japan official centres; hand-placed approximations for the others),
for one consistent method across countries. Caveat: towns below 15,000
inhabitants are not counted.

## Köppen-Geiger classes (countries.yaml → `koppen`)

The class under which the plurality of the population lives, read off by hand from Beck et al.
(2018), *Present and future Köppen-Geiger climate classification maps at 1-km resolution*,
Scientific Data 5:180214 (CC BY 4.0).

Phase 1 check: Beck et al. (2018) rules applied to 1991–2020 monthly normals from the
Open-Meteo archive (ERA5-based) at the 8 GeoNames weather points per country, weighted by
population → `data/interim/koppen_population_shares.csv`. BR changed Cwa → Aw. US kept as Cfa:
the Open-Meteo grid cell for New York has a coldest-month mean of −0.78 °C, while the NOAA NCEI
1991–2020 normal for Central Park is 33.7 °F (+0.9 °C), i.e. Cfa, not Dfa. IN kept as Cwa: the 8
points miss the Ganges plain.

## Event dates (events.yaml)

| Event | Rule | Source |
|---|---|---|
| Fixed-date events | `fixed` | Gregorian calendar |
| Easter, Carnaval | `easter_offset` | `dateutil.easter` (Western computus) |
| Black Friday | `nth_weekday` | Day after the 4th Thursday of November |
| Ramadan, Eid al-Fitr, Eid al-Adha | `hijri` | `hijridate` (Umm al-Qura; successor of `hijri-converter`) |
| Lunar New Year | `chinese_lunar` | `lunardate` |
| Diwali 2021–2026 | `explicit` | All six dates match `holidays.IN` (holidays 0.106), checked 2026-10-18 |
| School summer break, mid-year break | `by_country` | See "School calendars" below |
| COVID-19 restrictions | `oxcgrt` | OxCGRT Stringency Index, national totals, https://github.com/OxCGRT/covid-policy-dataset (`data/timeseries_indices/OxCGRT_timeseries_StringencyIndex_v1.csv`, CC BY 4.0), downloaded 2026-10-19 to `data/external/oxcgrt/`. Data end 2022-12-31; later weeks are missing (NULL) |

### School calendars (events.yaml → `school_summer_break`, `school_midyear_break`)

Downloaded 2026-10-19. `precision` is recorded per country in the rule.

| Country | Precision | Source |
|---|---|---|
| DE | official_regional | OpenHolidays API (https://openholidaysapi.org/SchoolHolidays), 16 Länder, weighted by Destatis population on 31.12.2025 (Zensus 2022 basis), https://www.destatis.de/DE/Themen/Gesellschaft-Umwelt/Bevoelkerung/Bevoelkerungsstand/Tabellen/bevoelkerung-nichtdeutsch-laender-basis-2022.html (total 83,467,117). Excluded: entries tagged `Exception` (North Sea islands in SH) and MV vocational schools (`DE-MV-BBS`) |
| NL | official_regional | OpenHolidays API, regions noord/midden/zuid (`NL-NO`/`NL-MI`/`NL-ZU`). Weights 0.353/0.374/0.273: GeoNames cities15000 population of the 154 municipalities matched by name to the OpenHolidays 2022 region lists (approximate) |
| PL | official_national | OpenHolidays API (single national summer break) |
| ZA | official_national | OpenHolidays API, "Summer Break" (Dec–Jan) and "Winter Break" (Jun–Jul) |
| TR | official_national | MEB çalışma takvimleri: 2021-22 ends 24 Jun 2022; 2022-23 12 Sep 2022 – 16 Jun 2023; 2023-24 11 Sep 2023 – 14 Jun 2024 (Kırklareli MEB calendar PDF); 2024-25 9 Sep 2024 – 20 Jun 2025; 2025-26 8 Sep 2025 – 26 Jun 2026; 2026-27 starts 14 Sep 2026 (https://www.meb.gov.tr/2026-2027-egitim-ogretim-yili-takvimi-aciklandi/haber/41057/tr) |
| GB | typical | 22 Jul – 2 Sep. England and Wales local authorities (gov.uk school term dates); Scotland (late Jun – mid Aug) not modelled |
| US | typical | 15 Jun – 15 Aug. District-level calendars; Pew Research Center (2023), "Back-to-school dates in the U.S." (most districts start in August) |
| JP | typical | 20 Jul – 31 Aug. Municipal boards of education; Hokkaido and Tohoku have shorter summer breaks |
| EG | typical | 1 Jun – 20 Sep. Ministry of Education; school year starts late September, end varies by level and exams |
| ID | typical | 24 Jun – 14 Jul. Kemendikbud: school year starts mid-July |
| IN | typical | 15 May – 30 Jun. State boards; northern-state summer vacation (southern states earlier) |
| BR | typical | Summer 20 Dec – 5 Feb, mid-year 8–26 Jul. State education secretariats |
| AR | typical | Summer 20 Dec – 28 Feb, mid-year 10–24 Jul. Provincial calendars; 2024 winter break in two blocs, 8–19 and 15–26 Jul (Chequeado, Clarín) |
| AU | typical | Summer 20 Dec – 28 Jan, mid-year 29 Jun – 14 Jul. State education departments; 2024 winter breaks VIC 29 Jun – 14 Jul, NSW 8–19 Jul, QLD 22 Jun – 7 Jul |

## Google Trends API

Access route: **Google Trends Research API v1beta** (`https://trends.googleapis.com`), key in
`.env` as `GOOGLE_TRENDS_API_KEY`. Access is granted by Google on application. 

## Supplementary topic (settings.yaml → `supplementary`)

"Human sexual activity", Knowledge Graph entity `/m/08_4ns`, chosen by hand on 2026-11-10 from
`getTopTopics` responses for the query "sex" in the 11 project languages (de sex, nl seks, en sex,
pl seks, pt sexo, es sexo, tr seks, ar جنس, id seks, hi सेक्स, ja セックス; one representative
country per language as in Phase 1). It was top in DE and PL, second in NL and GB and present
in TR; the other languages returned pornography contexts or other meanings of the word.
Pulled from the Google Trends Research API v1beta for the frozen window.
