# DataAgent Optimization Guide

## Overview
This guide explains the improvements made to the DataAgent system for better accuracy and performance.

## Key Improvements

### 1. Enhanced Prompt Engineering
**What Changed**: The planner prompt is now more detailed and explicit about task requirements.

**Benefits**:
- More accurate tool selection by the LLM
- Better reasoning through "thought" field
- Clear rules prevent invalid choices
- Improved consistency in planning

**Example**:
```python
agent = DataAgent(
    model_name="gpt-4o-mini",
    task="Filter products where category is 'Electronics' and price > 100. Tag them as 'premium'.",
    source_path="data/products.parquet",
    chunk_size=500,
)
```

### 2. Robust JSON Parsing with Multiple Fallback Strategies
**What Changed**: The `_parse_plan()` method now has 4 fallback strategies for parsing LLM output.

**Benefits**:
- Handles various LLM response formats (fenced blocks, escaped quotes, etc.)
- Better error recovery without stopping execution
- Detailed logging of parse failures

**Strategies Used**:
1. Direct JSON parsing
2. Extract from code fences (```json ... ```)
3. Find JSON object boundaries
4. Clean and retry with common fixes

### 3. Improved Tool Execution with Validation
**What Changed**: Tool calls are now validated before execution.

**Benefits**:
- Prevents crashes from invalid tool names
- Better error messages for argument mismatches
- Detailed logging of tool execution

**Features**:
- Tool existence verification
- Argument type validation
- Graceful error handling
- Tool success/failure tracking

### 4. New Advanced Tools

#### `filter_by_condition`
```python
# More flexible filtering with multiple comparison types
tool.run(chunk, column="price", value=100, match_type="greater")
tool.run(chunk, column="status", value="active", match_type="exact")
tool.run(chunk, column="description", value="premium", match_type="contains")
```

#### `deduplicate_records`
```python
# Remove duplicates efficiently
tool.run(chunk, columns=["product_id", "sku"])  # Dedup on specific columns
tool.run(chunk, columns=[])  # Dedup on all columns
```

#### `validate_records`
```python
# Quality assurance checks
result = tool.run(chunk, required_columns=["product_id", "name", "price"])
# Returns: valid count, invalid count, sample errors
```

#### `batch_transform`
```python
# Apply transformations in bulk
tool.run(chunk, operation="uppercase", column="category")
tool.run(chunk, operation="lowercase", column="name")
tool.run(chunk, operation="trim", column="description")
tool.run(chunk, operation="replace", column="status", replacement="active")
```

#### `export_sample`
```python
# Inspect sample records during execution
result = tool.run(chunk, max_records=10)
# Useful for debugging and monitoring
```

### 5. Enhanced LLM Module
**What Changed**: The LLM client now includes caching, better error handling, and logging.

**Features**:
- Model initialization caching
- Retry middleware for resilience
- Detailed logging for debugging
- Temperature and token control

**Usage**:
```python
from product_taxonomy.utils.llm import llm

client = llm(
    model_name="gpt-4o-mini",
    temperature=0.7,  # More deterministic for data tasks
    max_tokens=1000   # Control response length
)
```

---

## Best Practices for Accuracy

### 1. Task Definition
**Good**: Clear, specific task description
```python
task = "Filter to products in 'Shampoo' category where price is between 5-50. Tag with category='Shampoo' and tier='mid-range'. Write to sink."
```

**Bad**: Vague task description
```python
task = "Process the data"
```

### 2. Chunk Size Optimization
```python
# For wide schemas (many columns), use smaller chunks
agent = DataAgent(chunk_size=100, ...)  # 100 rows

# For narrow schemas (few columns), can use larger chunks
agent = DataAgent(chunk_size=2000, ...)  # 2000 rows

# Default: 500 rows (good balance)
agent = DataAgent(chunk_size=500, ...)
```

### 3. Tool Selection Strategy
The DataAgent now has these tools in priority order:

1. **profile_chunk** - Always available, safe choice for exploration
2. **filter_records** / **filter_by_condition** - Primary filtering
3. **deduplicate_records** - Remove duplicates
4. **validate_records** - Quality checks
5. **batch_transform** - Apply transformations
6. **select_columns** - Column projection
7. **annotate_records** - Add metadata
8. **write_parquet** - Persist results
9. **export_sample** - Inspection

### 4. Monitoring Progress
```python
# Stream execution to monitor progress
for node_name, state_delta in agent.stream():
    print(f"Node: {node_name}")
    if "scratchpad" in state_delta:
        observations = state_delta["scratchpad"]
        print(f"  Observations: {observations}")
    if "partial_results" in state_delta:
        print(f"  Added records: {len(state_delta['partial_results'])}")
```

### 5. Error Handling
```python
final_state = agent.run()

# Check result
print(f"Stop reason: {final_state['stop_reason']}")
print(f"Records processed: {len(final_state['partial_results'])}")

# Analyze failures
scratchpad = final_state.get('scratchpad', [])
failures = [obs for obs in scratchpad if not obs.get('ok')]
print(f"Failed operations: {len(failures)}")
```

---

## Configuration Optimization

### Via YAML Config
```yaml
# config/data_agent.yaml
model_name: "gpt-4o-mini"
task: "Classify products by category and tag quality"
source_path: "data/raw/products.parquet"
sink_path: "data/processed/products_tagged.parquet"
chunk_size: 500
max_iterations: 25
preview_rows: 3
scratchpad_tail: 4
```

### Via Python Code
```python
from product_taxonomy.cm_agents_pipeline import DataAgent

agent = DataAgent(
    model_name="gpt-4o-mini",
    task="Your detailed task here",
    source_path="data/input.parquet",
    sink_path="data/output.parquet",
    chunk_size=500,
    max_iterations=25,
    preview_rows=3,
    scratchpad_tail=4,
)

result = agent.run()
```

---

## Performance Tips

### 1. Preview Rows (preview_rows)
- **Lower** (1-2): Faster LLM calls, less context
- **Higher** (5-10): Better decisions, slower LLM calls
- **Default**: 3 (balanced)

### 2. Scratchpad Tail (scratchpad_tail)
- **Lower** (2-3): Faster context, may lose important history
- **Higher** (6-10): Better context, slower LLM calls
- **Default**: 4 (balanced)

### 3. Max Iterations
- **Typical range**: 20-50
- **Set based on**: Expected data complexity and token budget
- **Safety mechanism**: Prevents infinite loops

### 4. Chunk Size Trade-offs
| Size | Pros | Cons |
|------|------|------|
| **100** | Fast iteration, precise | More LLM calls |
| **500** | Balanced | N/A |
| **1000+** | Few LLM calls | Slow iteration, harder decisions |

---

## Advanced Usage: Custom Tools

### Register Custom Tool
```python
from product_taxonomy.cm_agents_pipeline.tools import ToolRegistry

registry = ToolRegistry()
from product_taxonomy.cm_agents_pipeline.tools import build_default_registry

# Start with defaults
registry = build_default_registry()

# Add custom tool
@registry.register(
    "extract_brand",
    "Extract brand name from product title using pattern matching",
    args_schema={"column": "str", "patterns": "list[str]"}
)
def extract_brand(chunk, column, patterns):
    import re
    result = []
    for record in chunk:
        text = str(record.get(column, ""))
        brand = None
        for pattern in patterns:
            match = re.search(pattern, text, re.IGNORECASE)
            if match:
                brand = match.group(1)
                break
        result.append({**record, "extracted_brand": brand})
    return result

# Use in agent
agent = DataAgent(
    model_name="gpt-4o-mini",
    task="Extract brands from product titles",
    source_path="data/products.parquet",
    tools=registry,
)
```

---

## Debugging & Logging

### Enable Debug Logging
```python
import logging

logging.basicConfig(level=logging.DEBUG)
logger = logging.getLogger("product_taxonomy.data_agent")
```

### Check Logs
```bash
# View agent execution logs
tail -f logs/data_agent.log

# View LLM calls
tail -f logs/llm.log
```

### Monitor Execution
```python
final_state = agent.run()

# Inspect state
print("Execution Details:")
print(f"  Total iterations: {final_state['iteration']}")
print(f"  Final stop reason: {final_state['stop_reason']}")
print(f"  Records produced: {len(final_state['partial_results'])}")
print(f"  Execution trace: {len(final_state['scratchpad'])} observations")
```

---

## Common Issues & Solutions

### Issue: "Tool 'X' not registered"
**Cause**: Tool name mismatch in prompt
**Solution**: Check tool name exactly matches registry name
```python
# These are different:
"filter_records"  # Correct
"filter_record"   # Wrong
```

### Issue: Invalid JSON from LLM
**Cause**: LLM response format mismatch
**Solution**: Parser now handles this automatically with multiple strategies
**Fallback**: Check logs for parse errors and adjust prompt

### Issue: High iteration count
**Cause**: Task too vague or chunk size too small
**Solution**:
- Make task more specific
- Increase chunk_size
- Use tool that better matches task

### Issue: Poor accuracy
**Cause**: Task description unclear or wrong tools available
**Solution**:
- Rewrite task with examples
- Add custom tools for your domain
- Reduce preview_rows for focused decisions

---

## Example Workflows

### Example 1: Product Classification
```python
agent = DataAgent(
    model_name="gpt-4o-mini",
    task="""
    Classify products by category from the title:
    - If 'shampoo' or 'conditioner': category='Hair Care'
    - If 'face' or 'serum': category='Skincare'
    - Otherwise: category='Other'
    Tag all records with processing_date='2024-01-15'
    """,
    source_path="data/products.parquet",
    sink_path="data/classified.parquet",
    chunk_size=500,
)
result = agent.run()
```

### Example 2: Data Quality Assessment
```python
agent = DataAgent(
    model_name="gpt-4o-mini",
    task="""
    Assess data quality:
    1. Profile each chunk
    2. Validate that all required columns are present: id, name, price
    3. Deduplicate on 'id' column
    4. Export samples for inspection
    5. Write cleaned data to sink
    """,
    source_path="data/raw.parquet",
    sink_path="data/cleaned.parquet",
)
result = agent.run()
```

### Example 3: Data Enrichment
```python
agent = DataAgent(
    model_name="gpt-4o-mini",
    task="""
    Enrich product data:
    1. Filter to products with price > 0
    2. Transform names to lowercase
    3. Deduplicate by product_id
    4. Add metadata: processed=true, version=2
    5. Write to sink
    """,
    source_path="data/raw.parquet",
    sink_path="data/enriched.parquet",
    chunk_size=1000,
)
result = agent.run()
```

---

## Summary

The optimized DataAgent provides:
✅ Better accuracy through improved prompting
✅ More robust error handling
✅ Advanced tools for complex data tasks
✅ Enhanced logging and debugging
✅ Flexible configuration for different scenarios
✅ Best practices documentation

For questions or issues, check logs and monitor execution using the streaming API.
