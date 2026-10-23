# Original React prototype

This directory preserves the original Create React App interface for comparison during the rebuild. The active ingestion and source-lookup tools are documented in [the repository README](../README.md). Premium student UI work has its own [handoff](../docs/UI_ACCEPTANCE_HANDOFF.md).

The prototype calls the root-level Flask API in `server.py`, which uses the original `agent_new.py`/Chroma/Ollama retrieval path and `config.yaml`. It does not consume the new reviewed source packs or source-library contracts.

From this directory, the existing scripts are:

```powershell
npm ci
npm start
npm run build
```

`npm start` serves the development interface on port 3000; `npm run build` produces `build/`. The separate legacy Flask API uses port 5000 and needs the original backend dependencies, configured textbook database, and local models. Installing frontend packages does not set up those resources.

The existing `App.test.tsx` still contains its original “learn react” scaffold assertion; it is not acceptance coverage for the chatbot. Frontend migration, replacement tests, and visual/interaction acceptance remain part of the deferred UI work. See [the implementation plan](../docs/IMPLEMENTATION_PLAN.md) for the intended Windows/Android application.
