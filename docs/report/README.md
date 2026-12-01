# Documentation for submission

Each chapter is a separate file so that people can write in parallel without conflicts. The outline and authors are in [`../PLAN.md`](../PLAN.md) §9.

```text
01-introduction.md       Martin
02-data.md               Roman
03-predictive.md         Roman
04-prescriptive.md       Martin
05-integration.md        Samuel (architecture, DB, API, deployment incl. Azure)
06-ui-and-demo.md        Jakub
07-added-value.md        Jakub + Roman
08-conclusion.md         Martin
img/                     images (charts from ml/reports/figures, screenshots, diagrams)
```

Rules:

- Numbers (metrics, counts) are taken from `ml/reports/metrics.json` and `cleaning.json`, not from memory
- Every image has a caption and is referenced in the text
- Sources: AI4I 2020 (Matzka 2020) + the libraries used
- Martin assembles the final PDF (e.g. `pandoc 0*.md -o documentation.pdf`)
