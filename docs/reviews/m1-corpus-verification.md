# M1 corpus verification ? 19 December 2026

**Decision for review** ? Keep the current benchmark intact. Choosing fewer whole PDFs cannot satisfy the Week 5 document limits. Only three searchable copies fall within the specified size range under the count below. Even the largest qualifying topic would need at least five.

The learner reports instructor approval for government policies as the domain. Approval for publicly available sources, reuse rights and acceptance of standalone policy extracts are separate questions. No file-level project permission record was found in the [inventory](../milestones/M1/04-corpus-inventory.md). This is an evidence gap, not a determination that reuse is prohibited.

## Requirements checked

| M1 project and guide | Evidence | Finding |
|---|---|---|
| 10?30 documents | 36 filename-matched original/searchable pairs. Each pair counts once. | Six over the maximum |
| 500?3,000 words each | 31 long, 2 short and 3 in range (14, 19, 25) | Fails as a collection |
| Multiple topics with five or more documents each | Candidate grouping below. No approved topic map located. | Possible before size filtering. Impossible after filtering whole PDFs |
| Employee Q&A | All 36 files referenced by the 400-case v2 set. All referenced page numbers are within PDF bounds. | Demonstrates coverage only. Validate relevance to the chosen employee tasks and check answer support manually. |
| 16 answerable questions and four edge cases | All 400 rows are marked answerable. Each references one distinct PDF, including all 200 medium rows. | Cross-document and refusal coverage for the required 8/8/4 set remains unverified. Use personally written questions and answers. |
| Project-use approval and internal scope | Domain approval reported. Public-source exception and per-file rights evidence outstanding. | Record the instructor clarification and the source, issuer and permitted use for each selected item. |

## Topic coverage

This is a diagnostic grouping by filename, not a proposed final scope. Each file is counted once. Broad groups may overstate coverage of a narrower employee task.

| Candidate topic | PDF IDs | All | In range |
|---|---|---:|---:|
| Rural development and agriculture | 01, 02, 11, 16, 17, 33, 35 | 7 | 0 |
| Urban services and environment | 06, 07, 26, 27, 28 | 5 | 0 |
| Health, nutrition and social support | 03, 21, 22, 23, 24, 25, 31 | 7 | 1 |
| Employment, skills and economic security | 04, 05, 09, 29, 34, 36 | 6 | 0 |
| Public administration and legal services | 10, 12, 14, 15, 30 | 5 | 1 |
| Other sector policies (not a topic) | 08, 13, 18, 19, 20, 32 | 6 | 1 |

## Counting method and limits

PyMuPDF extracted the embedded text of both versions without fresh OCR. Following the default English filter, Devanagari spans were removed and affected lines with no Latin letters skipped. The primary estimate counts whitespace-separated tokens containing an ASCII letter or digit, including numbers and repeated headers. Original counts measure extractable text only. Zero does not mean an empty scan. The searchable copy is the retrieval input.

As a sensitivity check, counting only tokens containing letters moves 12 from 3,056 to 2,842 and 25 from 525 to 483. Both show OCR artifacts. Review those two against the rendered pages. Only 14 and 19 pass both methods. No counting convention here is mandated by the course. The 24 pages without embedded text across six searchable files may be blank, decorative or image-only. Inspect them before relying on those files.

## Document results

| PDF | Pages | No text | Original words | Searchable words | Size | Cases |
|---|---:|---:|---:|---:|---|---:|
| [01_PM-KISAN-Revised-Guidelines](../searchable_pdfs/official_policy_pdfs/01_PM-KISAN-Revised-Guidelines.pdf) | 12 | 0 | 4,246 | 4,315 | Long | 12 |
| [02_PMAY-G-Implementation-Framework](../searchable_pdfs/official_policy_pdfs/02_PMAY-G-Implementation-Framework.pdf) | 161 | 0 | 26,819 | 39,137 | Long | 12 |
| [03_PM-JAY-Portability-Guidelines](../searchable_pdfs/official_policy_pdfs/03_PM-JAY-Portability-Guidelines.pdf) | 2 | 0 | 315 | 315 | Short | 4 |
| [04_National-Education-Policy-2020](../searchable_pdfs/official_policy_pdfs/04_National-Education-Policy-2020.pdf) | 66 | 0 | 39,593 | 39,593 | Long | 12 |
| [05_Atal-Pension-Yojana-Guidelines](../searchable_pdfs/official_policy_pdfs/05_Atal-Pension-Yojana-Guidelines.pdf) | 21 | 0 | 6,134 | 6,134 | Long | 12 |
| [06_PMAY-U-2-Operational-Guidelines](../searchable_pdfs/official_policy_pdfs/06_PMAY-U-2-Operational-Guidelines.pdf) | 112 | 5 | 30,057 | 30,057 | Long | 12 |
| [07_PM-Surya-Ghar-Guidelines](../searchable_pdfs/official_policy_pdfs/07_PM-Surya-Ghar-Guidelines.pdf) | 59 | 0 | 15,399 | 16,582 | Long | 12 |
| [08_National-Logistics-Policy-2022](../searchable_pdfs/official_policy_pdfs/08_National-Logistics-Policy-2022.pdf) | 29 | 0 | 6,609 | 6,609 | Long | 12 |
| [09_PMEGP-Revised-Guidelines](../searchable_pdfs/official_policy_pdfs/09_PMEGP-Revised-Guidelines.pdf) | 29 | 0 | 10,163 | 10,163 | Long | 12 |
| [10_CPGRAMS-Public-Grievance-Guidelines](../searchable_pdfs/official_policy_pdfs/10_CPGRAMS-Public-Grievance-Guidelines.pdf) | 11 | 0 | 3,918 | 3,918 | Long | 12 |
| [11_District-Panchayat-Development-Plan-SOP](../searchable_pdfs/official_policy_pdfs/11_District-Panchayat-Development-Plan-SOP.pdf) | 30 | 0 | 6,902 | 7,017 | Long | 12 |
| [12_National-Data-Sharing-and-Accessibility-Policy](../searchable_pdfs/official_policy_pdfs/12_National-Data-Sharing-and-Accessibility-Policy.pdf) | 16 | 0 | 17 | 3,056 | Long | 12 |
| [13_Defence-Acquisition-Procedure-2020](../searchable_pdfs/official_policy_pdfs/13_Defence-Acquisition-Procedure-2020.pdf) | 681 | 0 | 208,793 | 209,885 | Long | 12 |
| [14_Indian-Community-Welfare-Fund-Scheme](../searchable_pdfs/official_policy_pdfs/14_Indian-Community-Welfare-Fund-Scheme.pdf) | 6 | 0 | 1,964 | 1,964 | In range | 12 |
| [15_Passports-Rules-1980](../searchable_pdfs/official_policy_pdfs/15_Passports-Rules-1980.pdf) | 62 | 0 | 43,743 | 43,743 | Long | 12 |
| [16_VB-G-RAM-G-Act-2025](../searchable_pdfs/official_policy_pdfs/16_VB-G-RAM-G-Act-2025.pdf) | 31 | 0 | 0 | 13,873 | Long | 12 |
| [17_VB-G-RAM-G-Commencement-Notification](../searchable_pdfs/official_policy_pdfs/17_VB-G-RAM-G-Commencement-Notification.pdf) | 2 | 0 | 168 | 168 | Short | 4 |
| [18_Khelo-India-Operational-Guidelines](../searchable_pdfs/official_policy_pdfs/18_Khelo-India-Operational-Guidelines.pdf) | 93 | 0 | 18,542 | 18,908 | Long | 12 |
| [19_Cultural-Function-and-Production-Grant-Guidelines](../searchable_pdfs/official_policy_pdfs/19_Cultural-Function-and-Production-Grant-Guidelines.pdf) | 5 | 0 | 1,158 | 1,158 | In range | 4 |
| [20_Swadesh-Darshan-2-Guidelines](../searchable_pdfs/official_policy_pdfs/20_Swadesh-Darshan-2-Guidelines.pdf) | 54 | 3 | 7,753 | 7,753 | Long | 12 |
| [21_ADIP-Scheme-Guidelines](../searchable_pdfs/official_policy_pdfs/21_ADIP-Scheme-Guidelines.pdf) | 18 | 0 | 5,141 | 5,141 | Long | 12 |
| [22_PM-JANMAN-Operational-Guidelines](../searchable_pdfs/official_policy_pdfs/22_PM-JANMAN-Operational-Guidelines.pdf) | 33 | 0 | 7,677 | 7,730 | Long | 12 |
| [23_Mission-Shakti-Guidelines](../searchable_pdfs/official_policy_pdfs/23_Mission-Shakti-Guidelines.pdf) | 119 | 0 | 26,919 | 27,069 | Long | 12 |
| [24_Saksham-Anganwadi-and-Poshan-Guidelines](../searchable_pdfs/official_policy_pdfs/24_Saksham-Anganwadi-and-Poshan-Guidelines.pdf) | 77 | 0 | 17,488 | 17,488 | Long | 12 |
| [25_Poshan-Guidelines-Revision](../searchable_pdfs/official_policy_pdfs/25_Poshan-Guidelines-Revision.pdf) | 3 | 0 | 439 | 525 | In range | 4 |
| [26_Jal-Jeevan-Mission-2-Guidelines](../searchable_pdfs/official_policy_pdfs/26_Jal-Jeevan-Mission-2-Guidelines.pdf) | 200 | 6 | 0 | 69,152 | Long | 12 |
| [27_AMRUT-2-Operational-Guidelines](../searchable_pdfs/official_policy_pdfs/27_AMRUT-2-Operational-Guidelines.pdf) | 69 | 1 | 15,087 | 15,866 | Long | 12 |
| [28_National-Clean-Air-Programme](../searchable_pdfs/official_policy_pdfs/28_National-Clean-Air-Programme.pdf) | 122 | 4 | 29,418 | 31,007 | Long | 12 |
| [29_Code-on-Social-Security-2020](../searchable_pdfs/official_policy_pdfs/29_Code-on-Social-Security-2020.pdf) | 116 | 0 | 62,488 | 62,488 | Long | 12 |
| [30_NALSA-Free-Legal-Services-Regulations](../searchable_pdfs/official_policy_pdfs/30_NALSA-Free-Legal-Services-Regulations.pdf) | 12 | 0 | 4,022 | 4,022 | Long | 12 |
| [31_National-Food-Security-Act-2013](../searchable_pdfs/official_policy_pdfs/31_National-Food-Security-Act-2013.pdf) | 18 | 0 | 7,526 | 7,526 | Long | 12 |
| [32_National-Disaster-Management-Plan-2019](../searchable_pdfs/official_policy_pdfs/32_National-Disaster-Management-Plan-2019.pdf) | 384 | 5 | 120,977 | 122,259 | Long | 12 |
| [33_PMFBY-and-RWBCIS-Guidelines](../searchable_pdfs/official_policy_pdfs/33_PMFBY-and-RWBCIS-Guidelines.pdf) | 190 | 0 | 90,485 | 90,637 | Long | 12 |
| [34_PMKVY-4-Guidelines](../searchable_pdfs/official_policy_pdfs/34_PMKVY-4-Guidelines.pdf) | 68 | 0 | 15,842 | 16,156 | Long | 12 |
| [35_PMGSY-IV-Guidelines](../searchable_pdfs/official_policy_pdfs/35_PMGSY-IV-Guidelines.pdf) | 37 | 0 | 14,358 | 14,358 | Long | 12 |
| [36_PM-SVANidhi-Scheme-Guidelines](../searchable_pdfs/official_policy_pdfs/36_PM-SVANidhi-Scheme-Guidelines.pdf) | 15 | 0 | 3,662 | 3,662 | Long | 12 |

## Next decision

Ask whether separately titled, self-contained excerpts of public government policies may count as M1 documents. If approved, preserve source pages, applicable exceptions, publication dates, permission evidence and parent identifiers. Use two or more coherent subjects with at least five eligible documents each. Recheck the final files and verify cross-document questions require genuinely distinct sources. Avoid counting retrieval chunks as documents. If excerpts are excluded, select additional qualifying whole documents.
