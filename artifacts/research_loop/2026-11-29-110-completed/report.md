# Clubalpha research checkpoint

As of: 2026-11-29

Completed frozen fixtures: 110/110

## What the loop learned

The state below is deliberately tentative. Evidence is shrunk toward neutral, the five-match promotion gate remains active, and nothing was applied automatically to a forecast.

### Attack above expectation

| Team | Matches | Multiplier | Confidence |
|---|---:|---:|---:|
| AFC Bournemouth | 11 | 1.173 | 0.659 |
| Leeds United | 11 | 1.089 | 0.651 |
| Liverpool | 11 | 1.073 | 0.650 |
| Nottingham Forest | 11 | 1.052 | 0.649 |
| Brighton & Hove Albion | 11 | 1.015 | 0.655 |

### Defensive exposure above expectation

| Team | Matches | Multiplier | Confidence |
|---|---:|---:|---:|
| Manchester United | 11 | 1.314 | 0.640 |
| Crystal Palace | 11 | 1.127 | 0.636 |
| Ipswich Town | 11 | 1.093 | 0.641 |
| Everton | 11 | 1.038 | 0.647 |
| Coventry City | 11 | 1.009 | 0.639 |

### Higher-tempo environments than expected

| Team | Matches | Multiplier | Confidence |
|---|---:|---:|---:|
| Manchester United | 11 | 1.160 | 0.640 |
| AFC Bournemouth | 11 | 1.079 | 0.659 |
| Crystal Palace | 11 | 1.051 | 0.636 |
| Nottingham Forest | 11 | 1.009 | 0.649 |
| Ipswich Town | 11 | 1.008 | 0.641 |

## Model diagnostics

- Base side-xG MAE: 0.611
- Holy Grail side-xG MAE: 0.611
- Best pre-match coefficient candidate: applied_conservative
- Structural fixture reviews: Liverpool vs Nottingham Forest, Chelsea vs Brighton & Hove Albion, Leeds United vs Brentford, Ipswich Town vs Liverpool, Newcastle United vs AFC Bournemouth, Brentford vs Sunderland, Brighton & Hove Albion vs Leeds United, Nottingham Forest vs Tottenham Hotspur, Hull City vs Aston Villa, Everton vs Manchester United, Aston Villa vs Nottingham Forest, Chelsea vs Hull City, Crystal Palace vs Ipswich Town, Coventry City vs Brighton & Hove Albion, AFC Bournemouth vs Liverpool, Fulham vs Manchester United, Manchester United vs Tottenham Hotspur, Everton vs Chelsea, Brentford vs Liverpool, Newcastle United vs Aston Villa, Coventry City vs Fulham, Chelsea vs Tottenham Hotspur, Hull City vs Brentford, Liverpool vs Brighton & Hove Albion, Manchester United vs AFC Bournemouth, Sunderland vs Leeds United, Hull City vs Ipswich Town, Aston Villa vs Fulham, Newcastle United vs Everton, Fulham vs Newcastle United, Chelsea vs Leeds United, Newcastle United vs Arsenal, Manchester United vs Brentford, Crystal Palace vs Hull City, Fulham vs AFC Bournemouth
- Lineup reviews: Tottenham Hotspur (starting_xi_accuracy), Chelsea (starting_xi_accuracy/formation_accuracy), Crystal Palace (formation_accuracy), Coventry City (formation_accuracy), Hull City (formation_accuracy), Leeds United (formation_accuracy)
- Missing preferred route evidence: direct_transition

## Adaptive learning audit

- Match Learning Cards: 110
- Error attribution: club_form_or_team_strength=9, draw_calibration_review=5, lineup_projection=26, model_supported=17, outcome_variance=53
- Chronological challenger validation matches: 90
- Challenger xG MAE improvement: -0.005903
- Challenger 1X2 Brier improvement: -0.00014
- Challenger promotion status: hold_champion
- Fast memory: lineup and formation state; medium memory: form and matchup execution; slow memory: structural review only.

## Promotion gate

Candidates eligible for review: 17

Research state updates automatically. Player Alpha, the 60/30/10 base, frozen predictions, code, and capital authorization do not.
