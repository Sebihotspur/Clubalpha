# Clubalpha research checkpoint

As of: 2026-12-05

Completed frozen fixtures: 121/130

## What the loop learned

The state below is deliberately tentative. Evidence is shrunk toward neutral, the five-match promotion gate remains active, and nothing was applied automatically to a forecast.

### Attack above expectation

| Team | Matches | Multiplier | Confidence |
|---|---:|---:|---:|
| AFC Bournemouth | 12 | 1.142 | 0.672 |
| Arsenal | 12 | 1.051 | 0.655 |
| Nottingham Forest | 12 | 1.019 | 0.664 |
| Liverpool | 13 | 1.018 | 0.693 |
| Brighton & Hove Albion | 12 | 1.008 | 0.665 |

### Defensive exposure above expectation

| Team | Matches | Multiplier | Confidence |
|---|---:|---:|---:|
| Manchester United | 12 | 1.286 | 0.657 |
| Ipswich Town | 12 | 1.106 | 0.658 |
| Crystal Palace | 12 | 1.103 | 0.649 |
| Everton | 12 | 1.036 | 0.662 |
| Brentford | 12 | 1.024 | 0.661 |

### Higher-tempo environments than expected

| Team | Matches | Multiplier | Confidence |
|---|---:|---:|---:|
| Manchester United | 12 | 1.148 | 0.657 |
| AFC Bournemouth | 12 | 1.062 | 0.672 |
| Brentford | 12 | 1.046 | 0.661 |
| Crystal Palace | 12 | 1.035 | 0.649 |
| Nottingham Forest | 12 | 1.017 | 0.664 |

## Model diagnostics

- Base side-xG MAE: 0.601
- Holy Grail side-xG MAE: 0.601
- Best pre-match coefficient candidate: applied_conservative
- Structural fixture reviews: Liverpool vs Nottingham Forest, Chelsea vs Brighton & Hove Albion, Leeds United vs Brentford, Ipswich Town vs Liverpool, Newcastle United vs AFC Bournemouth, Brentford vs Sunderland, Brighton & Hove Albion vs Leeds United, Nottingham Forest vs Tottenham Hotspur, Hull City vs Aston Villa, Everton vs Manchester United, Aston Villa vs Nottingham Forest, Chelsea vs Hull City, Crystal Palace vs Ipswich Town, Coventry City vs Brighton & Hove Albion, AFC Bournemouth vs Liverpool, Fulham vs Manchester United, Manchester United vs Tottenham Hotspur, Everton vs Chelsea, Brentford vs Liverpool, Newcastle United vs Aston Villa, Coventry City vs Fulham, Chelsea vs Tottenham Hotspur, Hull City vs Brentford, Liverpool vs Brighton & Hove Albion, Manchester United vs AFC Bournemouth, Sunderland vs Leeds United, Hull City vs Ipswich Town, Aston Villa vs Fulham, Newcastle United vs Everton, Fulham vs Newcastle United, Chelsea vs Leeds United, Newcastle United vs Arsenal, Manchester United vs Brentford, Crystal Palace vs Hull City, Fulham vs AFC Bournemouth, Hull City vs Nottingham Forest, Tottenham Hotspur vs Fulham, Chelsea vs Liverpool
- Lineup reviews: Tottenham Hotspur (starting_xi_accuracy/formation_accuracy), Crystal Palace (starting_xi_accuracy/formation_accuracy), Chelsea (formation_accuracy), Hull City (formation_accuracy)
- Missing preferred route evidence: direct_transition

## Adaptive learning audit

- Match Learning Cards: 121
- Error attribution: club_form_or_team_strength=11, draw_calibration_review=5, lineup_projection=32, model_supported=19, outcome_variance=54
- Chronological challenger validation matches: 101
- Challenger xG MAE improvement: -0.004576
- Challenger 1X2 Brier improvement: -0.000312
- Challenger promotion status: hold_champion
- Fast memory: lineup and formation state; medium memory: form and matchup execution; slow memory: structural review only.

## Promotion gate

Candidates eligible for review: 20

Research state updates automatically. Player Alpha, the 60/30/10 base, frozen predictions, code, and capital authorization do not.
