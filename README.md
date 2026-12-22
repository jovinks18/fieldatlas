# Fieldatlas

Territory planning for healthcare sales teams. Fieldatlas turns public CMS data into a ranked map of medical practices, shows the evidence behind each one, and plans the day's visits.

## What it does

- **Markets:** compare cities and specialties across the US.
- **My Territory:** see practices on a map, ranked by fit.
- **Find practices:** ask an AI agent for practices to visit. It checks who owns each one, links its sources and saves the picks you approve.
- **My Day:** plan a driving route of up to 11 stops.
- **Performance:** follow pipeline and partner results from a connected CRM.

## Run it

You need Python 3.11, Node 22 and Make.

```sh
make setup web-setup
make fetch ingest verify intelligence   # public CMS data
make markets                            # nationwide index
make dev
```

Open http://127.0.0.1:3000. The data stays on your computer in `data/`, which Git ignores.

## Optional keys

| Feature | Where to add it |
| --- | --- |
| Find practices | `GEMINI_API_KEY` in `.env`, free from [Google AI Studio](https://aistudio.google.com/apikey) |
| Web search | Tavily key in Settings |

`FIELDATLAS_AGENT_MODEL` in `.env` picks a different Gemini model. Each free model has a daily limit, so a run moves to the next model in `config/agent.toml` when one runs out. Google may use free-tier data to improve its products, so the agent sends only your request, public practice details and public web text. Searches stop at the limits in `config/agent.toml` and Settings.

## Check it

```sh
make test       # server
make test-e2e   # browser, with the servers stopped
make build
```

[How scoring works](METHODOLOGY.md)

CMS data describes Medicare billing. It does not prove who owns a practice or whether it accepts visits, so confirm both before you go.
