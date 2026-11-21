# Milestone 3 orchestrator evidence

## 17 King Street end-to-end request

The authenticated Cloud Run `/analyze` request returned HTTP 200. The saved response includes the property lookup, Vertex prediction, retrieved evidence, and generated report.

| Item | Observed result |
|---|---|
| Endpoint | [https://orchestrator-service-revised-rag-54uvuewzoq-uc.a.run.app/analyze](https://orchestrator-service-revised-rag-54uvuewzoq-uc.a.run.app/analyze) |
| Deployed source confirmed by Nick | `deploy-test-2026111002` at `f9e7ad8c0560b1975ba6fbc7cdf0679186f63ad7` |
| Captured Cloud Run traffic | 100% to `orchestrator-service-revised-rag-00007-bsg` |
| Resolved property | 17 KING STREET, MANHATTAN |
| BBL | `1005200040` |
| LPC lookup | `BBL`, 1 match |
| Designation | Charlton-King-Vandam Historic District |
| Model status | `VERTEX_AI_ENDPOINT` |
| Predicted review pathway | `STAFF` |
| Commission hearing probability | 0.667160%, shown as 0.7% in the report |
| Model threshold | 3.102591% |
| Retrieved rule | Window replacement excerpt from §2-14 |
| Retrieved permit records | `LPC-22-11943`, `LPC-25-02414` |

Nick confirmed that `f9e7ad8` on `deploy-test-2026111002` was the deployed version. The saved Cloud Run metadata listed 100% of traffic on `orchestrator-service-revised-rag-00007-bsg`.

## Request body

```json
{
  "address": "17 King Street, New York, NY",
  "proposed_work": "Replace existing wood windows with double-hung aluminum windows",
  "operating_mode": "standard"
}
```

## Generated report from `response.json`

### LPC Compliance Report: 17 King Street

**Property Context:** 17 King Street, Manhattan (Historic District)
**Proposed Work:** Replacement of existing wood windows with double-hung aluminum windows.

---

#### 1. Regulatory Analysis and Rule Citations
The proposed replacement of wood windows with aluminum windows at 17 King Street is governed by **§2-14** of the Landmarks Preservation Commission rules.

According to **§2-14(B)**, at small residential and commercial buildings in historic districts, straight- and arch-headed, double-hung wood windows that historically featured no divided lights (no muntins) may be replaced with windows of a different material, including aluminum, provided the following conditions are met:
*   **Material Restriction:** The replacement material must not be vinyl.
*   **Brickmold Retention:** The historic wood brickmolds must be retained or replicated in wood, aluminum, or fiberglass.
*   **Installation Plane:** The new windows must be installed in the same plane as the historic window.
*   **Finish:** The window and brickmolds must have a matching finish that replicates the historic finish.

*Note: If the windows are classified as "Special Windows," the Commission may require an exact match of the original material.*

#### 2. Review Pathway Prediction
*   **Predicted Review Pathway:** STAFF
*   **Commission Hearing Probability:** 0.7%
*   **Operating Mode:** Standard

The proposal is eligible for Staff-level review provided the application demonstrates full compliance with the material, installation, and finish requirements outlined in **§2-14(B)**.

#### 3. Historical Permit Precedents
The provided records (LPC-22-11943 and LPC-25-02414) pertain to projects involving the repair of wood features, masonry, and mechanical equipment. While these dockets confirm the issuance of a "Certificate of No Effect" for various exterior alterations, they do not contain specific precedents for the replacement of wood windows with aluminum at the subject property. Compliance for this application must rely strictly on the criteria set forth in **§2-14(B)**.

#### 4. Recommendation
To proceed with a Staff-level approval, the applicant must submit documentation confirming:
1.  The historic configuration of the windows (confirming the absence of divided lights).
2.  The retention or replication of historic brickmolds in an approved material.
3.  The specific finish of the proposed aluminum windows to ensure it replicates the historic wood finish.
