# Findings

## Trains are more punctual at weekends

Over 82 days (1 September to 21 November 2026, 3-minute threshold):

| Day type | Days | Average arrivals per day | On time |
| --- | --- | --- | --- |
| Weekday | 59 | 142,183 | 92.68% |
| Saturday | 12 | 134,801 | 95.22% |
| Sunday | 11 | 125,985 | 95.79% |

Every weekday averages between 92.3% (Thursday) and 93.0% (Monday). Weekends are
2.5 to 3 points higher, with about 5% fewer arrivals on Saturdays and 11% fewer
on Sundays.

Possible explanations, not tested here: with fewer trains, a late train delays
fewer others, and with fewer commuters, stops take less time.

The worst weekday reached 86.6% on time, the best weekend day 96.9%.

## Stops changed by the 2027 timetable

The GTFS files of 10 December 2026 for the 2026 and 2027 timetables differ
on 9,278 stops. The 2026 file lists 107,858 stops, the 2027 file 101,324.

| Change | Stops |
| --- | --- |
| New | 1,226 |
| Removed | 7,760 |
| Renamed | 292 |

All 292 changes are renames: no stop moved. Examples: "Grand-Saconnex,
Morillons" became "Genève, Jardin des Nations/BIT", and "Fribourg, Arsenaux"
became "Fribourg, Liselotte-Spreng". A stop and its platforms are renamed
together.

Of the removed stops, 6,719 are Swiss (3,486 stops, 2,331 platforms and 902
parent stations) and 1,041 are abroad, Prague among them. Removed means
absent from the 2027 file, not necessarily closed: the 2026 file probably
also lists temporary stops, such as replacement buses during works, which
would explain why removals far outnumber additions. This is not checked here.
