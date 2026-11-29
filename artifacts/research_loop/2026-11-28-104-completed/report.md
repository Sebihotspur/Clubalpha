# Clubalpha research checkpoint

As of: 2026-11-28

Completed frozen fixtures: 104/110

## What the loop learned

The state below is deliberately tentative. Evidence is shrunk toward neutral, the five-match promotion gate remains active, and nothing was applied automatically to a forecast.

### Attack above expectation

| Team | Matches | Multiplier | Confidence |
|---|---:|---:|---:|
| AFC Bournemouth | 10 | 1.154 | 0.621 |
| Leeds United | 11 | 1.089 | 0.654 |
| Liverpool | 10 | 1.081 | 0.609 |
| Nottingham Forest | 11 | 1.052 | 0.653 |
| Brighton & Hove Albion | 10 | 1.024 | 0.618 |

### Defensive exposure above expectation

| Team | Matches | Multiplier | Confidence |
|---|---:|---:|---:|
| Manchester United | 11 | 1.316 | 0.644 |
| Crystal Palace | 10 | 1.146 | 0.597 |
| Ipswich Town | 11 | 1.094 | 0.645 |
| Everton | 10 | 1.041 | 0.613 |
| Coventry City | 11 | 1.009 | 0.642 |

### Higher-tempo environments than expected

| Team | Matches | Multiplier | Confidence |
|---|---:|---:|---:|
| Manchester United | 11 | 1.161 | 0.644 |
| Crystal Palace | 10 | 1.088 | 0.597 |
| AFC Bournemouth | 10 | 1.061 | 0.621 |
| Liverpool | 10 | 1.020 | 0.609 |
| Nottingham Forest | 11 | 1.009 | 0.653 |

## Model diagnostics

- Base side-xG MAE: 0.628
- Holy Grail side-xG MAE: 0.628
- Best pre-match coefficient candidate: applied_conservative
- Structural fixture reviews: Liverpool vs Nottingham Forest, Chelsea vs Brighton & Hove Albion, Leeds United vs Brentford, Ipswich Town vs Liverpool, Newcastle United vs AFC Bournemouth, Brentford vs Sunderland, Brighton & Hove Albion vs Leeds United, Nottingham Forest vs Tottenham Hotspur, Hull City vs Aston Villa, Everton vs Manchester United, Aston Villa vs Nottingham Forest, Chelsea vs Hull City, Crystal Palace vs Ipswich Town, Coventry City vs Brighton & Hove Albion, AFC Bournemouth vs Liverpool, Fulham vs Manchester United, Manchester United vs Tottenham Hotspur, Everton vs Chelsea, Brentford vs Liverpool, Newcastle United vs Aston Villa, Coventry City vs Fulham, Chelsea vs Tottenham Hotspur, Hull City vs Brentford, Liverpool vs Brighton & Hove Albion, Manchester United vs AFC Bournemouth, Sunderland vs Leeds United, Hull City vs Ipswich Town, Aston Villa vs Fulham, Newcastle United vs Everton, Fulham vs Newcastle United, Chelsea vs Leeds United, Newcastle United vs Arsenal, Manchester United vs Brentford
- Lineup reviews: Tottenham Hotspur (starting_xi_accuracy), Chelsea (starting_xi_accuracy/formation_accuracy), Coventry City (formation_accuracy), Hull City (formation_accuracy), Leeds United (formation_accuracy)
- Missing preferred route evidence: direct_transition, wide_delivery

## Adaptive learning audit

- Match Learning Cards: 104
- Error attribution: club_form_or_team_strength=8, draw_calibration_review=5, lineup_projection=23, model_supported=17, outcome_variance=51
- Chronological challenger validation matches: 84
- Challenger xG MAE improvement: -0.005761
- Challenger 1X2 Brier improvement: -0.000963
- Challenger promotion status: hold_champion
- Fast memory: lineup and formation state; medium memory: form and matchup execution; slow memory: structural review only.

## Promotion gate

Candidates eligible for review: 21

Research state updates automatically. Player Alpha, the 60/30/10 base, frozen predictions, code, and capital authorization do not.
