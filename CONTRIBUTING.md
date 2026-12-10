# Contributing

1. Fork, branch from `main`, keep changes focused.
2. Backend: `pip install -r backend/requirements-dev.txt`, then `cd backend && python -m pytest -q`.
   Frontend: `cd frontend && npm install && npm test && npm run build`.
3. If you change a decision rule, run `python -m benchmark.evaluate`. If a scenario's outcome changes, either fix the
   code or change the label **with a comment explaining why**. Never edit a label just to make a number go up.
4. Ground rules for agent code: no fabricated facts, every finding cites its evidence, deterministic logic stays
   separate from any LLM output, and simulated evidence must never reach the real case.
5. Never commit secrets, `.env`, `backend/data/`, `node_modules/` or build output.
6. Report security issues privately (see docs/SECURITY.md).
