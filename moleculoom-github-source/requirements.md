# Product requirements — Moleculoom

## Audience and product
A responsive pharmaceutical education and research workspace for B.Pharm/M.Pharm students, researchers, pharmacy educators, and healthcare learners. Professional scientific SaaS appearance using the requested navy/cyan/purple palette.

## Primary capabilities
- Dashboard with welcome, functional navigation/search, feature cards, and study progress.
- Pharmacy Tutor with suggested prompts, account-persistent chat history, short/detailed style, copy and clear actions, and secure live Gemini and GPT model selection. Identify live model-generated answers and provide educational, non-clinical safety guidance.
- Drug Explorer search by name with sourced label details, readable empty/error/loading states, and educational-not-medical-advice disclaimer. Never invent a drug label when source lookup fails.
- Notes workspace that generates revision notes, summaries, key definitions, and exam questions from a topic or in-memory PDF text using Gemini or GPT. Clearly identify generated notes and warn users that model output must be verified.
- MCQ Studio with configurable subject/topic/difficulty/count, answer reveal, explanations, score, and account-persistent quiz history. Clearly identify the questions as sample/demo content.
- Research Assistant for draft planning prompts and summaries; mark suggestions as AI demo and require source/claim verification.
- Molecular Explorer lookup by compound or SMILES, displaying only source-returned descriptors/structure with provenance; never substitute guessed values.
- Study Planner for subjects/topics, due dates, completion state, daily target/progress, reminders/overdue indicators, and visual progress; planner state belongs to the signed-in account.
- Responsive navigation, interactive controls, loading and empty states, responsive charts/progress, keyboard focus visibility.

## Integrity and privacy
- No frontend API credentials. Use the server-side managed AI service and available Gemini/GPT models; never expose service credentials in browser code. Clearly distinguish unavailable AI from live model-generated answers and notes.
- Drug information is educational and not a substitute for clinician/pharmacist advice. A live FDA label lookup may return incomplete information; field absence is explicit.
- Compound information comes from PubChem PUG REST and links to the source record; unavailable properties remain unavailable.
- Uploaded PDF text is extracted in memory and is not persisted by the service. It is sent to the selected managed AI model only when the user explicitly requests note generation, with a disclosure in the UI.
- Manus sign-in is required to enter the workspace. Resolve each account by its verified Manus `openId`; never use a hardcoded or simulated user.
- Persist tutor chat, planner topics/completion/daily target, and quiz history in the managed database scoped to the signed-in `openId`. Hydrate only that account's data, debounce saves, and surface save/load failures.
- Existing browser-local study data may be imported only after an explicit first-login choice. Never automatically show or copy one browser user's local data into another account.
- Require an authenticated session for workspace read/write, AI chat, AI note generation, and PDF text extraction. Keep server credentials private; show a logged-out landing/sign-in page to visitors.
- The public landing page should explain the educational product in initial HTML and provide correct descriptive/social metadata. Use the real published origin for canonical, Open Graph URL, and sitemap; do not claim Google indexing is guaranteed.
