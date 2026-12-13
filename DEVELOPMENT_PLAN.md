# Development plan

## Purpose and document ownership

Build a Steam ranking/retrieval system incrementally from observed ownership and engagement, trustworthy evaluation, interpretable baselines, and later hybrid serving/monitoring.

- [AGENTS.md](AGENTS.md): persistent engineering instructions.
- [HANDOFF.md](HANDOFF.md): current state, blockers, validation evidence, next assignment.
- [ARCHITECTURE.md](ARCHITECTURE.md): implemented components and future design.
- [Pass records](docs/development/README.md): detailed scope and acceptance criteria.
- [Original combined plan](docs/development/archive/original_development_plan.md): preserved historical design, including superseded assumptions.

## Roadmap and acceptance criteria

Each pass link contains its full specification and acceptance criteria. Pass numbers are preserved. Pass 1 remains partial despite completed downstream passes; do not silently mark its missing deliverables complete. The next modeling assignment is Pass 6, using the working verified evaluation-split interface.

| Pass | Scope | Status | Acceptance focus |
| --- | --- | --- | --- |
| [00](docs/development/pass_00.md) | Repository Bootstrap | Complete | Installable package; pytest and Ruff |
| [01](docs/development/pass_01.md) | Ownership Dataset Ingestion | Partial — preparation complete; real canonical source tables outstanding | Typed normalized source tables, schemas, duplicate rules and reproducible statistics |
| [02](docs/development/pass_02.md) | Data Audit & Interaction Semantics | Complete | Executed audit and evidence-based interaction policy |
| [03](docs/development/pass_03.md) | Evaluation Framework | Complete | Deterministic holdouts, hand-computed metrics, dummy JSON/CSV |
| [04](docs/development/pass_04.md) | Popularity Baseline | Complete | Deterministic training-only popularity, benchmark, metrics and documented results |
| [05](docs/development/pass_05.md) | Item-Item Collaborative Filtering | Complete | Three cosine signals; selected played CF improves recall/coverage with lower NDCG than popularity |
| [06](docs/development/pass_06.md) | Implicit ALS | Planned | Reproducible implicit ALS training, serialization, benchmarks and configuration |
| [07](docs/development/pass_07.md) | Steam Game Metadata Enrichment | Planned | Resumable metadata collection, normalization, cache and field leakage classification |
| [08](docs/development/pass_08.md) | Content-Based Recommender | Planned | Content retrieval and liked-game cold-start recommendations |
| [09](docs/development/pass_09.md) | Steam Review Ingestion | Planned | Resumable review ingestion, deduplication, app joins and verified user identity |
| [10](docs/development/pass_10.md) | Review-Aware Features | Planned | Review-aware feature comparisons under the same evaluation |
| [11](docs/development/pass_11.md) | Hybrid Recommendation | Planned | Hybrid and cold-start performance compared with prior baselines |
| [12](docs/development/pass_12.md) | Two-Stage Recommender | Planned | Multi-source retrieval and reranking comparison |
| [13](docs/development/pass_13.md) | Social Recommendation | Planned | Evidence for added social recommendation value |
| [14](docs/development/pass_14.md) | FastAPI Serving | Planned | Deterministic, validated recommendation API and unknown-entity handling |
| [15](docs/development/pass_15.md) | Persistence & Caching | Planned | Persistence and caching justified by serving workloads |
| [16](docs/development/pass_16.md) | Docker | Planned | Usable local serving via Docker Compose |
| [17](docs/development/pass_17.md) | Experiment Tracking / Model Registry | Planned | Dataset/model/parameter/metric tracking and manual promotion |
| [18](docs/development/pass_18.md) | Monitoring | Planned | Lightweight request, latency, error, coverage and drift monitoring |
| [19](docs/development/pass_19.md) | Retraining Pipeline | Planned | Reproducible model-refresh quality report and manual promotion |

## Rules for acceptance

Keep the repository runnable; implement only the authorized pass and necessary dependencies. Compare improvements under a fixed evaluation protocol. Preserve source evidence and record changed assumptions. Do not invent chronology for snapshot data. Store model/evaluation outputs in machine-readable formats. A pass is complete only when its required behavior and relevant checks pass; partial implementation is recorded explicitly.

After each pass, update its record and roadmap status, then replace the current handoff with the next actionable starting point. Update architecture if component relationships change. Detailed current interaction and evaluation contracts live in [interaction_policy.md](docs/interaction_policy.md) and [evaluation_protocol.md](docs/evaluation_protocol.md), rather than the archived working specifications.

## Longer-term portfolio goals

Demonstrate ingestion/schema validation, justified engagement semantics, rigorous ranking evaluation, baseline comparisons, collaborative/content/hybrid modeling, reproducible artifacts, API serving, and monitoring/retraining. Avoid infrastructure without a demonstrated need. The historical full target tree/API examples and original working specifications remain in the archive; they do not imply implementation.
