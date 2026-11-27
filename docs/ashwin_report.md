# SafeStay NYC | Data, Spark and monthly results

## Sources and cleaning

NYPD Complaint Data Historic (qgea-i56i), by occurrence start date.
Raw pages received (UTC) from 2026-11-27T21:37:06.040512+00:00 through 2026-11-27T21:52:18.371763+00:00.
Raw API count 1,658,982 across 34 data pages.
NYC Department of City Planning police precincts (y76i-bdw7). Boundary response received 2026-11-27T22:20:05.223329+00:00.

| Cleaning stage | Reports remaining | Removed at this step |
|---|---:|---:|
| Raw reports | 1,658,982 | 0 |
| Present complaint ID | 1,658,982 | 0 |
| Unique complaint ID | 1,658,981 | 1 |
| Present and parseable occurrence date | 1,658,981 | 0 |
| Occurrence date in 2022–2024 | 1,658,981 | 0 |
| Recognised reported precinct | 1,658,887 | 94 |
| Valid geographic coordinates | 1,658,874 | 13 |
| Inside NYC bounding box | 1,658,858 | 16 |
| Inside NYC precinct polygons | 1,658,682 | 176 |

Cleaned occurrence dates span 2022-01-01 through 2024-12-31.
The panel contains 2,808 rows, 78 observed precincts and 36 calendar months.
Monthly totals and category totals both reconcile to 1,658,682 retained reports.

The incident study uses the reported occurrence start date and the complaint's recorded precinct. The geographic filter uses the city's precinct polygons. [NYPD complaints](https://data.cityofnewyork.us/d/qgea-i56i) · [NYC precinct boundaries](https://data.cityofnewyork.us/d/y76i-bdw7).

We projected eight source fields and retrieved raw pages in a fixed order. Complaint number is the first sort key, followed by Socrata's row ID to break ties. We checked page lengths and the end of the result set, then compared the persisted raw Parquet count with the API count before removing rows.

Spark trimmed complaint IDs and removed duplicate copies. For conflicting copies it preferred valid dates, recognised precincts and usable coordinates, then used a fixed field order to resolve ties. After the bounding-box check, we ran the team's ray-casting test once per distinct coordinate pair. We kept the reported precinct for each point inside the city, including points whose coordinates fell in a different current precinct.

The name lookup uses short area labels from NYPD precinct profiles consulted on November 27, 2026. A precinct may include several neighbourhoods. [NYPD precinct directory](https://www.nyc.gov/site/nypd/bureaus/patrol/precincts-landing.page).

## Offence mapping and Spark aggregation

We matched the normalised NYPD offence description to the project crosswalk. Each report enters one category. The persons group includes robbery and homicide. The property group includes forgery, fraud and both spellings of the other-theft label. Broad or unlisted labels enter other. The missing-label group contributes to totals and is excluded from the top-three offence ranking.

| Category | Retained reports |
| --- | --- |
| persons | 598,619 |
| property | 773,617 |
| other | 286,446 |

| Category | Exact NYPD labels observed in this extract |
| --- | --- |
| persons | ASSAULT 3 & RELATED OFFENSES · FELONY ASSAULT · FELONY SEX CRIMES · HARRASSMENT 2 |
| persons | HOMICIDE-NEGLIGENT,UNCLASSIFIE · HOMICIDE-NEGLIGENT-VEHICLE · KIDNAPPING · KIDNAPPING & RELATED OFFENSES |
| persons | MURDER & NON-NEGL. MANSLAUGHTER · OFFENSES AGAINST THE PERSON · RAPE · ROBBERY |
| persons | SEX CRIMES |
| property | ARSON · BURGLARY · CRIMINAL MISCHIEF & RELATED OF · FORGERY |
| property | FRAUDS · FRAUDULENT ACCOSTING · GRAND LARCENY · GRAND LARCENY OF MOTOR VEHICLE |
| property | OFFENSES INVOLVING FRAUD · OTHER OFFENSES RELATED TO THEF · OTHER OFFENSES RELATED TO THEFT · PETIT LARCENY |
| property | PETIT LARCENY OF MOTOR VEHICLE · POSSESSION OF STOLEN PROPERTY · THEFT OF SERVICES · THEFT-FRAUD |
| property | UNAUTHORIZED USE OF A VEHICLE |
| other | (null) · ADMINISTRATIVE CODE · AGRICULTURE & MRKTS LAW-UNCLASSIFIED · ALCOHOLIC BEVERAGE CONTROL LAW |
| other | ANTICIPATORY OFFENSES · BURGLAR'S TOOLS · CANNABIS RELATED OFFENSES · CHILD ABANDONMENT/NON SUPPORT |
| other | CHILD ABANDONMENT/NON SUPPORT 1 · CRIMINAL TRESPASS · DANGEROUS DRUGS · DANGEROUS WEAPONS |
| other | DISORDERLY CONDUCT · DISRUPTION OF A RELIGIOUS SERV · ENDAN WELFARE INCOMP · ESCAPE 3 |
| other | FORTUNE TELLING · GAMBLING · INTOXICATED & IMPAIRED DRIVING · INTOXICATED/IMPAIRED DRIVING |
| other | JOSTLING · LOITERING · LOITERING/GAMBLING (CARDS, DIC · MISCELLANEOUS PENAL LAW |
| other | NEW YORK CITY HEALTH CODE · NYS LAWS-UNCLASSIFIED FELONY · NYS LAWS-UNCLASSIFIED VIOLATION · OFF. AGNST PUB ORD SENSBLTY & |
| other | OFFENSES AGAINST PUBLIC ADMINI · OFFENSES AGAINST PUBLIC SAFETY · OFFENSES RELATED TO CHILDREN · OTHER STATE LAWS |
| other | OTHER STATE LAWS (NON PENAL LA · OTHER STATE LAWS (NON PENAL LAW) · OTHER TRAFFIC INFRACTION · PROSTITUTION & RELATED OFFENSES |
| other | UNLAWFUL POSS. WEAP. ON SCHOOL · VEHICLE AND TRAFFIC LAWS |

Within each precinct, year and month, Spark counted the reports in each category and ranked known offence types by frequency, breaking ties alphabetically. After grouping, it sorted the collected rank–label pairs before joining their labels into a single string. Each observed precinct has all 36 calendar months. Cells with zero recorded reports have zero counts and an empty offence list.

## Task 2 | July and December outlook

For each precinct, the chosen-month average is its total for that calendar month divided by three. City share divides this average by the sum across precincts. The seasonal ratio divides the chosen-month average by that precinct's 36-month average. A ratio above one means more reports than in its typical month. The persons and property columns give average reports in the chosen month. Equal list scores are ordered by the lower precinct number. One precinct can appear in several lists.

| Month | List | Five precincts in order | First precinct | First avg. | City share | Seasonal ratio | Persons avg. | Property avg. |
| --- | --- | --- | --- | --- | --- | --- | --- | --- |
| July | most | 75, 14, 44, 40, 43 | 75 (East New York and Cypress Hills) | 1,565.00 | 3.1838% | 1.087 | 645.00 | 614.00 |
| July | rising | 22, 100, 60, 30, 28 | 22 (Central Park) | 37.67 | 0.0766% | 1.398 | 18.33 | 14.33 |
| July | fewest | 116, 22, 123, 76, 26 | 116 (Rosedale and Laurelton) | 1.67 | 0.0034% | 0.185 | 0.67 | 0.67 |
| December | most | 75, 14, 40, 44, 43 | 75 (East New York and Cypress Hills) | 1,337.00 | 3.0346% | 0.929 | 521.67 | 524.33 |
| December | rising | 116, 18, 14, 123, 40 | 116 (Rosedale and Laurelton) | 81.67 | 0.1854% | 9.074 | 31.33 | 25.00 |
| December | fewest | 22, 116, 100, 76, 26 | 22 (Central Park) | 14.33 | 0.0325% | 0.532 | 7.00 | 6.00 |

## Task 6 | Best month to visit

The course-provided city_temperature.csv supplied 1,827 valid NYC daily readings for 2020–2024. We processed the provided copy on 2026-11-27 UTC. The file supplies no original download timestamp. Its SHA-256 is `5d17575a11a4c20eebae9b10ab414a4693fdc58476337625b5c8af768e078b7f`.

We averaged the available daily Fahrenheit readings by calendar month and excluded the −99 missing-value code. For incidents, we first summed the precincts within each year and month, then averaged the three citywide totals. For each month we rescaled both distance from 70 °F and average incidents to 0–1 using the minimum and maximum across all 12 months. A constant component contributes zero. Score = 0.60 × rescaled temperature distance + 0.40 × rescaled incidents. Lower scores rank first, with calendar month breaking exact ties. We gave comfort the larger weight because a traveler can choose the weather they prefer. The incident measure adds historical context and has no visitor-exposure adjustment.

| Rank | Month | Avg. °F | Distance from 70 °F | Avg. city incidents | Score |
| --- | --- | --- | --- | --- | --- |
| 1 | September | 69.44 | 0.56 | 46,663.00 | 0.2879 |
| 2 | June | 70.45 | 0.45 | 48,319.33 | 0.3617 |
| 3 | August | 75.77 | 5.77 | 48,561.33 | 0.4693 |

For a traveler who prefers temperatures near 70 °F, the first-ranked month under these weights is September, followed by June and August.

## Responsible use and limitations

These counts describe complaints reported to NYPD. The number of visitors and residents, willingness to report, policing practices and recording conventions can differ across precincts. We have no visitor-specific exposure denominator, and dropping records with missing locations can affect areas unevenly. These data cannot estimate an individual traveler's probability of experiencing an incident.

Precinct 116 opened on December 18, 2024. A small total or a large seasonal ratio for that precinct can reflect its short reporting history. A zero for an earlier month means the cleaned dataset has no row for that precinct ID and month. [NYC announcement](https://www.nyc.gov/mayors-office/news/2024/12/mayor-adams-nypd-commissioner-tisch-ddc-commissioner-foley-open-new-116th-precinct-station-house).

## Contribution

| Team member | Contribution |
| --- | --- |
| Ashwin Vijay Krishna | NYPD ingestion, cache and count checks, Spark cleaning, category and precinct lookups, Task 2 numeric tables, Task 6 ranking and data report sections. |
