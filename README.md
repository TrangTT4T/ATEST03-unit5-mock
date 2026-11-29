# Swag Labs mock project (ATEST03 Unit 5)

Guides for Days 19–22 are in [`docs/guides/`](docs/guides/) ([Day 19](docs/guides/Day19.md) · [Day 20](docs/guides/Day20.md) · [Day 21](docs/guides/Day21.md) · [Day 22](docs/guides/Day22.md)). Where a guide says `mock-project/`, it means the root of this repository.

An integrated test-automation project for the demo shop **Swag Labs**
(https://www.saucedemo.com): risk-based strategy, BDD scenarios automated with Playwright,
a container image, a CI pipeline with quality gates, evidence, performance budgets with a
bottleneck analysis, and a written design defense. No cloud account is needed.

| Document | Content |
|---|---|
| [docs/01-strategy.md](docs/01-strategy.md) | scope, risk register, testability, approach, LO mapping |
| [docs/02-architecture.md](docs/02-architecture.md) | layers, scenario life cycle, ADRs, network control, synchronisation |
| [docs/03-findings.md](docs/03-findings.md) | the 13 registered defects with reproduction steps |
| [docs/04-execution-and-evidence.md](docs/04-execution-and-evidence.md) | containers, CI, evidence, performance analysis, cloud mapping |
| [docs/05-defense.md](docs/05-defense.md) | security, reliability, scalability, cost, panel questions |

## Quick start

Requires **Python 3.12**: the version in `.python-version` (PyCharm, VS Code, pyenv and uv pick it up), the same as CI and the Docker image of Units 3–5.

```bash
python -m venv .venv && . .venv/bin/activate
pip install -r requirements-dev.txt
playwright install --with-deps chromium
cp .env.example .env                         # fill in the demo accounts shown on www.saucedemo.com
```

The demo accounts (usernames and password) are never in the repository: they live in `.env`
(git ignores it; the same variable names as in the other course repositories) or, in CI, in the
repository secrets `SWAG_USERNAME`, `SWAG_LOCKED_OUT_USERNAME`, `SWAG_PROBLEM_USERNAME`,
`SWAG_PERFORMANCE_GLITCH_USERNAME`, `SWAG_ERROR_USERNAME`, `SWAG_VISUAL_USERNAME`, `SWAG_PASSWORD`.
Without them the browser scenarios are skipped with the names to set; `tests/unit` needs none.

```bash
pytest -n 4                                  # every scenario as standard-user, Chromium
pytest -n 4 --persona problem-user           # the same scenarios as a faulty persona
pytest -n 4 -m smoke --browser firefox       # smoke scenarios on Firefox
pytest -n 4 --device "Pixel 7"               # phone emulation
pytest tests/unit --cov                      # framework tests only (no browser)
pytest --collect-only -q --fail-on-uncovered # requirement and finding coverage gate
```

In the container (no local Python or browsers needed):

```bash
docker compose -f docker/compose.yaml build
docker compose -f docker/compose.yaml run --rm tests
SWAGLABS_PERSONA=error-user docker compose -f docker/compose.yaml run --rm tests
```

Results are in `reports/`: `traceability.md`, `perf.md`, `run.json`, JSON logs, failure
evidence and Playwright traces, all fingerprinted in `manifest.json`
(`python -m swaglabs.evidence reports` verifies them).

## Configuration

| Option | Environment variable | Default |
|---|---|---|
| `--persona` | `SWAGLABS_PERSONA` | `standard-user` |
| `--ui-timeout` (ms) | `SWAGLABS_UI_TIMEOUT_MS` | `10000` |
| `--base-url` | `SWAGLABS_BASE_URL` | `https://www.saucedemo.com` |
| — | `SWAG_USERNAME`, `SWAG_<PERSONA>_USERNAME`, `SWAG_PASSWORD` (or `.env`) | none: the demo accounts shown on the login page |
| `--browser`, `--device`, `--headed`, `--tracing` … | — | pytest-playwright's options |

## Layout

```
features/            Gherkin: 9 feature files, 46 scenarios/examples, tagged @REQ-SL-xx @risk-* @smoke|@regression @area-*
tests/steps/         step definitions (talk only to the SwagLabs facade)
tests/test_scenarios.py   binds every feature file
tests/unit/          framework tests: domain, rules, reports, plugins (pytester), architecture
swaglabs/            the framework
  domain.py          Money, Catalogue, Cart, OrderSummary, SortOrder (oracles)
  app.py             SwagLabs facade, PerfRecorder
  pages/             page objects - selectors at the bottom of each class
  network.py         allow-list, request timings, console errors, dialogs
  waiting.py         eventually(): retry a read with back-off
  perf.py            budgets, percentiles, network/client split
  evidence.py        JSON logs with masking, run record, SHA-256 manifest
  requirements.py, findings.py, traceability.py, matrix.py
  plugins/           pytest glue: registry, findings, browser, reporting
requirements.toml    requirement registry (id, title, risk)
findings.toml        defects per persona and area -> strict expected failures
perf-budgets.toml    response-time budgets (ms)
docker/              Dockerfile (pinned Playwright image), compose.yaml
```

The CI pipeline is `.github/workflows/mock-project.yml`.

## Rules of the house

- A scenario needs a requirement, exactly one risk tag equal to the registry's, and exactly one
  of `@smoke`/`@regression`; areas must be declared. Broken rules stop the run at collection.
- Selectors live in the `# --- Locators ---` section at the bottom of each page class.
- Steps never touch Playwright; no fixed sleeps; no password in features or docs.
- A defect is registered once (`findings.toml`) and documented once (`docs/03-findings.md`);
  tests fail if either is missing.
- Never put load on Swag Labs: it is someone else's system.

## CI and manual runs (GitHub Actions)

`.github/workflows/mock-project.yml`: quality gates, then the scenarios in the container on 8 persona/target runs
(pull requests: `@smoke` only), then one merged quality matrix. To choose what runs:
**Actions → mock-project → Run workflow**, then pick

| Option | Values |
| --- | --- |
| suite | all, smoke |
| persona | all, standard-user, problem-user, performance-glitch-user, error-user, visual-user |
| target | all, chromium, firefox, webkit, Pixel 7 |
| run_e2e | off = quality gates only |

`persona` all + `target` all gives the standard 8 runs; any other choice runs every selected persona on every
selected target (at most 5 runs, so Swag Labs never gets load).

## ATEST03 course repositories

One repository per unit:

| Unit | Days | Topic | Repository |
| --- | --- | --- | --- |
| 1 | 1–4 | BDD automation design and framework practices (behave + Selenium) | [ATEST03-unit1](https://github.com/TrangTT4T/ATEST03-unit1) (Shopify), [unit1-lab](https://github.com/TrangTT4T/unit1-lab) (Swag Labs) |
| 2 | 5–8 | Playwright end-to-end automation (pytest + Playwright) | [ATEST03-unit2](https://github.com/TrangTT4T/ATEST03-unit2) |
| 3 | 9–12 | Mobile (Appium) and asynchronous systems | [ATEST03-unit3](https://github.com/TrangTT4T/ATEST03-unit3) |
| 4 | 13–18 | Containers, AWS cloud execution, performance (JMeter), CI/CD | [ATEST03-unit4](https://github.com/TrangTT4T/ATEST03-unit4) |
| 5 | 19–22 | Mock project: Swag Labs, end to end, without AWS | **ATEST03-unit5-mock** (this repository) |
