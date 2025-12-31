# Future Improvements

This backlog captures enhancements that stretch beyond the current sprint but would materially improve CLARITY Convertor's reliability and user experience.

## 1. Async Conversion Pipeline
**Goal:** Let users safely close the browser tab while conversions run in the background.

**Suggested Steps**
1. **Decouple upload from processing**  
   - Accept the PDF, stash it (filesystem or object storage), and respond immediately with a `202 Accepted` plus a job identifier.
2. **Queue the work**  
   - Enqueue the conversion job (Celery, RQ, Dramatiq, or a lightweight in-process worker) so the FastAPI request thread isn’t tied up for minutes.
3. **Track job state**  
   - Persist job metadata (status, timestamps, errors) and surface it via `/jobs/{id}`. Polling or server-sent events can reflect progress in the UI.
4. **Notify frontend**  
   - Update the React app to show the “pending → processing → complete” lifecycle, refresh the conversion session list when it finishes, and allow the user to come back later using the job id.
5. **Timeouts & retries**  
   - Implement retry logic for transient Ollama failures, and cap per-page processing to avoid runaway tasks.

_Result:_ Uploading becomes a quick operation; long-running conversions no longer depend on the browser remaining open.

## 2. Rich Progress Feedback
- Stream per-page status from the worker to the UI (websocket or SSE) so large PDFs show tangible progress.
- Store intermediate results so partially processed sessions can resume if the worker crashes.

## 3. Conversion Quality Improvements
- Explore hybrid approaches: text extraction fallback + vision model when equations or diagrams are detected.
- Add validation and cleanup passes on the LaTeX output before saving, catching malformed environments early.

## 4. Operational Tooling
- Add `/health` checks that verify database, storage, and Ollama connectivity in one call.
- Integrate the `check_ollama_endpoint.py` script into CI or a scheduled job to alert on model downtime.

## 5. Security & Access
- Replace seeded credentials with a first-run onboarding flow.
- Enable audit logging for conversion access/modification events.

Contributions are welcome—open a GitHub issue referencing one of these tracks to discuss implementation details.
