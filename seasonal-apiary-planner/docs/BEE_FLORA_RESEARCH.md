# Bee Flora Research — Karnataka

This document records where the flowering periods, nectar/pollen ratings and geographical
assignments in `data/bee_flora.csv` come from, and which parts are documented versus estimated.

**Read this first:** the dataset is a *literature compilation*, not a field survey of the four
candidate coordinates. Flowering periods vary with rainfall, irrigation, altitude, variety and
year. Treat the months as indicative planning windows.

---

## 1. Scope

- **Region:** Karnataka, India.
- **Focus districts:** Kodagu, Chikkamagaluru, Shivamogga and Mysuru — the four candidate apiary
  locations in `data/locations.csv`.
- **Species count:** 15 bee-forage plants across plantation crops, trees, shade trees, spice crops
  and field crops.
- **Time window of sources:** 2013–2025, with the three-year Kodagu floral survey (2020–2023)
  providing the core month-level evidence.

---

## 2. Source selection

Sources were accepted when they met at least one of these criteria:

1. **Peer-reviewed field surveys** that recorded flowering period *and* nectar/pollen value for
   plants in Karnataka.
2. **Government or ICAR institute publications** on crop cultivation, pollination or apiculture.
3. **Institutional research** from universities in Karnataka (for example UAS Bengaluru).

Popular articles, blogs and honey-marketing pages were excluded. Where two credible sources
disagreed on a flowering window, both windows are recorded in the `notes` field and the wider
documented range was used in the model.

No flowering period or reference in this dataset was invented. Where a month window had to be
derived rather than read from a source, the record is labelled `estimated` and the derivation is
stated in `notes`.

---

## 3. Primary sources

| # | Source | What it provided |
|---|---|---|
| 1 | **Nalini, B. M. & Basavarajappa, S. (2024).** Floral source and pollen calendar of pollinating insects amidst agro-ecosystems of Kodagu district, Karnataka, India. *Acta Entomologica and Zoologica*, 5(2), 203–210. | Three-year (2020–2023) survey of 120 flowering species in Kodagu with flowering period and N1/N2/N3, P1/P2/P3 ratings. The core source for coffee, arecanut, coconut, mango, cashew, silver oak, Erythrina, cardamom and cinnamon. |
| 2 | **Neelagund, A. S., Kencharaddi, R. N., Chandrashekar, S. Y., Anantha Krishna, K. S. & Hareesh, T. S. (2025).** Bee forage tree resources for wild honeybees: a case study from Kodagu's sacred groves and coffee agroecosystems. *International Journal of Plant & Soil Science*, 37(1), 355–366. | Species lists with flowering periods and N/P/NP classification across six Kodagu sites in three forest ecosystems. Used for honge, jamun, wild cinnamon, tamarind, coffee and arecanut. |
| 3 | **Hosamani, V. (2024).** Documentation of honeybees flora and blooming period in major horticultural and agricultural crops growing in dryland regions of Northern Karnataka, India. *Journal of Scientific Research and Reports*, 30(4), 143–152. | Blooming periods and nectar/pollen ratings for 64 crops in Koppal district; corroborates coconut (Jan–Dec), tamarind (Apr–Jun), honge (Feb–Apr), mango (Dec–Jan) and jamun (Apr–May). |
| 4 | **IARJSET (2025).** Floral source to stingless bees in and around the apiaries of meliponiculturists at different districts of Karnataka, India. 12(1), 202–212. | Karnataka apiary survey with blooming periods and P/N ratings used for arecanut (P3N3, Mar–Apr), coconut (P3N2, Jan–Dec), mango, jamun and cashew. |
| 5 | **Boreux, V., Kushalappa, C. G., Vaast, P. & Ghazoul, J. (2013).** Interactive effects among ecosystem services and management practices on crop production: pollination in coffee agroforestry systems. *PNAS*, 110(21). | Documents mass coffee flowering in Kodagu between 10 February and 20 March; used to bound the arabica window. |
| 6 | **ICAR–Indian Institute of Spices Research.** Good Agricultural Practices for Cardamom. | Cardamom flowering February–October with a May–August peak; *Apis cerana indica* as principal pollinator; four colonies per hectare recommended. |
| 7 | **ICAR–Central Plantation Crops Research Institute.** Calendar for Arecanut; Ready Reckoner on Cocoa, Coconut and Arecanut. | Arecanut produces 3–4 inflorescences per year; coconut produces about 12 spadices per year, supporting year-round flowering. |
| 8 | **University of Agricultural Sciences, Bengaluru (2023).** Studies on pollination potentiality of honey bee (*Apis cerana* Fab.) on sunflower. | Sunflower as a cross-pollinated crop producing abundant nectar and pollen, dependent on bee visitation. |
| 9 | **Indian Journal of Ecology (2022).** Diversity and abundance of insect pollinator fauna in coriander and ajwain in north Karnataka (Gadag, Haveri, Dharwad). | Coriander as a nectar-rich crop visited mainly by honey bees in Karnataka. |
| 10 | **Karnataka Evaluation Authority / TECSOK (2014).** Evaluation of the Rapid Assessment of Madhuvana (Apiculture) Scheme. | Government of Karnataka floral cycle listing arecanut, coconut, coffee, mango, jamun, tamarind, coriander and sunflower as bee forage; notes coffee-belt honey yields are limited to the coffee flowering season. |

Full URLs are stored per record in the `source_url` field of `data/bee_flora.csv`.

---

## 4. Species included

`N` = nectar availability, `P` = pollen availability, on the 0–1 scale used by the model.
Months are 1 = January.

| ID | Common name | Scientific name | Family | Category | Months | N | P | Confidence |
|---|---|---|---|---|---|---|---|---|
| PLANT_01 | Honge (Indian beech) | *Pongamia pinnata* | Fabaceae | Tree | 3–5 | 0.50 | 0.75 | documented |
| PLANT_02 | Robusta coffee | *Coffea canephora* | Rubiaceae | Plantation crop | 2–3 | 0.75 | 0.75 | documented |
| PLANT_03 | Arabica coffee | *Coffea arabica* | Rubiaceae | Plantation crop | 2–4 | 0.50 | 0.50 | documented |
| PLANT_04 | Arecanut | *Areca catechu* | Arecaceae | Plantation crop | 3–4 | 1.00 | 1.00 | documented |
| PLANT_05 | Coconut | *Cocos nucifera* | Arecaceae | Plantation crop | 1–12 | 0.75 | 1.00 | documented |
| PLANT_06 | Mango | *Mangifera indica* | Anacardiaceae | Fruit tree | 1–4 | 0.50 | 0.75 | documented |
| PLANT_07 | Jamun (nerale) | *Syzygium cumini* | Myrtaceae | Fruit tree | 3–5 | 0.50 | 0.75 | documented |
| PLANT_08 | Cashew | *Anacardium occidentale* | Anacardiaceae | Plantation crop | 1–3 | 0.75 | 0.75 | documented |
| PLANT_09 | Silver oak | *Grevillea robusta* | Proteaceae | Shade tree | 5–6 | 0.75 | 0.00 | documented |
| PLANT_10 | Pongare (coral tree) | *Erythrina lithosperma* | Fabaceae | Shade tree | 3–4 | 0.75 | 0.00 | documented |
| PLANT_11 | Wild cinnamon | *Cinnamomum malabatrum* | Lauraceae | Tree | 1–3 | 0.50 | 0.50 | documented |
| PLANT_12 | Small cardamom | *Elettaria cardamomum* | Zingiberaceae | Spice crop | 5–8 | 0.75 | 0.50 | documented |
| PLANT_13 | Tamarind | *Tamarindus indica* | Fabaceae | Tree | 4–5 | 0.50 | 0.50 | documented |
| PLANT_14 | Sunflower | *Helianthus annuus* | Asteraceae | Field crop | 8–9 | 0.75 | 0.75 | **estimated** |
| PLANT_15 | Coriander | *Coriandrum sativum* | Apiaceae | Seed spice | 1–2 | 0.75 | 0.50 | **estimated** |

---

## 5. Documented evidence per species

### Coffee (*Coffea canephora*, *Coffea arabica*)

The Kodagu survey records robusta as **P2N2** with February–March flowering and the highest
relative abundance of any coffee species in the district (3.43). Arabica is recorded as **N1**
with February–June flowering (1.33). A separate Kodagu coffee-agroforestry survey gives arabica
March–April, and the PNAS study observed mass flowering between 10 February and 20 March.

The model uses **Feb–Mar for robusta** and **Feb–Apr for arabica**, which sits inside all three
documented windows. Both species are restricted to Zones 9 and 7 — the coffee belt — and are the
single strongest contributors to the March peak.

Note that the Karnataka government's apiculture evaluation records that honey yield in pure
coffee plantations is low outside the coffee flowering season, because few other plants flower
there. That is consistent with the sharp March peak and steep May–July decline this calendar
produces for LOC_01.

### Arecanut (*Areca catechu*)

Rated **P3N3** — very high in both nectar and pollen — with March–April flowering in a Karnataka
apiary survey. The Kodagu sacred-grove survey additionally records June–December pollen.
ICAR-CPCRI notes that palms produce 3–4 inflorescences per year, so flowering within a district
is staggered across the season rather than a single two-week event.

The model uses **March–April** (the documented peak) and flags the June–December record in
`notes`. This is a conservative choice: extending it to more months would raise the mid-year
scores, and there is evidence that some local flowering does occur then.

### Coconut (*Cocos nucifera*)

The only species in the dataset with **year-round** flowering, supported by three independent
sources: Jan–Dec with P3N2 in Karnataka apiaries, Jan–Dec in northern Karnataka, and Oct–Mar with
P1N1 in Kodagu. Coconut produces roughly 12 spadices a year, and coconut pollen was the most
abundant pollen type recorded in a year-long *Apis cerana* pollen study in Karnataka.

Coconut is the reason no month scores exactly zero. It sets the December floor of 0.087.

### Mango, jamun, tamarind, cashew

All four are documented as nectar and/or pollen sources in Kodagu with overlapping
January–May windows. Mango and cashew are the earliest (January onwards); jamun peaks in
March–May; tamarind flowers in April–May in Kodagu and April–June in Koppal. Jamun pollen was a
predominant pollen type in honey from Tumkur district, confirming its importance to *Apis cerana*.

### Silver oak and Erythrina (shade trees)

Both are rated **N2** — high nectar, no pollen recorded — with May–June and March–April flowering
respectively. They matter out of proportion to their nectar rating because coffee estates retain
them at high density, which is captured by the `geo_relevance` field (0.70 and 0.60).

### Wild cinnamon (*Cinnamomum malabatrum*)

Recorded as **NP** with January–March flowering in Kodagu coffee plantations and sacred groves.
A minor source, retained because it flowers in a month when little else does.

### Cardamom (*Elettaria cardamomum*)

The Kodagu survey rates it **N2** with May–June flowering. ICAR-IISR records flowering from
February to October with a May–August peak, and identifies *Apis cerana indica* as the principal
pollinator, recommending four colonies per hectare. The model uses **May–August**, the ICAR peak,
which is why cardamom lifts the June–August scores at LOC_01 and LOC_02 above the December floor.

### Honge (*Pongamia pinnata*)

Rated **P2N1** in Kodagu sacred groves with March–May flowering; March–April in coffee
plantations; February–April in Koppal. World Agroforestry describes the flowers as "a good source
of pollen for honeybees in India" yielding "adequate nectar". The model uses **March–May**.

---

## 6. Estimated records

Two records are labelled `estimated` in `data_confidence`. Both are species whose value as bee
forage is documented, but whose flowering *months* at these locations were derived rather than
observed.

### Sunflower (*Helianthus annuus*) — August–September

Documented: sunflower is a cross-pollinated crop that produces abundant nectar and pollen and
depends on honey bees for seed set; Karnataka is a major sunflower state. The August–September
window is derived from kharif sowing in June–July plus the roughly 60–70 days the crop needs to
reach flowering. Rabi sunflower, sown October–November, flowers around December–February, so the
real window shifts with sowing date and irrigation.

### Coriander (*Coriandrum sativum*) — January–February

Documented: coriander produces large amounts of nectar, is visited mainly by honey bees
(*Apis florea* dominant) in Gadag, Haveri and Dharwad districts, and bee pollination raises seed
yield substantially. The January–February window is derived from rabi sowing in
October–November. No Karnataka source in this review published a month-level coriander flowering
calendar, so it is marked estimated rather than documented.

Both derived windows sit in the low-scoring half of the year, so they raise LOC_03 and LOC_04
mid-season and winter scores slightly. They do not affect the March peak.

---

## 7. Agro-climatic zone assignment

Karnataka's ten agro-climatic zones were used to decide where each plant is assumed to occur.
Read the field as "this plant is part of the landscape in these zones", not "this plant is present
at these coordinates".

| Location | District | Zone | Landscape basis |
|---|---|---|---|
| LOC_01 | Kodagu | 9 — Hilly | High-rainfall coffee, arecanut, cardamom, pepper |
| LOC_02 | Chikkamagaluru | 9 — Hilly | Coffee-dominated malnad belt, arecanut, cardamom |
| LOC_03 | Shivamogga | 7 — Southern Transition | Arecanut, coconut, paddy, horticulture |
| LOC_04 | Mysuru | 6 — Southern Dry | Coconut, mango, jamun, tamarind, sunflower, coriander |

Consequences of the assignment:

- Cashew and wild cinnamon are Zone 9 only (coastal/hilly influence), so they never appear in the
  Mysuru score.
- Tamarind, sunflower and coriander are Zones 7 and 6 only, so the coffee belt never gains their
  contribution.
- Coconut, arecanut, mango, jamun and honge are shared by all three zones, because all three are
  documented as growing in them.

---

## 8. Known gaps

1. **No survey at the four coordinates.** The nearest field studies are district-level, mostly in
   Kodagu. A transect survey at each site would be the single biggest improvement.
2. **Zone-level resolution.** LOC_01 and LOC_02 are both Zone 9 and therefore receive identical
   scores. Site-level flora lists would separate them.
3. **Missing flora.** Weeds (*Parthenium*, *Lantana*, *Mimosa pudica*), avenue trees, vegetable
   crops and paddy are all visited by bees and are not included. Their omission lowers off-season
   scores.
4. **No nectar volume data.** A Kodagu study quantified nectar and pollen per flower for five tree
   species (including *Millettia pinnata*), but not for most plants here. Ratings remain ordinal.
5. **No year-to-year variation.** A single normal year is assumed; drought or unseasonal rain can
   cancel a bloom entirely.
6. **Wild vs managed bees.** The surveys record both, but colony-level forage demand differs
   between *Apis cerana*, *A. dorsata*, *A. florea* and stingless bees. The model does not
   distinguish them.

---

## 9. References

1. Nalini, B. M., & Basavarajappa, S. (2024). Floral source and pollen calendar of pollinating insects amidst agro-ecosystems of Kodagu district, Karnataka, India. *Acta Entomologica and Zoologica*, 5(2), 203–210. <https://www.actajournal.com/article/172/5-2-31-487.pdf>
2. Neelagund, A. S., Kencharaddi, R. N., Chandrashekar, S. Y., Anantha Krishna, K. S., & Hareesh, T. S. (2025). Bee forage tree resources for wild honeybees: a case study from Kodagu's sacred groves and coffee agroecosystems. *International Journal of Plant & Soil Science*, 37(1), 355–366. <https://journalijpss.com/index.php/IJPSS/article/download/5277/10850/7959>
3. Hosamani, V. (2024). Documentation of honeybees flora and blooming period in major horticultural and agricultural crops growing in dryland regions of Northern Karnataka, India. *Journal of Scientific Research and Reports*, 30(4), 143–152. <https://sdiopr.s3.ap-south-1.amazonaws.com/2024/Feb/1-Mar-24/2024_JSRR_113165/Ms_JSRR_113165.pdf>
4. Floral source to stingless bees in and around the apiaries of meliponiculturists at different districts of Karnataka, India. (2025). *IARJSET*, 12(1), 202–212. <https://iarjset.com/wp-content/uploads/2025/01/IARJSET.2025.12102.pdf>
5. Boreux, V., Kushalappa, C. G., Vaast, P., & Ghazoul, J. (2013). Interactive effects among ecosystem services and management practices on crop production: pollination in coffee agroforestry systems. *PNAS*, 110(21), 8387–8392. <https://www.pnas.org/doi/10.1073/pnas.1210590110>
6. ICAR–Indian Institute of Spices Research. *Good Agricultural Practices for Cardamom*. <https://www.spices.res.in/storage/app/public/media/Good_Agricultural_Practices_for_Cardamom__11_.pdf>
7. ICAR–Central Plantation Crops Research Institute. *Calendar for Arecanut*. <https://cpcri.gov.in/filemgr/webfs/publication/calareca011.pdf>
8. University of Agricultural Sciences, Bengaluru. (2023). *Studies on pollination potentiality of honey bee (Apis cerana Fab.) on sunflower*. <https://www.uasbangalore.edu.in/images/2022-3rd-Issue/26.pdf>
9. *Indian Journal of Ecology*. (2022). Diversity and abundance of insect pollinator fauna in coriander (*Coriandrum sativum* L.) and ajwain (*Trachyspermum ammi* L.) in north Karnataka. <https://www.indianjecol.org/published-articles/1135/download>
10. Karnataka Evaluation Authority / TECSOK. (2014). *Evaluation of the Rapid Assessment of Madhuvana (Apiculture) Scheme*. Government of Karnataka. <https://kmea.karnataka.gov.in/storage/pdf-files/Reports%20and%20other%20docs/Evaluation%20of%20the%20Rapid%20Assessment%20of%20Madhuvana%20(Apicutlure)%20scheme%20Report.pdf>
