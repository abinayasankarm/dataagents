# product_taxonomy — Data Agents

A base sample of **Data Agents** that help you communicate with unprocessed and
larger-than-context data. This repo ships three CLIs, each backed by exactly
one YAML config file at the top-level `config/` directory:

1. **`run_data_agent`** — a ReAct-style loop (`DataAgent`) that walks a long
   parquet / CSV / JSONL file **one chunk at a time**, deciding on each
   iteration which tool to call in order to transform the chunk toward a
   user-specified goal.
2. **`run_kb_ingest`** — a `KBIngestAgent` that indexes curated candidates into
   a Qdrant collection.
3. **`run_kb_query`** — a `KBQueryAgent` that answers structured queries
   against a previously-populated Qdrant collection.

Every agent writes **all of its outputs** (the run log, intermediate JSON
snapshots, the final parquet, and a `run_summary.json`) into a single
`output_dir` set from YAML. Runs are traceable via **Langfuse** through
`AgentMonitor` (graceful no-op when Langfuse is absent).

---

## 1. Architecture

### 1.1 `DataAgent` — ReAct loop, node + tool separation

```
    +---------+     +--------+     +----------+     +-----------+
    |  READ   | --> |  PLAN  | --> |  EXECUTE | --> |  REFLECT  |
    +---------+     +--------+     +----------+     +-----+-----+
         ^                                                |
         |                                                v
         +------------------- next chunk ------------- more? --> FINALIZE
```

| Node       | Responsibility                                                                            |
| ---------- | ----------------------------------------------------------------------------------------- |
| `read`     | Load `chunk_size` rows from the source starting at the current `cursor`.                  |
| `plan`     | LLM returns an `AgentPlan` (`thought`, `action`, `tool_call`) using the planner prompt.   |
| `execute`  | Call the chosen tool via the `ToolRegistry`; write the per-iteration snapshot to disk.    |
| `reflect`  | Advance the cursor; decide whether more data / iterations remain.                         |
| `finalize` | Flush accumulated `partial_results` to `{output_dir}/final.parquet` and write a summary.  |

Key modules:

- `src/product_taxonomy/cm_agents_pipeline/data_agent.py` — graph wiring, run
  lifecycle (attach/detach logs, start/end monitor).
- `src/product_taxonomy/cm_agents_pipeline/nodes/` — one module per node
  (`read.py`, `plan.py`, `execute.py`, `reflect.py`, `finalize.py`) plus
  `routers.py`. Each node is a callable class; tools are only ever called
  through `ExecuteNode`.
- `src/product_taxonomy/cm_agents_pipeline/tools/` — `base.py` (`Tool`,
  `ToolRegistry`) and `builtins.py` (`build_default_registry` with the
  default toolbox).
- `src/product_taxonomy/cm_agents_pipeline/run_context.py` — `RunContext`
  helper that owns the `output_dir` and writes the log, intermediates, final
  parquet, and summary.
- `src/product_taxonomy/cm_agents_pipeline/monitoring.py` — `AgentMonitor`
  wrapper around Langfuse (traces, node spans, tool spans, `wrap_tool`,
  `log_event`), with a `_NullSpan` no-op fallback.

### 1.2 KB Ingest / Query pair

```
                +----------------+
                |  parquet file  |
                +--------+-------+
                         |
                         v
    ingest yaml --> KBIngestAgent --> QdrantKnowledgeBase (upsert)
                                             ^
                                             |
    query yaml  --> KBQueryAgent  ---> retrieve top-K --> reshape --> {output_dir}/matches.parquet
```

Key modules:

- `src/product_taxonomy/cm_agents_pipeline/qdrant_retriever.py` — `QdrantKnowledgeBase` (embed, upsert, retrieve, `index_from_parquet`).
- `src/product_taxonomy/cm_agents_pipeline/kb_ingest_agent.py` — `KBIngestAgent` (Langfuse-monitored; writes preview + summary to `output_dir`).
- `src/product_taxonomy/cm_agents_pipeline/kb_query_agent.py` — `KBQueryAgent` (Langfuse-monitored; writes `matches.parquet` + summary to `output_dir`).

---

## 2. Configuration

### 2.1 Layout

All YAML lives **outside `src/`** in a top-level `config/` directory, and all
dataclasses live in **one file** (`src/product_taxonomy/config/config.py`):

```
config/
├── data_agent.yaml       # DataAgent CLI input
├── kb_ingest.yaml        # KB ingest CLI input
└── kb_query.yaml         # KB query CLI input

src/product_taxonomy/config/
├── config.py             # DataAgentConfig, KBIngestConfig, KBQueryConfig,
│                         # QdrantSettings, OutputField, OutputStructure
├── results.py            # DataAgentRunResult, KBIngestRunResult, KBQueryRunResult
└── _safe_io.py           # safe_load_yaml, resolve_input_file, resolve_output_path
```

Each config class exposes:

- `from_yaml(path=None)` — load with strict unknown-key rejection.
- `from_dict(mapping)` — parse an already-loaded mapping.
- `output_root` / `final_parquet` / `log_file` / `summary_file` /
  `intermediate_dir` — path helpers under `output_dir`.

### 2.2 `output_dir` contract

Every YAML sets a single `output_dir`. The agent writes **all** artifacts
under it, so a run is fully reproducible from that directory alone:

```
{output_dir}/
├── run.log              # per-run file handler attached to all agent loggers
├── run_summary.json     # started_at, finished_at, stop_reason, counts, paths
├── final.parquet        # DataAgent aggregate output  (data_agent only)
├── matches.parquet      # KB query hits reshaped by output_structure (kb_query only)
├── preview.json         # KB ingest preview of the first 5 records (kb_ingest only)
└── intermediate/        # DataAgent per-iteration snapshots
    ├── iter_00001.json
    ├── iter_00002.json
    └── ...
```

`RunContext` is the class that owns this — attach loggers, write JSON,
write summary, write intermediates.

---

## 3. Installation

Requires Python **>= 3.11**.

```bash
pdm install
# or
pip install -e .
```

Runtime dependencies declared in `pyproject.toml`:

- `langchain`, `langgraph` — planner LLM + state graph.
- `qdrant-client` — vector store for the KB CLIs.
- `pandas`, `pyarrow` — parquet I/O.
- `jsonargparse[yaml]` — YAML-driven CLI.
- `langfuse` — optional runtime tracing (auto-disabled when unavailable).

Environment variables of interest:

- `OPENAI_API_KEY` (or any LangChain-supported provider) — for the planner LLM
  and the embedding model.
- `LANGFUSE_PUBLIC_KEY` / `LANGFUSE_SECRET_KEY` / `LANGFUSE_HOST` — enable
  Langfuse tracing.
- `LANGFUSE_ENABLED=0` — force-disable tracing regardless of keys.
- `PRODUCT_TAXONOMY_OUTPUT_ROOT`, `PRODUCT_TAXONOMY_ALLOW_ABSOLUTE_OUTPUT` —
  tighten / loosen the `resolve_output_path` allowlist.

---

## 4. The CLI

All commands share the same entry point and take exactly **one** YAML config
path (which points at a file under top-level `config/`):

```bash
product-taxonomy <subcommand> --config_path <path/to/config.yaml>
# or
python -m product_taxonomy <subcommand> --config_path <path/to/config.yaml>
```

Exposed subcommands (see `src/product_taxonomy/cli.py`):

| Subcommand         | What it does                                                         | Config class       | Default YAML          |
| ------------------ | -------------------------------------------------------------------- | ------------------ | --------------------- |
| `run_data_agent`   | Run the ReAct DataAgent over a long source file.                     | `DataAgentConfig`  | `config/data_agent.yaml` |
| `run_kb_ingest`    | Embed a candidates parquet and upsert it into a Qdrant collection.   | `KBIngestConfig`   | `config/kb_ingest.yaml`  |
| `run_kb_query`     | Query the Qdrant KB, reshape hits, and save them to `output_dir`.    | `KBQueryConfig`    | `config/kb_query.yaml`   |

---

## 5. `run_data_agent` — chunked ReAct processing

### 5.1 Command

```bash
product-taxonomy run_data_agent --config_path config/data_agent.yaml
```

### 5.2 YAML schema

```yaml
model_name: "gpt-4o-mini"
task: |
  You are processing a long parquet of product catalog rows. For each chunk:
    1. Profile the columns.
    2. Filter to rows whose product_title contains "shampoo".
    3. Add a batch_tag = "shampoo_v1" annotation.
    4. Return the annotated records so they can be accumulated and written.
  Finish once every chunk has been processed.

source_path: "data/products.parquet"
output_dir:  "output/data_agent"

chunk_size: 500
max_iterations: 40
preview_rows: 3
scratchpad_tail: 4
stream: false
save_intermediates: true
```

`sink_path` is no longer a user field — it is derived as
`{output_dir}/final.parquet`. Setting `save_intermediates: false` skips the
`intermediate/iter_*.json` writes.

### 5.3 Built-in tools

The default `ToolRegistry` (from `tools/builtins.py`) ships with:

| Tool                   | Purpose                                                              |
| ---------------------- | -------------------------------------------------------------------- |
| `profile_chunk`        | Row count, column set, null counts, dtypes.                          |
| `filter_records`       | Case-insensitive substring filter on a column.                       |
| `filter_by_condition`  | Value-based filter (`exact`, `contains`, `greater`, `less`, `null`). |
| `deduplicate_records`  | Drop duplicates, optionally by a subset of columns.                  |
| `select_columns`       | Project each record to a subset of columns.                          |
| `annotate_records`     | Add a constant `key = value` to every record in the chunk.           |
| `validate_records`     | Check for required non-null columns; return quality metrics.         |
| `batch_transform`      | `uppercase` / `lowercase` / `trim` / `replace` on a column.          |
| `write_parquet`        | Append the current chunk to a parquet sink.                          |
| `export_sample`        | Emit a small sample of the current chunk for inspection.             |

### 5.4 Programmatic use

```python
from product_taxonomy.cm_agents_pipeline import DataAgent
from product_taxonomy.config.config import DataAgentConfig

config = DataAgentConfig.from_yaml("config/data_agent.yaml")
agent = DataAgent(**config.to_agent_kwargs())
final_state = agent.run()
print(final_state["stop_reason"], len(final_state["partial_results"]))
```

Streaming variant:

```python
for node_name, delta in agent.stream():
    print(f"[{node_name}] {delta}")
```

### 5.5 Adding a custom tool

```python
from product_taxonomy.cm_agents_pipeline import DataAgent, build_default_registry
from product_taxonomy.config.config import DataAgentConfig

registry = build_default_registry()

@registry.register(
    "tag_premium",
    "Mark records with price >= threshold as tier='premium'.",
    args_schema={"threshold": "float"},
)
def tag_premium(chunk, threshold):
    return [
        {**r, "tier": "premium"} for r in chunk
        if float(r.get("price", 0)) >= threshold
    ]

config = DataAgentConfig.from_yaml("config/data_agent.yaml")
agent = DataAgent(tools=registry, **config.to_agent_kwargs())
```

The tool is automatically instrumented by `AgentMonitor` because it is invoked
through `ExecuteNode.tool_span(...)` — no extra wiring needed for tracing.

---

## 6. `run_kb_ingest` — populate the knowledge base

### 6.1 Command

```bash
product-taxonomy run_kb_ingest --config_path config/kb_ingest.yaml
```

### 6.2 YAML schema

```yaml
output_dir: "output/kb_ingest"

qdrant:
  collection: product_characteristics
  embedding_model: text-embedding-3-small
  vector_size: 1536
  path: ./qdrant_local           # OR set `url:` to talk to a Qdrant server
  distance: Cosine

io:
  input_parquet: data/candidates.parquet
  characteristic_col: characteristic
  value_col: value
  description_col: description
  batch_size: 64

output_structure:                 # optional; controls the shape of preview.json
  fields:
    - name: id
      source: id
    - name: characteristic
      source: characteristic
    - name: value
      source: value
    - name: description
      source: description
      default: ""
```

### 6.3 What it does

1. Reads the parquet at `io.input_parquet`.
2. Builds `Candidate(characteristic, value, description, metadata)` per row.
3. Embeds and upserts each batch (`io.batch_size`) into `qdrant.collection`.
4. Writes `{output_dir}/preview.json` (first few records reshaped via
   `output_structure`) and `{output_dir}/run_summary.json`.
5. Emits a `KBIngestRunResult` on stdout.

### 6.4 Programmatic use

```python
from product_taxonomy.cm_agents_pipeline import KBIngestAgent
from product_taxonomy.config.config import KBIngestConfig

config = KBIngestConfig.from_yaml("config/kb_ingest.yaml")
result = KBIngestAgent(config).run()
print(result["rows_written"], result["collection"], result["output_dir"])
```

---

## 7. `run_kb_query` — retrieve from the knowledge base

### 7.1 Command

```bash
product-taxonomy run_kb_query --config_path config/kb_query.yaml
```

### 7.2 YAML schema

```yaml
output_dir: "output/kb_query"

qdrant:
  collection: product_characteristics
  embedding_model: text-embedding-3-small
  vector_size: 1536
  path: ./qdrant_local
  distance: Cosine

io:
  query_text: organic shampoo
  characteristic: brand           # payload filter (which slice of the KB)
  top_k: 5

output_structure:                 # optional; reshape each hit
  fields:
    - name: label
      source: value
    - name: score
      source: score
    - name: description
      source: description
      default: ""
    - name: characteristic
      source: characteristic
```

### 7.3 What it does

1. Embeds `io.query_text`.
2. Calls `QdrantKnowledgeBase.retrieve(query_text, characteristic, top_k)`.
3. Converts each `Candidate` into a flat dict.
4. Applies `output_structure` if provided.
5. Writes `{output_dir}/matches.parquet` and `{output_dir}/run_summary.json`.
6. Prints a `KBQueryRunResult`.

### 7.4 Programmatic use

```python
from product_taxonomy.cm_agents_pipeline import KBQueryAgent
from product_taxonomy.config.config import KBQueryConfig

config = KBQueryConfig.from_yaml("config/kb_query.yaml")
result = KBQueryAgent(config).run()
for hit in result["matches"]:
    print(hit)
print("Saved matches to", result["matches_parquet"])
```

---

## 8. Monitoring with Langfuse

`AgentMonitor` (in `cm_agents_pipeline/monitoring.py`) wraps a Langfuse client
behind a stable API:

```python
monitor.start_run(task=..., metadata=..., input=...)
with monitor.node_span("execute", input={"iteration": i}) as span:
    ...
    span.update(output={"ok": True})
with monitor.tool_span("qdrant.index_from_parquet", args={...}) as span:
    ...
monitor.end_run(output={"stop_reason": "completed"})
```

Each agent (DataAgent, KBIngestAgent, KBQueryAgent) constructs a default
monitor keyed on its name and passes it through to every node. Every tool
invoked through `ExecuteNode` gets a `tool_span`. When Langfuse is not
installed or `LANGFUSE_ENABLED=0`, all spans become no-ops without any code
change on the caller side.

You can also inject a shared monitor across agents:

```python
from product_taxonomy.cm_agents_pipeline import AgentMonitor, DataAgent

monitor = AgentMonitor(agent_name="my_pipeline", tags=["prod"])
agent = DataAgent(monitor=monitor, **config.to_agent_kwargs())
```

---

## 9. `output_structure` contract

Both KB CLIs share the same field-mapping mini-DSL:

```yaml
output_structure:
  fields:
    - name:    <output field name>
      source:  <field name to pull from the source record>
      default: <value used when source is missing>   # optional
```

Semantics: for each source record `r`, the output record is

```python
{ f.name: r.get(f.source, f.default) for f in fields }
```

If `fields` is empty or `output_structure` is omitted, records pass through
as-is.

---

## 10. Repository layout

```
config/                            # <— all three CLI YAMLs live here
├── data_agent.yaml
├── kb_ingest.yaml
└── kb_query.yaml

src/product_taxonomy/
├── cli.py                         # jsonargparse subcommand dispatcher (3 subcommands)
├── cm_agents_pipeline/
│   ├── data_agent.py              # ReAct loop composition + run lifecycle
│   ├── kb_ingest_agent.py         # KB ingest agent (RunContext + AgentMonitor)
│   ├── kb_query_agent.py          # KB query agent (RunContext + AgentMonitor)
│   ├── monitoring.py              # AgentMonitor (Langfuse wrapper + _NullSpan fallback)
│   ├── run_context.py             # RunContext: log handler, intermediates, summary
│   ├── nodes/
│   │   ├── read.py                # ReadNode
│   │   ├── plan.py                # PlanNode (LLM + planner prompt + JSON parser)
│   │   ├── execute.py             # ExecuteNode — the only caller of tools
│   │   ├── reflect.py             # ReflectNode
│   │   ├── finalize.py            # FinalizeNode
│   │   └── routers.py             # route_after_read / route_after_reflect
│   ├── tools/
│   │   ├── base.py                # Tool, ToolRegistry
│   │   └── builtins.py            # build_default_registry + all built-in tools
│   ├── qdrant_retriever.py        # QdrantKnowledgeBase (embed + upsert + retrieve)
│   ├── state.py                   # DataAgentState, AgentPlan, ToolCall, ToolResult
│   └── schemas.py                 # Candidate, Prediction, PredictionSet
├── config/
│   ├── config.py                  # Unified dataclasses + YAML loaders
│   ├── results.py                 # Renderable *RunResult dataclasses
│   └── _safe_io.py                # YAML safety, path allow-listing
└── utils/
    ├── helpers.py                 # chunk loading, LLM factory
    └── logger.py                  # set_logger + attach/detach_file_handler
```

Every run's log lives at `{output_dir}/run.log` (in addition to any long-lived
`logs/*.log` files created by module-level `set_logger` at import time).

---

## 11. Extending

- **Custom LLM factory** — pass `llm_factory=lambda model: my_callable` to
  `DataAgent(...)` to plug in any provider or a deterministic stub for tests.
- **Custom tools** — build your own `ToolRegistry` (or extend
  `build_default_registry()`), then pass it via `tools=...`. Instrumentation
  through `AgentMonitor` happens automatically because tools are only ever
  invoked via `ExecuteNode`.
- **Custom Qdrant embedder** — pass `embedder_factory=lambda model: my_embed_fn`
  to `QdrantKnowledgeBase` when constructing an agent yourself.
- **Custom output shape** — the KB CLIs pick up any user-defined
  `output_structure.fields` list without code changes.
- **Custom monitor** — subclass `AgentMonitor` (or replace the underlying
  Langfuse client) and inject via `monitor=...` on any agent.

---

## 12. Quick start (end-to-end)

```bash
# 1. Ingest curated candidates into the KB.
product-taxonomy run_kb_ingest --config_path config/kb_ingest.yaml

# 2. Query the KB with a natural-language prompt.
product-taxonomy run_kb_query --config_path config/kb_query.yaml

# 3. Run the ReAct DataAgent over a long parquet.
product-taxonomy run_data_agent --config_path config/data_agent.yaml
```

Each run:

- Emits a formatted `*RunResult` summary on stdout.
- Writes **all artifacts** — logs, intermediates, final parquet, summary —
  into the `output_dir` specified in its YAML.
- Reports every node execution and every tool call to Langfuse (if enabled).
