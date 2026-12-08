# Micronix Experiments

[![Verify experiments](https://github.com/payplatinum/micronix-experiments/actions/workflows/verify.yml/badge.svg?branch=main)](https://github.com/payplatinum/micronix-experiments/actions/workflows/verify.yml)

Four worked examples from the Micronix CIO and CTO series. Each uses teaching data with explicit assumptions. The programs run locally with the Python standard library.

| Example | What it calculates | Walkthrough |
| --- | --- | --- |
| SaaS isolation | p95 under the same burst for three designs and the surcharge needed for a target contribution margin | [SaaS case](https://micronix.info/en/projects/b2b-saas-dedicated-tenant/) |
| Technical debt | Cost in staff-hours for four options at two rates of change and the cost of deferring replacement | [Technical debt priorities](https://micronix.info/en/notes/cio-cto-technical-debt-priorities/) |
| Internal platform | First-release latency, support demand, reuse, and payback at two onboarding rates | [Internal developer platform pilot](https://micronix.info/en/notes/cto-internal-developer-platform-pilot/) |
| Due diligence | Integration cost range, parallel operation, reserve, and evidence coverage | [Technical due diligence](https://micronix.info/en/notes/cio-cto-technical-due-diligence/) |

## Reproduce the results

Use Python 3.10 or later. Keep [dataset.json](dataset.json), [verify.py](verify.py), and [results.json](results.json) together.

```sh
python3 verify.py
python3 verify.py saas
python3 verify.py | diff -u results.json -
```

The other arguments are `debt`, `platform`, and `diligence`. Change one assumption in the input and rerun the corresponding calculation to see which part of the decision changes. The SaaS example uses a deterministic two-stage queue. The published case describes the workload and the checks for taking the pilot to a test environment.

[Micronix laboratory journal](https://micronix.info/en/lab/) · [CIO and CTO decisions in Russian](https://micronix.info/management/#cto-decisions)

[Report a calculation mismatch](https://github.com/payplatinum/micronix-experiments/issues/new?template=calculation-mismatch.yml) · [License and reuse](LICENSE.md)
