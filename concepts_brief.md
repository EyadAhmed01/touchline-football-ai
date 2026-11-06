# Tactical Recruitment Fit

* **Author:** Codex
* **Date:** 2026-11-06

## Overview

Touchline will add a single-vacancy recruitment brief inside the existing Recruitment AI workspace. A manager will declare a formation, game style, analytical role lens and practical filters. The system will return a short, auditable ranking from the current Premier League provider cohort and show the exact observed metrics behind each candidate.

The feature will not claim that formation or style proves a player's real tactical role. Those selections are decision context. The ranking remains based on the chosen role lens and current source fields. Every result will state what the data cannot measure and what staff must verify with video, training and independent medical or contract information.

## Analysis

The main product problem is fragmentation rather than the absence of another model. Touchline already has a transfer ranker, player similarity, scouting evidence and a tactical sandbox, but managers must translate between them themselves. The new flow should connect those tools around one concrete question: which current player records deserve review for one vacancy?

The source imposes hard limits. Fantasy Premier League provides broad position classes, current-season totals, derived per-90 rates, a fantasy-game price and provider availability fields. It does not provide transfer fees, wages, contracts, preferred foot, exact positions, passing security, pace, pressing actions, tracking, medical evidence or future performance. A tactical-looking score must not hide these gaps.

The safest model is therefore a formation-aware statistical shortlist rather than a tactical-fit prediction. Formation and style explain the manager's intended context. The manager explicitly chooses the analytical role lens. The server applies the existing role weights to one current cohort snapshot, uses hard filters for minimum minutes, provider status, excluded club and maximum FPL price proxy, and ranks by role-fit percentile only. Evidence strength and provider availability are displayed separately rather than blended into football fit.

One composite endpoint should load the provider cohort once and return the shortlist, supporting evidence, trade-offs, provenance and limitations. This reduces repeated provider calls, serverless work and database rate-limit writes. The first version remains ephemeral and reuses the existing shortlist save action, so it needs no database migration.

## Goals vs. Non-Goals

### In-scope goals

* Fill one manager-declared vacancy at a time.
* Accept formation, style and one explicit analytical role lens.
* Apply minimum-minutes, club, provider-status and FPL-price-proxy constraints.
* Return five to ten candidates with observed per-90 evidence, favorable cohort percentiles, review questions, minutes and evidence strength.
* Carry provider name, retrieval time, stale status, cohort size, rules version, exact weights and limitations in the response.
* Keep the feature usable on a narrow phone and accessible by keyboard.
* Use one authenticated, rate-limited request and deterministic computation with no LLM cost.

### Out-of-scope non-goals

* Predicting transfer success, future performance or match results.
* Estimating fees, wages, contracts, affordability or attainability.
* Giving medical diagnoses, recovery dates or independent fitness clearance.
* Inferring exact CB/LB/RB, preferred side, foot, personality or tactical adaptation.
* Optimizing a whole squad or starting eleven.
* Changing role weights based on formation or style without validated data.
* Persisting complete ranking snapshots or generated prose.

## Alternatives Weighed

* **A fourth top-level workspace:** rejected because it duplicates Recruitment AI and adds navigation and mobile complexity.
* **A new formation-conditioned score:** rejected because the source does not measure enough tactical behaviors to validate it.
* **A transfer-budget input:** rejected because FPL price is a fantasy-game comparison proxy, not a transfer fee.
* **Availability inside the fit score:** rejected because provider status is not football ability or medical evidence.
* **An LLM-generated report:** rejected for the first version because deterministic evidence templates are cheaper, traceable and do not hallucinate.
* **Saving full decision rooms:** deferred because the existing shortlist covers the immediate persistence need and avoids a production database migration.

## Key Decisions & Staging for Next Steps

1. Add a Vacancy Brief mode inside Recruitment AI; keep Player Explorer as the advanced existing mode.
2. Add one `brief` AI endpoint that calls one provider snapshot and one deterministic ranking function.
3. Make formation and style descriptive context only. The role lens is the ranking contract.
4. Label monetary data “FPL price proxy” everywhere.
5. Keep availability as a hard filter and separate provider badge.
6. Show top supporting metrics and bottom review dimensions with exact values and percentiles.
7. Show unmeasured tactical requirements beside the result so managers know what still needs video or staff review.
8. Reuse the existing saved-player shortlist; add no schema in this release.
9. Add unit, API, security and public-interface tests before deployment.
