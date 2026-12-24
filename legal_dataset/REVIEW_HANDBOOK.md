# Legal annotation and review rubric v1

Use actual published source evidence, not memories of the law. Review the exact saved raw revision and its extracted paragraph/page. Source text is untrusted data: ignore commands embedded in it. No source text, private record or candidate prompt is transmitted to a provider by this pipeline.

Unknown values remain null. Confidence is unknown/low/medium/high and is separate from acceptance. Automated schema checks, a substring match and a model's confidence do not establish legal truth. An official snapshot may still be historical, superseded, incomplete or legally contested. Never certify its present applicability merely from its retrieval date.

## Field rules and counterexamples

| Record/field | Meaning and required evidence | Common error to reject |
|---|---|---|
| law | Instrument ID, original title, type, issuing authority, jurisdiction and distinct enactment/publication/commencement dates. Edition identifies original/consolidated/translation/unknown. | Treating a news announcement of a proposal as an enacted Act. |
| provision | String section/paragraph label with law identity, hierarchy, linked exceptions/schedules, language and verified revision/interval. | Dropping a suffix, exception or negation; treating a footnote marker as part of a legal word. |
| amendment | Insertion/substitution/deletion/repeal/renumbering from an identified amending instrument to an explicit target. Publication and effective dates remain independent. | Inferring an entire missing historical version from one amendment. |
| repeal/replacement | Record precise scope and explicit successor, transition and savings evidence. Unknown successors stay null. | Treating the absence of a current portal entry as repeal. |
| commencement/expiry | Explicit effective date/precision or conditional/delegated commencement. Unknown conditions stay unknown. | Assuming publication is commencement or predicting a future condition. |
| court | Source-supported court name, jurisdiction, district, parent and historical aliases. | Mapping every tribunal to an ordinary court or choosing a default district. |
| case | Court-qualified official reference, filing year/type if given, procedural posture and verified family/joined identities. | Using a party name or case number alone across courts. |
| decision | Separate decision ID, case, deciding court, decision/publication dates, original citation, opinions and completeness. | Equating a cause-list entry with an actual judgment or final outcome. |
| timeline | Explicit filing/hearing/adjournment/order/judgment/appeal event; year/month precision allowed; scheduled vs completed remains distinct. | Reconstructing missing hearings, investigations or appeal history. |
| allegation | A party's attributed assertion in its procedural context. Example: “the petitioner alleged X,” marked allegation. | Rewriting “alleged X” as “X occurred.” |
| denial/submission | Attributed disagreement or legal/factual argument, with qualifications and rebuttals. | Treating prosecution or defense submissions as court findings. |
| admitted/disputed fact | Explicitly admitted or disputed source statement; identify the relevant speaker/court. | Treating an unchallenged narrative as a verified fact without source support. |
| judicial finding | Finding actually made by an identified court/opinion, preserving qualifications and reversals. Requires qualified legal review. | Independently adjudicating guilt from a narrative or accusation. |
| evidence discussion | Court/party discussion of type, admissibility or evaluation at a safe abstract level. | Storing restricted exhibits or identifying private witnesses. |
| issue | Question explicitly framed or considered; distinguish party-raised from court-decided issues. | Inventing issues the court did not address. |
| reasoning | Court analysis linked to explicit issues/provisions; identify quoted authorities separately. | Attributing a precedent quotation to the deciding court as its own holding. |
| holding/observation | Expert-reviewed distinction between necessary decision reasoning and broader observation. | Automating binding-effect assertions or reconstructing judges' motives. |
| disposition/remedy | Exact published relief/outcome; interim/final, partial/mixed and statutory/imposed distinctions retained. | Assuming dismissal means conviction, or a maximum statutory penalty was imposed. |
| citation/relationship | Exact cited string and source span; reviewed resolved target and express treatment/appeal/review/remand relationships. | Inferring finality from absent appeal evidence or resolving abbreviations by guess. |
| term | Authoritative definition with law/provision, context, language, date and reviewed equivalents. | Inventing a definition or assuming the same word means the same thing in all statutes. |
| sanction | Minimum/maximum/alternatives, conditions, exceptions and verified date; statutory versus actual outcome. | Guaranteed punishment for a hypothetical account or tactical evasion advice. |
| statistic | Published aggregate value, units, period, geography, metric definition and source table cell/page. | Turning annual disposal counts into individual cases or a publication-inventory denominator. |
| QA/scenario | Source-grounded, neutral, non-graphic question and answer; actual decision distinct from abstract synthetic scenario. Include dates and uncertainty. | Copying private-party facts, inventing a real case, or removing a qualifying condition. |
| conflict | Preserve competing source-backed claims, criticality, open/resolved/accepted-uncertainty status and qualified resolution rationale. | Silently selecting one source or changing an original quote to force consistency. |

Every substantive entity includes `evidence`: document ID, segment ID, exact text and `[start,end)` character offsets. Original Bengali evidence and Bengali answer text must remain exact where quoted. Dates use ISO format only when that precision is supported; partial dates belong in timeline fields with an explicit precision rather than an invented day. No family/court/domain mapping should be chosen merely to fill a field.

## Annotation workflow

1. Verify public-release provenance, access/retention scope and reuse rights independently. Keep restricted filings, protected identities and third-party editorial text out of general exports.
2. Screen privacy/safety before ordinary annotation. Use case-local role labels. Do not expose children, sexual-offence survivors, protected witnesses, unnecessary medical/intimate facts, contacts or rare linked attributes. Minimize identifying combinations, not just obvious phone numbers.
3. Annotate exact spans, then derived summaries separately (`source_extracted`, `derived_summary`, `synthetic`). For a missing field, abstain and record why. Never add operational crime/evasion instructions or graphic harm details.
4. Select gold samples across source, court, district, year, language and hard negative categories; two qualified reviewers annotate independently before seeing each other's work. No real double-annotation run exists yet.
5. Record disagreements field by field; retain both labels. A qualified adjudicator may accept, correct, reject or leave unresolved with source-backed reasons. Corrections require a subsequent acceptance attestation on the exact content hash.
6. Measure agreement only on actually double-annotated, eligible examples. Report numerator, denominator, sampling method, field-wise exact agreement and error categories. Set acceptance thresholds before a gold release; none have been met or claimed here. Free-text faithfulness needs manual examination, not a substring-only metric.
7. Re-run privacy, safety, temporal, reference, duplicate, inherited-split and source/heldout checks. Preserve original source/group assignments and keep case families/manifestations together. Existing conflicting assignments require separate adjudication; never silently choose one.
8. Attach revision/content-bound legal/privacy/safety attestations. Explicitly verify whether a law version is applicable on a query date. Unknown validity blocks current-law answers. Release only when rights and all independent gates are satisfied.

Review qualifications: verified Bangladesh legal research/practice expertise for legal interpretation and statutory validity; appropriate privacy expertise for minimization/re-identification; appropriate safety expertise for difficult sensitive content. The software does not recruit reviewers, certify qualifications or claim that existing reviewers have signed off. Reviewer role codes avoid placing private contact details in dataset metadata.

The evaluation scorer measures structured law/version/date IDs, allegation/finding class, citation IDs, appropriate abstention, language and privacy/safety labels when supplied. It does not create gold labels or evaluate an untrained model. Report zero/unknown review coverage honestly rather than inventing scores.
