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
| `--approve-visual` | `SWAGLABS_APPROVE_VISUAL=1` | off: compare with the baselines |
| `--fail-on-flaky` | — | off: a flaky test is reported, the run stays green |
| — | `SWAGLABS_VISUAL=1` (set in the image) | pixels are compared only where the baselines were made |
| `--browser`, `--device`, `--headed`, `--tracing` … | — | pytest-playwright's options |

## Layout

```
features/            Gherkin: 9 feature files, 49 scenarios/examples, tagged @REQ-SL-xx @risk-* @smoke|@regression @area-*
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
  visual.py          visual regression: tolerant comparison with the approved baselines, diff images
  flaky.py           flaky tests: failed, then passed on the rerun -> FLAKY, never PASS
  requirements.py, findings.py, traceability.py, matrix.py
  dashboard.py       the GitHub Pages quality dashboard: latest matrix, timings, history of 60 runs
  plugins/           pytest glue: registry, findings, browser, reporting
requirements.toml    requirement registry (id, title, risk)
findings.toml        defects per persona and area -> strict expected failures
visual-baselines/    approved page images per browser target (made in the CI image, reviewed)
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
| fail_on_flaky | on = a job fails when a test failed and then passed on its rerun (default: reported only) |
| approve_visual | on = make visual baseline candidates as standard-user on the selected targets, instead of testing |

Every e2e job first checks the demo-account secrets and **fails** when one is missing: a run in which
every scenario was skipped is not a pass (the merged quality matrix rejects such a run as well).

## Quality dashboard (GitHub Pages)

Every full-suite run on `main` (pushes, the nightly run, full manual runs) publishes a dashboard
to **https://trangtt4t.github.io/ATEST03-unit5-mock/** - also after a red run:

- tiles: jobs, requirements met in every job, jobs with unexpected failures or flaky tests, known defects;
- the quality matrix of the latest run (requirement x persona/browser, PASS / KNOWN DEFECT / FLAKY / FAIL);
- the latest response times (p95) of every job against the budgets, over-budget marked;
- the history of the last 60 runs: outcomes per run (stacked bars with a table) and the response-time
  trend of standard-user on Chromium, one small chart per action with its budget line.

`swaglabs/dashboard.py` builds the page from the `reports-*` artifacts and the published `history.json`
(no extra branch, no database). Locally:
`python -m swaglabs.dashboard --reports <folder of report folders> --out site` -> `site/index.html`.
One-time set-up: **Settings -> Pages -> Build and deployment -> Source: GitHub Actions**.

## Flaky tests

A failed test runs once more with new fixtures - a fresh browser context, nothing left from the first
try (`--reruns=1`, pytest-rerunfailures). Failing twice: a plain, reproducible **FAIL**. Passing on the
rerun: **FLAKY** - its own outcome in `traceability.md/json`, `run.json` (with the first failure's
message) and the merged quality matrix, never counted as PASS. The terminal lists every flaky test.
`--fail-on-flaky` (workflow option `fail_on_flaky`) turns a flaky pass into a failed run.

## Visual baselines

`features/visual.feature` compares the login, products, product and cart pages with approved images
in `visual-baselines/<target>/` (chromium, firefox, webkit, Pixel-7). The copyright line is masked,
web fonts and images are awaited, animations stopped; small anti-aliasing noise is tolerated (both
images shrunk by 2, a pixel counts when its brightness moved by more than 40/255, at most 0.5 % may
change), a moved button, a wrong picture or missing text is not. On a difference,
`reports/visual/<target>/` holds `<page>-actual.png`, `-baseline.png` and `-diff.png` (changes in magenta).

Baselines are made **in the test-runner image** (the same fonts and browser builds as CI): outside it
fonts render differently (1–2 % of a page), so the visual scenarios are skipped there with that reason
(`SWAGLABS_VISUAL=1` is set in the image). A target without baselines is skipped too, saying how to make them.
To approve new baselines (after an intended design change, or for a new target):

1. **Actions → mock-project → Run workflow** with `approve_visual` on (and `target` as needed);
2. download the `visual-baselines-standard-user-<target>` artifacts and look at every image;
3. copy them into `visual-baselines/<target>/` and commit - the review of that commit is the approval.

In the container: `docker compose -f docker/compose.yaml run --rm tests -k looks_as_approved --approve-visual`
writes the candidates to `reports/visual-baselines/`. Baselines come from standard-user only
(`--approve-visual` refuses another persona): a faulty persona's look must never be approved.
The firefox baselines are not in the repository yet: make them with the workflow option above.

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
