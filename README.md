# product_taxonomy — Data Agents

A base sample of **Data Agents** that help you communicate with unprocessed and
larger-than-context data. This repo ships two flavors of agent:

1. **`DataAgent`** — a ReAct-style loop that walks a long parquet/CSV/JSONL
   file **one chunk at a time**, deciding on each iteration which tool to call
   in order to transform the chunk toward a user-specified goal.
2. **`KBIngestAgent` + `KBQueryAgent`** — a knowledge-base pair that indexes
   curated candidates into Qdrant and then answers structured queries against
   the indexed collection.

Every agent is driven by a **single YAML config file** and invoked through the
same top-level CLI (`jsonargparse`-based subcommands).

---

## 1. What is a Data Agent?

A Data Agent is an LLM planner wrapped around a **tool registry** and a
**state machine** so it can process data that does not fit in a single prompt.
Instead of throwing the whole file at the LLM, the agent:

- reads a bounded slice (a *chunk*),
- asks the LLM for the next best action (an `AgentPlan`),
- executes a chosen tool against the chunk,
- appends the observation to a scratchpad, and
- decides whether to advance to the next chunk or stop.

This produces a bounded prompt on every step (fits the context window), a full
audit trail (scratchpad + logs), and pluggable behavior (custom tools, custom
LLM factory, custom sink).

---

## 2. Architecture at a glance

### 2.1 `DataAgent` — ReAct loop

```
    +---------+     +--------+     +----------+     +-----------+
    |  READ   | --> |  PLAN  | --> |  EXECUTE | --> |  REFLECT  |
    +---------+     +--------+     +----------+     +-----+-----+
         ^                                                |
         |                                                v
         +------------------- next chunk ------------- more? --> FINALIZE
```

| Node       | Responsibility                                                                                     |
| ---------- | -------------------------------------------------------------------------------------------------- |
| `read`     | Load `chunk_size` rows from the source starting at the current `cursor`.                           |
| `plan`     | LLM returns an `AgentPlan` (`thought`, `action`, `tool_call`) using the planner prompt.            |
| `execute`  | Run the chosen tool against the chunk; append a `ToolResult` observation to the scratchpad.        |
| `reflect`  | Advance the cursor; decide whether more data / iterations remain.                                  |
| `finalize` | Flush accumulated `partial_results` to `sink_path` (parquet) and return the terminal state.        |

Key modules:

- `src/product_taxonomy/cm_agents_pipeline/data_agent.py` — graph, planner prompt, JSON parser.
- `src/product_taxonomy/cm_agents_pipeline/state.py` — `DataAgentState`, `AgentPlan`, `ToolCall`, `ToolResult`.
- `src/product_taxonomy/cm_agents_pipeline/tools.py` — default `ToolRegistry` and built-in tools.

### 2.2 KB Ingest / Query pair

```
                +----------------+
                |  parquet file  |
                +--------+-------+
                         |
                         v
    ingest yaml --> KBIngestAgent --> QdrantKnowledgeBase (upsert)
                                             ^
                                             |
    query yaml  --> KBQueryAgent  ---> retrieve top-K --> reshape --> stdout / parquet
```

Key modules:

- `src/product_taxonomy/cm_agents_pipeline/qdrant_retriever.py` — `QdrantKnowledgeBase` (embed + upsert + retrieve).
- `src/product_taxonomy/cm_agents_pipeline/kb_ingest_agent.py` — `KBIngestAgent`.
- `src/product_taxonomy/cm_agents_pipeline/kb_query_agent.py` — `KBQueryAgent`.

---

## 3. Installation

Requires Python **>= 3.11**.

```bash
pdm install
# or
pip install -e .
```

Extra runtime dependencies (already declared in `pyproject.toml`):

- `langchain`, `langgraph` — planner LLM + state graph.
- `qdrant-client` — vector store for the KB CLIs.
- `pandas`, `pyarrow` — parquet I/O.
- `jsonargparse[yaml]` — YAML-driven CLI.

Set your LLM provider credentials as usual (e.g. `OPENAI_API_KEY`) before
running any subcommand that talks to a model.

---

## 4. The CLI

All commands share the same entry point and take exactly **one** YAML config
path:

```bash
product-taxonomy <subcommand> --config_path <path/to/config.yaml>
# or equivalently
python -m product_taxonomy <subcommand> --config_path <path/to/config.yaml>
```

Currently exposed subcommands (see `src/product_taxonomy/cli.py`):

| Subcommand              | What it does                                                                | Config dataclass          | Sample YAML                                              |
| ----------------------- | --------------------------------------------------------------------------- | ------------------------- | -------------------------------------------------------- |
| `run_data_agent`        | Run the ReAct DataAgent over a long source file.                            | `DataAgentConfig`         | `src/product_taxonomy/config/data_agent.yaml`            |
| `run_kb_ingest`         | Embed a candidates parquet and upsert it into a Qdrant collection.          | `KBIngestCLIConfig`       | `src/product_taxonomy/config/kb_ingest_cli.yaml`         |
| `run_kb_query`          | Query the Qdrant KB with a text prompt, reshape hits, optionally save.      | `KBQueryCLIConfig`        | `src/product_taxonomy/config/kb_query_cli.yaml`          |
| `run_retriever_pipeline`| Semantic retriever CLI (legacy, uses `RetrieverCLIConfig`).                 | `RetrieverCLIConfig`      | `src/product_taxonomy/config/retriever_cli.yaml`         |
| `index_fixed_pipeline`  | Ingest for the two-component FixedPipeline (Qdrant KB + LLM predictor).     | `FixedPipelineConfig`     | `src/product_taxonomy/config/fixed_pipeline.yaml`        |
| `run_fixed_pipeline`    | Predict characteristics using the FixedPipeline end-to-end.                 | `FixedPipelineConfig`     | `src/product_taxonomy/config/fixed_pipeline.yaml`        |
| `main_process_testing`  | Load a testing YAML and echo the resolved settings (smoke test).            | `TestingConfig`           | `src/product_taxonomy/config/testing.yaml`               |

The three Data-Agent-flavored ones are documented in detail below.

---

## 5. `run_data_agent` — chunked ReAct processing

### 5.1 Command

```bash
product-taxonomy run_data_agent --config_path src/product_taxonomy/config/data_agent.yaml
```

### 5.2 YAML schema

`src/product_taxonomy/config/config_data_agent.py` defines the following fields:

```yaml
model_name: "gpt-4o-mini"        # any langchain-compatible model id
task: |                          # natural-language description of the goal
  You are processing a long parquet of product catalog rows. For each chunk:
    1. Profile the columns.
    2. Filter to rows whose product_title contains "shampoo".
    3. Add a batch_tag = "shampoo_v1" annotation.
    4. Return the annotated records so they can be accumulated and written to the sink.
  Finish once every chunk has been processed.

source_path: "data/products.parquet"        # parquet | csv | jsonl
sink_path:   "data/products.shampoo.parquet"# optional; parquet output

chunk_size: 500        # rows loaded per iteration
max_iterations: 40     # hard cap on the ReAct loop
preview_rows: 3        # rows from the current chunk shown to the planner
scratchpad_tail: 4     # number of past observations shown to the planner
stream: false          # if true, print each (node, state_delta) as it happens
```

### 5.3 Built-in tools

The default `ToolRegistry` (from `tools.py`) ships with:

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

agent = DataAgent(
    model_name="gpt-4o-mini",
    task="Filter to shampoo products and tag them with brand.",
    source_path="data/products.parquet",
    sink_path="data/products.tagged.parquet",
    chunk_size=500,
)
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

agent = DataAgent(model_name="gpt-4o-mini", task="...", source_path="...", tools=registry)
```

---

## 6. `run_kb_ingest` — populate the knowledge base

Ingests a curated candidates parquet into a Qdrant collection so it can be
queried later.

### 6.1 Command

```bash
product-taxonomy run_kb_ingest --config_path src/product_taxonomy/config/kb_ingest_cli.yaml
```

### 6.2 YAML schema

Defined in `src/product_taxonomy/config/config_kb_ingest_cli.py`:

```yaml
qdrant:
  collection: product_characteristics
  embedding_model: text-embedding-3-small
  vector_size: 1536
  path: ./qdrant_local          # OR set `url:` to talk to a Qdrant server
  distance: Cosine

io:
  input_parquet: data/candidates.parquet
  characteristic_col: characteristic   # column mapped to Candidate.characteristic
  value_col: value                     # column mapped to Candidate.value
  description_col: description         # optional
  batch_size: 64                       # upsert batch size

output_structure:                 # optional; controls the shape of `preview`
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
4. Emits a `KBIngestRunResult` with `rows_written`, `collection`, and a
   `preview` list of the first few records reshaped via `output_structure`.

### 6.4 Programmatic use

```python
from product_taxonomy.cm_agents_pipeline import KBIngestAgent
from product_taxonomy.config.config_kb_ingest_cli import KBIngestCLIConfig

config = KBIngestCLIConfig.from_yaml("src/product_taxonomy/config/kb_ingest_cli.yaml")
result = KBIngestAgent(config).run()
print(result["rows_written"], result["collection"])
```

---

## 7. `run_kb_query` — retrieve from the knowledge base

Runs a text query against a previously-populated Qdrant collection and returns
top-K candidates for a specific characteristic. Results can be reshaped and
optionally written to parquet.

### 7.1 Command

```bash
product-taxonomy run_kb_query --config_path src/product_taxonomy/config/kb_query_cli.yaml
```

### 7.2 YAML schema

Defined in `src/product_taxonomy/config/config_kb_query_cli.py`:

```yaml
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
  output_parquet: output/kb_query_results.parquet    # optional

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
3. Converts each `Candidate` into a flat dict
   (`{**metadata, characteristic, value, description, score}`).
4. Applies `output_structure` if provided (renames + defaults).
5. Optionally writes the reshaped hits to `io.output_parquet`.
6. Prints a `KBQueryRunResult`.

### 7.4 Programmatic use

```python
from product_taxonomy.cm_agents_pipeline import KBQueryAgent
from product_taxonomy.config.config_kb_query_cli import KBQueryCLIConfig

config = KBQueryCLIConfig.from_yaml("src/product_taxonomy/config/kb_query_cli.yaml")
result = KBQueryAgent(config).run()
for hit in result["matches"]:
    print(hit)
```

---

## 8. Optional `output_structure` contract

Both KB CLIs share the same field-mapping mini-DSL for shaping their outputs:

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

If `fields` is empty or the whole `output_structure` block is omitted, the
records are passed through as-is.

---

## 9. Repository layout

```
src/product_taxonomy/
├── cli.py                         # jsonargparse subcommand dispatcher
├── cm_agents_pipeline/
│   ├── data_agent.py              # ReAct loop
│   ├── kb_ingest_agent.py         # KB ingest agent
│   ├── kb_query_agent.py          # KB query agent
│   ├── qdrant_retriever.py        # QdrantKnowledgeBase
│   ├── state.py                   # DataAgentState, AgentPlan, ToolCall, ToolResult
│   ├── tools.py                   # ToolRegistry + built-in tools
│   ├── cm_pipeline.py             # FixedPipeline (KB + LLM predictor)
│   ├── llm_predictor.py           # Component B (LLM characteristic predictor)
│   ├── scrutinizer.py             # Candidate dedup/filter/rerank
│   └── schemas.py                 # Candidate, Prediction, PredictionSet
├── config/
│   ├── config_data_agent.py       # DataAgent YAML → dataclass
│   ├── config_kb_ingest_cli.py    # KB ingest YAML → dataclass + OutputStructure
│   ├── config_kb_query_cli.py     # KB query YAML → dataclass
│   ├── config_fixed_pipeline.py   # FixedPipeline YAML → dataclass
│   ├── config_retriever_cli.py    # retriever CLI YAML → dataclass
│   ├── results.py                 # Renderable *RunResult dataclasses
│   ├── _safe_io.py                # YAML safety, path allowlisting
│   ├── data_agent.yaml            # sample DataAgent config
│   ├── kb_ingest_cli.yaml         # sample KB ingest config
│   ├── kb_query_cli.yaml          # sample KB query config
│   ├── retriever_cli.yaml         # sample retriever config
│   └── fixed_pipeline.yaml        # sample FixedPipeline config
└── utils/
    ├── helpers.py                 # chunk loading, LLM factory
    └── logger.py                  # file + console loggers
```

Runtime logs are written to `logs/*.log` (one file per agent).

---

## 10. Extending

- **Custom LLM factory** — pass `llm_factory=lambda model: my_callable` to
  `DataAgent(...)` to plug in any provider or a deterministic stub for tests.
- **Custom tools** — build your own `ToolRegistry` (or extend
  `build_default_registry()`), then pass it via `tools=...`.
- **Custom Qdrant embedder** — pass `embedder_factory=lambda model: my_embed_fn`
  to `QdrantKnowledgeBase` when constructing an agent yourself.
- **Custom output shape** — the KB CLIs pick up any user-defined
  `output_structure.fields` list without code changes.

---

## 11. Quick start (end-to-end)

```bash
# 1. Ingest curated candidates into the KB.
product-taxonomy run_kb_ingest --config_path src/product_taxonomy/config/kb_ingest_cli.yaml

# 2. Query the KB with a natural-language prompt.
product-taxonomy run_kb_query --config_path src/product_taxonomy/config/kb_query_cli.yaml

# 3. Run the ReAct DataAgent over a long parquet.
product-taxonomy run_data_agent --config_path src/product_taxonomy/config/data_agent.yaml
```

Each run prints a formatted result summary (see the `*RunResult` classes in
`src/product_taxonomy/config/results.py`) and writes any produced parquet /
scratchpad / logs to disk.
