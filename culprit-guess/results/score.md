
### all

| strategy | top guess is a culprit | a culprit in suspects | every culprit in suspects | no suspect named | accuses a known-innocent PR | known-innocent PRs accused / known-innocent PRs | no-culprit cases with no suspect |
|---|---|---|---|---|---|---|---|
| heuristic | 26/64 (41%) | 39/64 (61%) | 17/64 (27%) | 13/64 (20%) | 16/64 (25%) | 17/249 (7%) | 4/5 (80%) |
| haiku | 45/64 (70%) | 55/64 (86%) | 37/64 (58%) | 2/64 (3%) | 21/64 (33%) | 23/249 (9%) | 0/5 (0%); flagged flake/main 1/5 |

Random pick of one PR hits a culprit 38% of the time on these cases.

### confirmed

| strategy | top guess is a culprit | a culprit in suspects | every culprit in suspects | no suspect named | accuses a known-innocent PR | known-innocent PRs accused / known-innocent PRs | no-culprit cases with no suspect |
|---|---|---|---|---|---|---|---|
| heuristic | 14/34 (41%) | 21/34 (62%) | 12/34 (35%) | 9/34 (26%) | 7/34 (21%) | 7/115 (6%) | 4/5 (80%) |
| haiku | 28/34 (82%) | 32/34 (94%) | 28/34 (82%) | 2/34 (6%) | 12/34 (35%) | 13/115 (11%) | 0/5 (0%); flagged flake/main 1/5 |

Random pick of one PR hits a culprit 37% of the time on these cases.
