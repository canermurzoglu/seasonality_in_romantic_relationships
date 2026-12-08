# Findings

**Contents**

1. [Background](#background)
2. [This research](#this-research)
   - [Data](#data)
   - [Method](#method)
   - [Results](#results)
3. [Comparison with the literature](#comparison-with-the-literature)
4. [Limitations](#limitations)
5. [Conclusion](#conclusion)
6. [References](#references)

## Background

This quantitative analysis of seasonality in romantic relationships arose from the question: "Do
romantic relationships follow a seasonal pattern, what factors cause this pattern, and how
influential are they?" The literature supports such a pattern from cultural, biological and
psychological standpoints. However, most of this research does not focus on romantic
relationships as a whole, but on more specific behavioural data points such as attraction, sex,
fertility, marriage and divorce.

The first group of studies (Levin et al., 2002; Markey & Markey, 2013;
Wood et al., 2017) approaches the topic through sexual interest and behaviour. Levin et al. (2002)
examine the seasonality of sexual debut based on Add Health survey data, which they describe as
"... a nationally representative multistage probability-based survey of adolescents in grades
7–12 who attended either public or private high schools in the United States in 1994" (p. 873). They
detected a seasonal cycle with an overall peak in June and noticeable rises in December. The June
peak occurs mostly among adolescents whose first partner was not a romantic partner, while the
December peak is concentrated among those who debuted with a romantic partner. They discuss the
seasonality as a result of cultural and social rather than climatic factors.

Markey and Markey (2013) examined Google keyword searches for pornography, prostitution and
dating sites in the United States between January 2006 and March 2011, and reported a 6-month
cycle (±3–6%) in US searches for sex and mate-seeking, with peaks in winter and early summer,
against control keywords that showed none. They relate their results to earlier research showing
similar seasonal patterns in births, sexually transmitted infections, condom sales and abortions.

Wood et al. (2017) assume the existence of such cycles in human sexuality and conduct their
research to determine whether these cycles are cultural or biological. The paper analyses Google
searches for the keyword "sex" in 129 countries, together with UN birth records and the mood of a
10% sample of tweets. In Christian countries, searches peak at Christmas in both hemispheres,
with no matching peak at the Southern Hemisphere's winter solstice. Birth peaks about nine months
later lined up with the search peaks. In Muslim countries the peaks moved with the lunar calendar
to Eid al-Fitr and Eid al-Adha, and searches dropped sharply during Ramadan. Happier and calmer
collective moods on Twitter also went along with more sex searches. The authors conclude that
culture, rather than biological adaptation to the seasons, mainly drives human sexual cycles.

In a preprint, Symul et al. (2022) combine the sexual activity logged by more than 500,000 users of the
cycle-tracking app Clue between July 2017 and July 2019 with official birth records in six
locations (the UK, France, two regions of Brazil, California and the north-eastern US). Sexual
activity rises around holidays, with the period between Christmas and New Year the most active in
every location, and romantic dates such as Valentine's Day and Brazil's Dia dos Namorados raise it
as well. Modelling births from sexual activity and fertility, they find that birth seasonality is
driven mainly by seasonal fertility, which peaks within a 3–4 month window around the winter
solstice in both hemispheres (October–December in the North, August–September in Brazil). The peak
in sexual activity around the holidays only explains the smaller peaks in the birth curve.

Pawlowski and Sorokowski (2008) analyse seasonal changes in attraction in an experiment in which
114 heterosexual men rated the same pictures of women in five seasons between winter 2004 and
winter 2005. Ratings of body shape and breasts changed seasonally, but ratings of faces did not.
Bodies were rated most attractive in winter and least attractive in the summer months. The
authors explain this by men seeing more women's bodies in the warmer seasons, which may raise
their standards.

Finally, Brines and Serafini, in research reported by the University of Washington (2016), explore
divorce filings in Washington State from 2001 to 2015. In this setting, divorce filings peaked in March and August, after the winter and summer
holidays. The researchers explain this with a "domestic ritual" calendar: people see the holidays
as the wrong time to file, and unhappy couples hope the holidays will fix things.

## This research

Most of the studies above measure one behaviour in one country, or study sexual interest rather
than relationships. The popular idea of a "cuffing season", in which people look for a partner as
the weather turns cold (Theil, 2023), suggests a broader pattern: that interest in forming
relationships, and perhaps in ending them, rises and falls with the seasons. This research tests
that idea directly on search attention. It asks whether interest in **forming** relationships
(dating, crushes, new partners) and in **ending** them (breakups, divorce) follows a seasonal
cycle, and if so, whether the cycle follows the climate or the cultural calendar.

The two explanations make different predictions. If the climate (temperature, daylight) drives the
pattern, it should flip between the hemispheres: a winter peak in Germany in December should
appear in Australia in June. If culture drives it, the pattern should follow the calendar:
Christmas falls in winter in the North and in summer in the South, and Islamic holidays such as
Ramadan move about eleven days earlier every year. The study therefore covers 14 countries chosen
to separate the two: five Northern countries with a Western Christian calendar (Germany, the
Netherlands, the United Kingdom, the United States, Poland), four Southern countries with a
Christian calendar (Brazil, Argentina, Australia, South Africa), three countries with an Islamic
calendar (Turkey, Egypt, Indonesia), India and Japan.

### Data

The data are weekly Google Trends values for 260 weeks, from October 2021 to September 2026.
Instead of keywords, the study uses Google's topics, which group searches about the same subject
across languages, so that "divorce", "Scheidung" and "boşanma" count as the same thing. Besides
the relationship topics, two further groups make the results interpretable: **controls** with
known seasonality show whether the method can find a seasonal pattern at all, and **placebos**,
everyday searches with no reason to be seasonal, show what "no seasonality" looks like (Table 1).

**Table 1. Topics.** Usable series: those meeting the quality rules, out of 14 countries per topic.

| Group | Topics | Usable series |
|---|---|---|
| Formation | online dating, dating app, Tinder, first date, crush, boyfriend, girlfriend, falling in love | 101 of 112 |
| Dissolution | breakup, divorce, divorce lawyer, heartbreak, infidelity, getting over an ex | 69 of 84 |
| Climate controls | ice cream, sunscreen, influenza, air conditioner, swimming pool, space heater | 82 of 84 |
| Calendar controls | Christmas tree, gift ideas, Black Friday, New Year's resolution, calendar | 46 of 70 |
| Placebos | 18 everyday searches, e.g. PDF, printer, email, toothbrush, battery, light bulb | 251 of 252 |

*Source: [phase_1_tables.md](../results/phase_1_tables.md)*

Full topic list: [config/topics.yaml](../config/topics.yaml).

The placebos matter because Google Trends does not report how many people searched for
something, but what share of all searches it made up. When people stop searching for work and
school things during the holidays, every other topic gains share, even if nobody's interest has
changed. Figure 1 shows this: everyday searches drop during the local school summer holidays in
both hemispheres, while relationship searches stay level and therefore look relatively higher.
Everyday searches show how large this generic rhythm is, and a topic only counts as seasonal if
its pattern is clearly larger. Because Google returns a slightly different sample every day, every
series was downloaded on five different days and averaged; 563 of the 616 country–topic series
(91%) met the quality rules.

![Figure 1](../results/figures/paper/fig7_holiday_share.png)

*Figure 1. Average yearly profile of everyday searches (grey), formation (blue) and dissolution
(orange) topics, in % above or below each topic's yearly level, for the Northern and Southern
hemisphere. Shaded: weeks in which more than half of the population is on school summer break.
Everyday searches drop during the holidays; relationship searches do not.*

### Method

Each series was split into a long-term trend and a repeating yearly pattern (a standard seasonal
decomposition, STL; Cleveland et al., 1990). The size of the yearly pattern, the gap between its
highest and lowest week, was compared with the everyday searches of the same country, and a second
test checked that the pattern repeats in every one of the five years, rather than coming from a
single unusual year; the results were corrected for testing many series at once (Benjamini &
Hochberg, 1995). The thresholds and the decision rule were written down and fixed before any
result was computed (pre-registration): the answer would be "seasonal" only if formation or
dissolution topics passed in at least 60% of the countries. After the main result, further
analyses examined the shape of the patterns, the size of short holiday effects, and how robust the
result is. Every method is described in full in [methods.md](methods.md), and the order of the
work in [process.md](process.md).

### Results

**The method works, but relationship searches show no seasonal cycle.** Climate and calendar
controls were strongly seasonal: 85% and 67% of their series passed the test. For relationships,
the answer was clear: none of the 170 formation and dissolution series showed a seasonal pattern
larger than that of everyday searches, in any country (Table 2). Relationship searches swing over
the year by about as much as searches for a PDF or a toothbrush (Figures 2 and 3). The few series
with large swings were either noise or isolated cases, such as searches for "boyfriend" and
"girlfriend" in Indonesia, which peak every summer.

**Table 2. Seasonality by group.** Peak-to-trough ratio: the highest week of the yearly pattern
divided by the lowest (1.5 = the peak week is 50% above the trough week).

| Group | Series | Median peak-to-trough ratio | Seasonal beyond everyday searches |
|---|---|---|---|
| Climate controls | 82 | 4.84 | 70 (85%) |
| Calendar controls | 46 | 3.65 | 31 (67%) |
| **Formation** | 101 | **1.54** | **0** |
| **Dissolution** | 69 | **1.45** | **0** |
| Everyday searches (placebos) | 251 | 1.43 | (reference) |

*Source: [phase_2_tables.md](../results/phase_2_tables.md)*

![Figure 2](../results/figures/paper/fig1_seasonal_profiles.png)

*Figure 2. Yearly profile of each topic (median over the countries of a hemisphere), in % above or
below its yearly level. Grey band: the range of everyday searches. Controls rise far outside the
band; formation and dissolution topics stay inside it.*

![Figure 3](../results/figures/paper/fig2_amplitude_by_family.png)

*Figure 3. Peak-to-trough ratio of every series, by group (log scale; grey band: everyday
searches). Formation and dissolution overlap almost entirely with everyday searches.*

**No climate pattern.** The climate controls flipped between the hemispheres, as they should: ice
cream peaks in July in the North and in January in the South, while calendar topics such as
Christmas trees peak at the same time everywhere. Nothing in the relationship searches flipped
(Figure 4). Where formation searches peaked at all, they did so around the turn of the year in
both the North and the South.

![Figure 4](../results/figures/paper/fig3_hemisphere_test.png)

*Figure 4. Weeks between the average peak in the North and in the South, for each topic; larger
markers mean a more consistent peak across countries. Climate controls peak about half a year
apart (right), calendar controls at the same time (left). Relationship topics are scattered and
mostly inconsistent: neither a climate flip nor a common date.*

**Formation and dissolution move together.** In 11 of 14 countries, the yearly profiles of forming
and ending relationships moved together within a week of each other, with no sign of breakups
following new relationships after a fixed time.

**Short holiday effects.** What does stand out are single weeks around holidays (Table 3, Figure
5). Relationship searches rose relative to everyday searches in the New Year week in all 14
countries and in the Christmas week in 12 of 14. Valentine's Day raised formation searches by
7–23% in Western countries (Argentina, Poland, the United States, Germany, the Netherlands) but not
in Turkey, Egypt, Indonesia or India, and Brazil reacted instead to its own Valentine's Day, Dia
dos Namorados in June.

**Table 3. Holiday weeks.** The event week compared with the surrounding weeks, relative to
everyday searches in the same country; number of countries where relationship searches rose more
than everyday searches, and the median difference.

| Event | Formation: countries | Formation: median | Dissolution: countries | Dissolution: median |
|---|---|---|---|---|
| New Year week | 14 of 14 | +18.8% | 14 of 14 | +16.6% |
| Christmas week | 12 of 14 | +13.6% | 12 of 14 | +7.5% |
| Valentine's Day | 8 of 13 | +3.3% | 8 of 13 | +1.9% |
| Dia dos Namorados (Brazil) | 1 of 1 | +5.9% | 0 of 1 | −0.2% |

*Source: [robustness_tables.md](../results/robustness_tables.md)*

![Figure 5](../results/figures/paper/fig8_event_weeks.png)

*Figure 5. Formation searches in the holiday week, relative to everyday searches, per country
(grey = lower than everyday searches). Third panel: Valentine's Day, or Dia dos Namorados for
Brazil.*

**Robustness.** The method would have detected a cycle of about ±30% or more beyond the everyday
rhythm, but not a smaller one (Table 4, Figure 6). After correcting for noise, relationship topics
showed less genuine yearly swing than everyday searches (about 3–6% against 11%). Using only
household items as the everyday reference did not change the result.

**Table 4. Smallest detectable cycle.** A cycle of known size was added to every relationship
series and the test was run again.

| Added cycle (peak-to-trough) | Formation series detected | Countries that would pass |
|---|---|---|
| 1.10× (±5%) | 0% | 0% |
| 1.22× (±10%) | 0% | 0% |
| 1.50× (±20%) | 0% | 0% |
| 1.86× (±30%) | 39% | 86% |
| 3.00× (±50%) | 95% | 100% |

*Source: [robustness_tables.md](../results/robustness_tables.md)*

![Figure 6](../results/figures/robustness.png)

*Figure 6. Left: share of relationship series detected (solid) and of countries passing (dashed)
after adding a cycle of known size. Right: yearly swing split into the part expected from noise
alone (grey) and the part beyond noise (coloured).*

**Searches for sex.** Searches for sex, analysed afterwards with the same methods, gave the same
picture with stronger holiday effects: no seasonal cycle in any country, but rises at Christmas,
Valentine's Day (including Indonesia, India, Turkey and Japan) and New Year (Table 5), and a drop
of 26–29% during Ramadan in Turkey, Egypt and Indonesia (Table 7). In early 2022, a one-off burst
of these searches appeared at the same time in 10 of the 14 countries; it is not seasonal, and the
holiday effects remain when it is left out (Figure 7).

**Table 5. Searches for sex.** Main test: seasonal in 0 of 14 countries. Holiday weeks relative to
everyday searches, with and without the one-off burst of early 2022.

| Event | Countries higher | Median | Without the 2022 burst |
|---|---|---|---|
| Christmas week | 13 of 14 | +17% | 13 of 14, +14.5% |
| Valentine's Day | 12 of 13 | +15% | 11 of 13, +8.6% |
| New Year week | 12 of 14 | +6% | 11 of 14, +3.8% |

*Source: [supplementary_sex_tables.md](../results/supplementary_sex_tables.md)*

![Figure 7](../results/figures/supplementary_sex_profiles.png)

*Figure 7. Yearly profile of searches for sex per country (red) against the band of everyday
searches (grey). The early-February peaks in several countries come from the one-off burst of
early 2022.*

In short, search attention to forming and ending relationships has no "cuffing season": it shows
no yearly cycle beyond what all Google searches share. What does exist follows the cultural
calendar, as short rises around holidays, not the climate.

## Comparison with the literature

Compared with the literature, our results are closest to the two Google Trends studies, and they
both agree and disagree with them. Markey and Markey (2013) reported a 6-month cycle (±3–6%) in
US searches for sex and mate-seeking, with peaks in winter and early summer, against control
keywords that showed none. Applying their method to our data reproduces such a cycle for US
dating-app searches (peaks January and July, amplitude 5%), but also finds comparable 6-month
cycles in 44% of our US everyday-search controls (Table 6). Because Trends values are shares of
all searches, and work- and school-related searches fall during the winter and summer holidays, a
cycle of this size and timing cannot be attributed to relationship interest without a broader
control set. Our results do not rule out a cycle of that size; they show that it is no larger than
the rhythm of everyday searches.

**Table 6. Markey and Markey's method applied to our data.** Monthly values, linear trend removed,
a 6-month cycle fitted; R² is the share of the variation the cycle explains.

| Series | Median R² | Series with p < .01 |
|---|---|---|
| Markey and Markey (2013): mate-seeking, US 2006–2011 | 0.21 | (1 of 1) |
| Markey and Markey (2013): control keywords | 0.01–0.04 | 0 of 3 |
| Our data: US dating app | 0.16 | 1 of 1 |
| Our data: US relationship-formation topics | 0.066 | 3 of 8 |
| Our data: **US everyday searches** | **0.136** | **8 of 18** |
| Our data: all 14 countries, formation | 0.048 | 9% |
| Our data: all 14 countries, everyday searches | 0.065 | 22% |

*Source: [results/literature_checks_tables.md](../results/literature_checks_tables.md)*

Consistent with Wood et al. (2017), we find no hemisphere-dependent cycle and clear effects of
cultural dates: searches for sex rise at Christmas in 13 of 14 countries and fall by 26–29% during
Ramadan in Turkey, Egypt and Indonesia, a moving holiday that rules out climate and that everyday
searches do not share (Table 7). Our results qualify theirs in two respects. First, these are short
calendar events, not a seasonal cycle: no relationship topic shows a recurring yearly pattern
beyond the generic search rhythm. Second, everyday searches fall during holidays (by 9–23% in the
Eid week), so part of a holiday 'peak' in Google Trends shares reflects the changing composition
of searches. Measured on their own, sex searches rise only modestly at Christmas (median +6%) and
at Eid (+9 to +13% in Turkey and Egypt, −16% in Indonesia).

**Table 7. Ramadan and Eid al-Fitr, 2022–2026.** Ramadan compared with the 8 weeks before it; the
Eid week compared with weeks +2 to +5 after it.

| Series | Ramadan, on its own | Ramadan, vs everyday searches | Eid week, on its own | Eid week, vs everyday searches |
|---|---|---|---|---|
| Sex, Turkey | −26% | −24% | +13% | +24% |
| Sex, Egypt | −28% | −21% | +9% | +33% |
| Sex, Indonesia | −29% | −30% | −16% | +9% |
| Relationship formation (3 countries) | −3 to −10% | −1 to −4% | −2 to +8% | +19 to +28% |
| Everyday searches (3 countries) | −9 to +1% | – | −9 to −23% | – |

*Source: [results/literature_checks_tables.md](../results/literature_checks_tables.md)*

The behavioural studies point in the same direction for the timing of sex and relationships.
Levin et al. (2002) found a June peak and a December rise in sexual debut, the December rise
concentrated among romantic couples, and explained them by social rather than climatic factors. Symul et al. (2022) found the most sexual activity
between Christmas and New Year in all six regions they studied, and more sexual activity on
Valentine's Day and, in Brazil, on Dia dos Namorados, the same dates at which our relationship
searches rise. Our results add that interest in relationships, as distinct from sex, shows these
holiday effects without a broader seasonal cycle, and that Valentine's Day matters only where it is
celebrated. Symul et al. also found something our data cannot show: fertility itself is seasonal,
peaking around the winter solstice in both hemispheres, a biological rhythm that follows the
seasons rather than the calendar. Taken together, the seasons may shape the body's fertility, while
culture shapes when people have sex and when they think about relationships.

The studies of attraction and divorce describe other parts of a relationship than the ones
searches capture. Pawlowski and Sorokowski (2008) found that men rated women's bodies as more
attractive in winter, which they attribute to seeing fewer bodies in the cold months, a seasonal
and climate-linked effect. If such an effect shaped the search for a partner, formation searches
should peak in winter in both hemispheres at different calendar times, which they do not.
Brines and Serafini (University of Washington, 2016) found divorce filings in Washington State peaking in March and August.
US searches for divorce show no such peaks (+0.4% in March, +0.6% in August relative to the yearly
level). Searches for divorce lawyers are highest in June and July (+7–8%), which would fit people
preparing before the August filing peak, but this swing is not larger than that of everyday
searches. Searching for divorce and filing for it are different steps, and the delay between
deciding and filing is a likely reason why the filing calendar is not visible in searches.

## Limitations

- **Search attention is not behaviour.** The study measures what people search for, not when
  they actually start or end relationships. A seasonal pattern in behaviour, such as the divorce
  filings found by Brines and Serafini (University of Washington, 2016) or the seasonal fertility
  found by Symul et al. (2022), can exist without one in searches.
- **Only large cycles are ruled out.** The method detects a yearly cycle of about ±30% beyond the
  everyday rhythm, but not a smaller one; a cycle of a few percent, as reported by Markey and
  Markey (2013), cannot be excluded.
- **Shares, not volumes.** Google Trends reports shares of all searches. A pattern with the same
  shape as everyday searches cannot be detected, and the rise at the turn of the year cannot be
  fully separated from everyday searches falling during the holidays.
- **What was planned and what was not.** The main test was fixed in advance; the holiday effects,
  the searches for sex and the comparisons with Markey and Markey (2013) and Wood et al. (2017) were
  added afterwards and should be confirmed in a study designed for them. The Valentine's Day split rests
  on few countries per cultural group, and Australia does not fit it.
- **Coverage.** Fourteen countries and five years, starting in the COVID winter of 2021–22. In
  Turkey and Japan, a large share of people use other search engines, so the results there
  describe Google users only. Topics with low search volume remain noisy even after averaging five
  samples, and searches for sex were downloaded once per country instead of five times.
- **Topics, not keywords.** Google's topics allow comparisons across languages, but how Google
  assigns searches to a topic is not public, and the topic "Human sexual activity" is not the same
  as the keyword "sex" used by Wood et al. (2017).

## Conclusion

Romantic relationships do not show a seasonal pattern in what people search for. Across 14
countries in both hemispheres and four cultural calendars, interest in forming and ending
relationships rises and falls over the year no more than everyday searches do, and nothing
follows the climate. What remains is cultural and short: rises at New Year and Christmas
everywhere, at Valentine's Day where it is celebrated, and, for searches for sex, a drop during
Ramadan. This agrees with the behavioural and cultural studies that tie sexual activity to
holidays, and it questions the idea of a "cuffing season" as a seasonal shift in interest in
relationships. Seasonal biology may still act on fertility, as Symul et al. (2022) found, but it does not
show in when people turn their attention to relationships. Finally, the results show that
seasonality in Google Trends data only means something when it is compared with everyday
searches.

## References

Benjamini, Y., & Hochberg, Y. (1995). Controlling the false discovery rate: A practical and
powerful approach to multiple testing. *Journal of the Royal Statistical Society: Series B
(Methodological)*, *57*(1), 289–300. https://doi.org/10.1111/j.2517-6161.1995.tb02031.x

Cleveland, R. B., Cleveland, W. S., McRae, J. E., & Terpenning, I. (1990). STL: A seasonal-trend
decomposition procedure based on loess. *Journal of Official Statistics*, *6*(1), 3–73.

Levin, M. L., Xu, X., & Bartkowski, J. P. (2002). Seasonality of sexual debut. *Journal of
Marriage and Family*, *64*(4), 871–884. https://doi.org/10.1111/j.1741-3737.2002.00871.x

Markey, P. M., & Markey, C. N. (2013). Seasonal variation in internet keyword searches: A proxy
assessment of sex mating behaviors. *Archives of Sexual Behavior*, *42*(4), 515–521.
https://doi.org/10.1007/s10508-012-9996-5

Pawlowski, B., & Sorokowski, P. (2008). Men's attraction to women's bodies changes seasonally.
*Perception*, *37*(7), 1079–1085. https://doi.org/10.1068/p5715

Symul, L., Hsieh, P., Shea, A., Moreno, C. R. C., Skene, D. J., Holmes, S., & Martinez, M. (2022).
*Unmasking seasonal cycles in human fertility: How holiday sex and fertility cycles shape birth
seasonality* [Preprint]. medRxiv. https://doi.org/10.1101/2020.11.19.20235010

Theil, M. (2023, September 24). The psychology of cuffing season and why we crave human contact
in colder months. *Metro*.
https://metro.co.uk/2023/09/24/the-psychology-of-cuffing-season-why-we-crave-contact-in-colder-months-15788110/

University of Washington. (2016, August 21). *Is divorce seasonal? UW research shows biannual
spike in divorce filings* [Press release].
https://www.washington.edu/news/2016/08/21/is-divorce-seasonal-uw-research-shows-biannual-spike-in-divorce-filings/

Wood, I. B., Varela, P. L., Bollen, J., Rocha, L. M., & Gonçalves-Sá, J. (2017). Human sexual
cycles are driven by culture and match collective moods. *Scientific Reports*, *7*, Article 17973.
https://doi.org/10.1038/s41598-017-18262-5
