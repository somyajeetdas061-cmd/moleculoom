# Moleculoom — Architecture & Design

## Architecture

- Frontend: React 18 + JavaScript, Vite, Lucide icons, Recharts; responsive single-page app with section navigation.
- Backend: FastAPI; serves `/api/health`, Manus OAuth start/callback/session/logout and authenticated workspace routes; proxies read-only PubChem compound descriptor and FDA openFDA drug-label lookups, extracts uploaded PDF text with PyMuPDF, and proxies authenticated AI chat and note-generation requests to the managed platform LLM service.
- Runtime: Uvicorn serves the built Vite app from `dist/` and provides API routes on port 3000. During local development Vite proxies `/api` to FastAPI on port 8000.
- Identity: Manus OAuth uses the platform project ID, portal/API, and JWT secret. The application validates HS256 session JWTs, exact `appId`, expiry, and `openId`; first-time users are resolved with `GetUserInfoWithJwt` when needed. Session cookie is `webdev_app_session` with HTTPS `SameSite=None; Secure` attributes.
- State: managed MySQL-compatible database stores `mm_users` and one `mm_workspace` JSON payload per Manus `openId`. Chat, planner topics/completion/target, and quiz history hydrate only after account verification and are saved with debounced API writes. Legacy browser-local state is offered as an explicit opt-in import only.
- Access control: workspace read/write, AI chat, AI notes, and PDF extraction require the authenticated user dependency. FDA/PubChem lookups and AI model availability metadata contain no account data and remain public.
- AI: server-side calls use the managed platform OpenAI-compatible chat completion API (`MANUS_API_URL`, `MANUS_API_KEY`) with catalog-verified Gemini and GPT model IDs; no independent provider keys are sent to the frontend. Chat and notes are generated on demand, model identity is returned with outputs, and uploaded text is sent for inference only after an explicit generate action.
- Scientific data: compound descriptors are returned from PubChem PUG REST; drug labels are read from FDA openFDA. The UI shows source links and distinguishes education from care. No failed lookup falls back to invented scientific data.
- PDF: uploads are parsed in memory and text is not retained by the server; cap upload at 15 MiB and extraction at 40,000 characters.
- Discovery: public root page includes meaningful initial-HTML content and descriptive social metadata; absolute canonical/OG URLs and sitemap entries are set only after the real public origin is known. Private workspace responses are never emitted into public HTML.

## Design

**Selected direction: Clinical editorial workspace.** Alternatives considered: (a) clinical editorial workspace, <0.10; (b) neon biotech command center, <0.10; (c) academic paper notebook, <0.10. The brief explicitly specifies a bright, premium scientific SaaS dashboard, so use a composed editorial layout rather than dark or notebook-first alternatives.

- Design movement: contemporary clinical SaaS, softened by academic editorial hierarchy.
- Core principles: legibility before decoration; trustworthy source visibility; fast task switching; useful calm in dense subject matter.
- Color philosophy: deep navy anchors institutional trust; cyan indicates active science/data; lavender marks AI assistance; pale blue-gray backgrounds protect focus.
- Layout paradigm: fixed, collapsible left rail with a spacious, asymmetrically weighted workspace; dashboard modules use compact, varied cards rather than a centered marketing grid.
- Signature elements: small cyan status dots; lavender AI chips; thin molecular-node linework used sparingly in brand motifs.
- Interaction philosophy: immediate, reversible actions with explicit empty, loading, error, and source states; keyboard-friendly controls; no deceptive AI affordances.
- Animation: short 160–220 ms fades/slides, reduced-motion aware; avoid decorative perpetual motion.
- Typography system: Inter with system sans-serif fallback; bold compact titles, high-contrast body, small tracked uppercase labels.
- Brand essence: the organized learning and research desk for pharmaceutical sciences; precise, encouraging, dependable.
- Brand voice: concise and useful. “Your next concept, made clearer.” “Check the source before you cite.”
- Wordmark/logo: compact cyan molecule nodes paired with a navy compound wordmark.
- Signature brand color: cyan `#19C6D8`.
- Palette: navy `#101B35`, cyan `#19C6D8`, background `#F5F8FC`, white cards, purple `#7667E8`.

## Key routes / sections

Single-page sections: Overview, AI Tutor, Drug Explorer, Notes, MCQ Studio, Research, Molecular Explorer, Study Planner. API and asset paths are excluded from the page route manifest.
