**Repository review — 20 October 2026.** This is a source review of the existing NCERT Learning Chatbot, prepared to inform modernization. No application code was changed or model benchmark performed.

The application and ingestion source, configuration, dependency declarations, frontend entry points, styles, test, and scaffold documentation were inspected. The package lock was inspected for its root dependency declarations, not audited transitively. The working tree was initially clean.

**What exists.** The project is a small local RAG prototype with a usable separation between offline ingestion, answer generation, HTTP delivery, and presentation:

```text
PDF files → PyMuPDF text extraction → section detection → cleaning
          → 500-token chunks / 50-token overlap
          → nomic-embed-text through Ollama → Chroma

React → Flask /api/chat → subject-specific retriever
      → retrieved text + action prompt → llama3.1:8b through Ollama
      → answer / summary / five-question MCQ quiz
```

This is a useful starting point for experiments. It does not yet enforce textbook fidelity, implement conversational memory, or provide a standalone mobile runtime.

| Source | Existing responsibility | Main implication |
|---|---|---|
| `process_textbook.py` | Parse PDFs, detect sections, clean text, chunk, embed, persist | Content quality and provenance need substantial redesign |
| `agent_new.py` | Select collection, retrieve context, prompt Ollama, parse quiz | Prompt-only grounding; no evidence validation |
| `server.py` | Flask API and built React assets | Development server; no packaged native runtime |
| `config.yaml` | Class 12 content jobs | Chemistry parts 1 and 2, Physics part 2, and multipart Biology configured |
| `frontend/src/App.tsx` | Subject/action selection and chat messages | Basic interface; no source reader, scoring, revision, or saved progress |
| `requirements.txt` | Python dependencies | Unpinned; no reproducible Python lock |
| `frontend/package.json` | React/Bootstrap/CRA toolchain | React 19 already present; build tooling needs modernization |

**Findings that directly affect the intended product.**

| Priority | Evidence | Finding and consequence |
|---|---|---|
| Critical | `process_textbook.py:63–66` | All text is lowercased and every standalone occurrence of “chemistry”, “physics”, and “biology” is removed. Case-sensitive symbols and legitimate prose can be corrupted. Normalization must be separate from canonical source text. |
| Critical | `agent_new.py:38–46` | Each subject maps to the first matching collection. Chemistry part 2 is unreachable through the Chemistry selection despite being configured for ingestion. |
| Critical | `agent_new.py:79,109,132–146` | Retrieval has no explicit answerability gate; the prompt asks the LLM to abstain. Similarity retrieval still returns passages for unsupported queries. There is no enforcement against adding prior knowledge. |
| High | `agent_new.py:151–152` | The quiz split pattern contains unescaped `**`. This is an invalid Python regular expression, so the quiz response path is expected to raise `re.error`. This conclusion is from source inspection, not an executed application test. |
| High | `process_textbook.py:39–58` | Only the first chapter/section match on a page is considered, and chapter matching takes precedence. Multiple sections on one page are not separated; continuation text inherits a coarse location. |
| High | `process_textbook.py:32–58`; `agent_new.py:109` | Metadata records a section's start page at best, not exact spans and bounding boxes. Generation then discards all metadata. Accurate clickable citations cannot be reconstructed reliably from the response. |
| High | `process_textbook.py:104–105` | IDs start at the existing collection count. Re-ingestion appends duplicate content rather than replacing a known edition or updating stable chunks. |
| High | `config.yaml` | Page boundaries include “please verify” comments; Physics part 1 has no job. The configured corpus does not establish complete Class 12 coverage. |
| High | `process_textbook.py` | Plain text extraction has no explicit table, formula, figure, caption, OCR, or layout QA pipeline. Science content can lose its meaning before retrieval begins. |
| Medium | `agent_new.py:88` | A blocking request waits up to 180 seconds; generation does not stream. No cancellation, model warmup, or resource-aware scheduling is exposed. |
| Medium | `agent_new.py:89–98`; `server.py:21–26` | Some runtime errors are returned as answer strings and receive successful API responses. Other retrieval/runtime exceptions can escape the handler. Distinguish operational failure from unavailable content. |
| Medium | `server.py:8,12–19,37` | Broad CORS, no typed request/action validation, and debug-mode launch are development choices. A JSON `null` body can reach `.get()` on `None`. |
| Medium | `frontend/src/App.tsx:54` | The API URL is fixed to `localhost:5000`. On a phone, localhost is the phone; this does not connect to a laptop automatically or provide phone-local inference. |
| Medium | `frontend/src/App.tsx`; `server.py` | Prior messages are shown only in frontend state and are not sent as conversation context. Follow-up questions cannot reliably resolve references to earlier answers. |
| Medium | `frontend/src/App.test.tsx:5–8` | The retained scaffold test expects a “learn react” link that the actual component does not render. There are no substantive retrieval, grounding, ingestion, or assessment tests. |
| Medium | `requirements.txt`; `frontend/package.json` | Python dependencies are unpinned. The frontend uses Create React App and TypeScript 4.9. Modernizing the build matters more than replacing React itself. |

Create React App was deprecated for new applications in February 2025; React's maintainers recommend migration to a framework or a build tool such as Vite. This supports a Vite migration for the proposed packaged local application. [React announcement](https://react.dev/blog/2025/02/14/sunsetting-create-react-app).

**What could not be verified.** Neither the configured PDF dataset nor the Chroma database is present in this checkout. Both are excluded by `.gitignore`. Therefore extraction quality, corpus completeness, retrieval recall, answer fidelity, and inference speed remain unmeasured. The available `python` command resolved to an inaccessible Windows Store launcher; no environment or dependencies were installed during this planning task. The compiled files in `__pycache__` do not provide a reproducible substitute for missing source or data.

**What to retain.** Preserve the prototype in version history and use its existing prompt/model combination as a baseline once the original corpus is restored. Retain the product intent, React/TypeScript experience, and the separation of ingestion from answering. Ollama remains useful for development comparisons.

**What to replace.** Rebuild canonical content ingestion, source provenance, collection selection, response contracts, and assessment handling. Move the shipped student runtime to a platform-compatible native architecture. A larger LLM, a framework upgrade, or a more forceful prompt would not resolve the underlying fidelity problems.

**How to handle the baseline.** Before running comparisons, make only the changes necessary to execute the old pipeline, including the quiz-regex repair, and record them explicitly. Report an executable baseline separately from an improved baseline with corrected source cleaning and collection selection. Otherwise an apparent model improvement could simply reflect fixing a corpus or routing bug.
