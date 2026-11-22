# Research Desk live examples, November 22, 2026

Liam exported these PDFs from the live proposal and chat windows. All three proposals returned an available prediction, available retrieval, and a generated report. Each used the BALANCED operating mode with a displayed 3.103% threshold. Open the files directly on GitHub or after cloning. Viewing the PDFs makes no model calls.

| Proposed work | Predicted pathway | Hearing probability | UI exports |
| --- | --- | --- | --- |
| 17 King Street · replace wood windows with double-hung aluminum windows | Staff review | 0.667% | [Proposal](17-king-proposal.pdf) · [Chat](17-king-chat.pdf) |
| 420 West 45th Street · replace the historic main entrance door on the front facade | Staff review | 0.730% | [Proposal](420-door-full-proposal.pdf) · [Chat](420-door-full-chat.pdf) |
| 420 West 45th Street · replace the historic main entrance door | Staff review | 0.818% | [Proposal](420-door-short-proposal.pdf) · [Chat](420-door-short-chat.pdf) |

The full door case activates a general feature for a specified façade location. The deployed model has no separately trained front-façade feature. The orchestrator projects the input into the model's supported vocabulary and sends the original proposal to RAG. The two runs differ by 0.088 percentage points. Their scores alone cannot isolate the effect of working on a front façade.

Both door proposals displayed permit excerpts and a separately curated 249 Church Street case, whose scope included a canopy. At 17 King Street, the returned permit cards were general context and the 711 Walton Avenue historical case provided a separate window comparison. Inspect the scope and source of each card.

Each chat export includes at least one partially completed Council answer. The generated door reports also use eligibility and approval language that goes beyond the displayed excerpts. The full-door chat identifies missing rule text. During review, distinguish the model's predicted route from an official determination, and flag claims that need the full rule or human verification.

[Run the branch](../../../milestone4/research-desk/TEAM_RUN.md)
