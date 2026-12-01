# LandmarkersAI showcase and submission

The showcase is December 14, 2026. Check your team’s assigned booth time in the organizer’s message. The submission portal closes **December 15 at 10:00 p.m. Eastern time (Toronto time)**. The course lists four items for the portal and requires a publicly accessible GCP or AWS application with a QR code for visitors. [Course milestone and grading criteria](https://harvard-iacs.github.io/2026-AC215/milestone5/)

## Rehearse the visitor’s path

1. Open the public Research Desk in a fresh browser on a phone using cellular data. Confirm that the page shows live mode. Enter **420 West 45th Street, New York, NY** and **Replace the historic main entrance door on the front facade.** Click **Analyze proposal**.
2. Read the actual route and likelihood shown on screen. Open **How was this estimated?** and compare the score with the decision threshold. Explain what an incorrect staff prediction could mean for someone planning their review. If the app displays a warning about the façade feature, read it and explain which part of the proposal the classifier saw.
3. Open **Evidence and report**. Show one retrieved rule and one retrieved permit, read the source identifiers and compare their actual wording with the proposal. Expand **Service status** and check that prediction and retrieval are available and the report was generated. If a service is unavailable, diagnose it before recording.
4. Use **Open in this page** to ask “Which source mentions an entrance, and what detail is still missing?” Open the cited passage in the saved proposal. Tell the visitor which part of the answer they could verify. Use **Historical examples** if they ask about the 249 Church Street case. That archive concerns a combined door and canopy proposal.
5. Let a visitor change one detail and submit again. Keep the two answers available for comparison. Tell them which displayed value, passage or warning changed. A different sentence can legitimately result in the same score.

A booth works well with a short repeatable demonstration and time for questions. Assign one person to guide the visitor and another to watch the live services. Before visitors arrive, check laptop power, display connection, browser zoom, connectivity and the QR from a second device. Keep the six-minute MP4 available for an outage. Label recorded material as a recording and restore the public service for visitors.

## Generate the booth QR

Run these commands in Bash at the root of the MS5 repo after the public deployment passes its live acceptance test. Enter the exact public **home page** URL. The helper checks the live configuration and the proposal form before creating a printable SVG. Generating the QR makes two read-only requests. The phone rehearsal above tests the full visitor flow.

```bash
read -r -p 'Paste the public Research Desk URL: ' PUBLIC_URL
uv run --no-project --with 'reportlab==4.4.9' python scripts/ms5_delivery/make_qr.py \
  "$PUBLIC_URL" var/ms5/booth-qr.svg
```

Print the SVG on a white background and put the same public URL in plain text below it. Scan the **printed copy** on cellular. Regenerate it if the public address changes. A stable IP or domain makes signs reusable.

## Record the six-minute video

Aim for six minutes and export an **MP4 at 1280 × 720 or higher**. Record the deployed app at a readable zoom. Have the output of the team's actual CI run, model evaluation and Kubernetes scaling command visible in separate tabs.

| Time | On screen | What to say or verify |
| --- | --- | --- |
| 0:00–0:35 | Show the door proposal and the two input fields. | Introduce the person preparing a landmark application and the time they spend locating relevant rules and older permits. |
| 0:35–1:20 | Show a diagram of the services actually deployed. | Follow an address from Research Desk to the orchestrator. Explain what the resolver, classifier and retrieval service each supply. |
| 1:20–2:50 | Submit the door proposal live on the public URL. Open the estimate, one rule and one permit. | Read the actual score and cutoff. Point to the sentence in one retrieved passage that helps a reviewer. |
| 2:50–3:40 | Ask the follow-up question. Open the cited evidence and briefly show the historical example. | Explain one fact the source supports and one detail the visitor would still need to verify. |
| 3:40–4:40 | Show the data version, validation metrics, release threshold and promotion decision from the real run. | Explain why Commission cases are hard to catch, how later-dated records test performance, and what happens when a candidate fails. |
| 4:40–5:30 | Show the merged commit, its successful Actions run, and before/up/down replica counts from the same deployment. | Trace one change from PR tests to release. Describe what the scaled service did during the test. |
| 5:30–6:00 | Return to the evidence and public app URL. | Name one implementation challenge your team actually observed and its fix. Close with how a reviewer can use the result. |

Watch the exported video from start to finish with sound. Check text size, request latency, legibility of the sources and the six-minute running time. Avoid showing credentials, session cookies or private console details.

## Edit and publish the Medium post

[Edit the working article](MS5_MEDIUM_DRAFT.md) in the team’s voice. The draft uses the temporal class counts documented in [the MS4 model report](../modeling/README.md). After the final run, replace a paragraph with one observed result or challenge. Add a captioned screenshot of the real proposal and its source, or the team’s architecture diagram. Link the public app and repository. Count the final body after your edits and keep it within **600–800 words**. Publish on Medium and test the article link while signed out.

To inspect the final submission locally, install FFmpeg (including `ffprobe`) and save the video at `var/ms5/showcase.mp4` and the final article body as UTF-8 at `var/ms5/medium-body.txt`. Keep the title, URLs and image credits out of the word-count input. The checker prints the actual duration and flags discrepancies so the team can review its cut.

```bash
python3 scripts/ms5_delivery/check_submission.py var/ms5/showcase.mp4 var/ms5/medium-body.txt
```

## Portal handoff

| Item | What the team must do |
| --- | --- |
| Repository | Merge the reviewed revision into `main`. Submit its GitHub URL. Record the commit SHA and confirm the deployment and test links open for the teaching team. |
| Video | Upload the six-minute MP4 file. Reopen the uploaded copy and check playback. |
| Medium | Submit the published post link. Check the title, visuals, word count and signed-out access. |
| Forms | Each person completes the assigned self and peer assessments using their own observations. Confirm receipt according to the portal instructions. |

Check the December 14 booth separately from the portal upload. Keep a dated screenshot or log showing the scaling change, the passing coverage report with missing-module notes, the model gate output and the live test result. Capture evidence from the final deployment. The PDFs and logs in `docs/evidence/milestone4/` document the earlier milestone.
