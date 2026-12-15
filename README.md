# AlgoNinja.ai
Research-grounded agentic AI trading desk — educational paper-trading capstone. A trading desk agent and orchestration framework for automated trading, with a human approving every order.

**Status:** in progress. Settings, Alpaca daily bars and credential checks work. Strategy, risk gate, execution, agents and UI are not built yet.

- [Business requirements](docs/BRD.md)
- [Technical design](docs/ARCHITECTURE.md)
- [Implementation backlog](docs/BACKLOG.md)

## Setup (Windows PowerShell)
```powershell
cd algoninja-ai
uv sync
Copy-Item .env.example .env
```
Fill in `.env` with your own **paper** credentials. Do not paste secrets into chat or commit them.

```powershell
uv run pytest                        # tests, no keys needed
uv run python scripts/smoke_test.py  # check that your keys work (places no orders)
```
