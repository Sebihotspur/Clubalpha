# Clubalpha research checkpoint

As of: 2026-12-03

Completed frozen fixtures: 120/120

## What the loop learned

The state below is deliberately tentative. Evidence is shrunk toward neutral, the five-match promotion gate remains active, and nothing was applied automatically to a forecast.

### Attack above expectation

| Team | Matches | Multiplier | Confidence |
|---|---:|---:|---:|
| AFC Bournemouth | 12 | 1.143 | 0.679 |
| Liverpool | 12 | 1.101 | 0.668 |
| Arsenal | 12 | 1.052 | 0.662 |
| Nottingham Forest | 12 | 1.019 | 0.671 |
| Brighton & Hove Albion | 12 | 1.008 | 0.672 |

### Defensive exposure above expectation

| Team | Matches | Multiplier | Confidence |
|---|---:|---:|---:|
| Manchester United | 12 | 1.290 | 0.664 |
| Ipswich Town | 12 | 1.107 | 0.665 |
| Crystal Palace | 12 | 1.104 | 0.656 |
| Everton | 12 | 1.037 | 0.669 |
| Brentford | 12 | 1.024 | 0.668 |

### Higher-tempo environments than expected

| Team | Matches | Multiplier | Confidence |
|---|---:|---:|---:|
| Manchester United | 12 | 1.149 | 0.664 |
| AFC Bournemouth | 12 | 1.063 | 0.679 |
| Brentford | 12 | 1.047 | 0.668 |
| Crystal Palace | 12 | 1.035 | 0.656 |
| Nottingham Forest | 12 | 1.017 | 0.671 |

## Model diagnostics

- Base side-xG MAE: 0.598
- Holy Grail side-xG MAE: 0.597
- Best pre-match coefficient candidate: applied_conservative
- Structural fixture reviews: Liverpool vs Nottingham Forest, Chelsea vs Brighton & Hove Albion, Leeds United vs Brentford, Ipswich Town vs Liverpool, Newcastle United vs AFC Bournemouth, Brentford vs Sunderland, Brighton & Hove Albion vs Leeds United, Nottingham Forest vs Tottenham Hotspur, Hull City vs Aston Villa, Everton vs Manchester United, Aston Villa vs Nottingham Forest, Chelsea vs Hull City, Crystal Palace vs Ipswich Town, Coventry City vs Brighton & Hove Albion, AFC Bournemouth vs Liverpool, Fulham vs Manchester United, Manchester United vs Tottenham Hotspur, Everton vs Chelsea, Brentford vs Liverpool, Newcastle United vs Aston Villa, Coventry City vs Fulham, Chelsea vs Tottenham Hotspur, Hull City vs Brentford, Liverpool vs Brighton & Hove Albion, Manchester United vs AFC Bournemouth, Sunderland vs Leeds United, Hull City vs Ipswich Town, Aston Villa vs Fulham, Newcastle United vs Everton, Fulham vs Newcastle United, Chelsea vs Leeds United, Newcastle United vs Arsenal, Manchester United vs Brentford, Crystal Palace vs Hull City, Fulham vs AFC Bournemouth, Hull City vs Nottingham Forest, Tottenham Hotspur vs Fulham
- Lineup reviews: Tottenham Hotspur (starting_xi_accuracy/formation_accuracy), Crystal Palace (starting_xi_accuracy/formation_accuracy), Chelsea (formation_accuracy), Hull City (formation_accuracy)
- Missing preferred route evidence: direct_transition

## Adaptive learning audit

- Match Learning Cards: 120
- Error attribution: club_form_or_team_strength=10, draw_calibration_review=5, lineup_projection=32, model_supported=19, outcome_variance=54
- Chronological challenger validation matches: 100
- Challenger xG MAE improvement: -0.003483
- Challenger 1X2 Brier improvement: 0.000846
- Challenger promotion status: hold_champion
- Fast memory: lineup and formation state; medium memory: form and matchup execution; slow memory: structural review only.

## Promotion gate

Candidates eligible for review: 20

Research state updates automatically. Player Alpha, the 60/30/10 base, frozen predictions, code, and capital authorization do not.
