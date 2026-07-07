# DataAgent Best Practices & Recipes

Quick reference guide for common data processing scenarios with the optimized DataAgent.

---

## Table of Contents
1. [Filtering & Selection](#filtering--selection)
2. [Data Cleaning](#data-cleaning)
3. [Validation & Quality](#validation--quality)
4. [Transformation & Enrichment](#transformation--enrichment)
5. [Deduplication](#deduplication)
6. [Classification](#classification)
7. [Export & Analysis](#export--analysis)

---

## Filtering & Selection

### Simple Text Filter
```python
agent = DataAgent(
    model_name="gpt-4o-mini",
    task="""
    Filter products:
    1. Keep only items where category contains 'Electronics'
    2. Write filtered items to sink
    """,
    source_path="data/products.parquet",
    sink_path="data/electronics.parquet",
    chunk_size=500,
)
```

### Multi-Column Filter
```python
agent = DataAgent(
    model_name="gpt-4o-mini",
    task="""
    Advanced filtering:
    1. Filter to products where:
       - category = 'Electronics' OR category = 'Gadgets'
       - price between 50-500
       - stock > 0
    2. Select only: product_id, name, price, category
    3. Write to sink
    """,
    source_path="data/products.parquet",
    sink_path="data/filtered.parquet",
    chunk_size=500,
)
```

### Complex Condition Filter
```python
agent = DataAgent(
    model_name="gpt-4o-mini",
    task="""
    Complex filtering:
    1. Profile chunk to understand data
    2. Keep products where:
       - name is not null and not empty
       - price is > 0
       - rating >= 4.0 (if exists)
    3. Deduplicate by product_id
    4. Add field: filtered_date = '2024-01-15'
    5. Write to sink
    """,
    source_path="data/raw.parquet",
    sink_path="data/quality.parquet",
    chunk_size=500,
)
```

---

## Data Cleaning

### Remove Duplicates
```python
agent = DataAgent(
    model_name="gpt-4o-mini",
    task="""
    Clean duplicates:
    1. For each chunk, identify and remove duplicate records
    2. Dedup by product_id (keep first occurrence)
    3. Write unique records to sink
    """,
    source_path="data/raw.parquet",
    sink_path="data/deduplicated.parquet",
    chunk_size=500,
)
```

### Normalize Text Fields
```python
agent = DataAgent(
    model_name="gpt-4o-mini",
    task="""
    Normalize text:
    1. For each record:
       - Convert product_name to lowercase
       - Trim whitespace from all string fields
       - Replace null descriptions with 'No description'
    2. Remove duplicates by product_id
    3. Write normalized data to sink
    """,
    source_path="data/raw.parquet",
    sink_path="data/normalized.parquet",
    chunk_size=500,
)
```

### Handle Missing Values
```python
agent = DataAgent(
    model_name="gpt-4o-mini",
    task="""
    Handle missing data:
    1. For each chunk, validate presence of required fields: id, name, price
    2. Remove records where id or price is missing
    3. For optional fields (description, rating):
       - Keep as-is if present
       - Mark missing values explicitly
    4. Filter valid records and write to sink
    """,
    source_path="data/raw.parquet",
    sink_path="data/clean.parquet",
    chunk_size=500,
)
```

---

## Validation & Quality

### Data Quality Assessment
```python
agent = DataAgent(
    model_name="gpt-4o-mini",
    task="""
    Assess data quality:
    1. Profile each chunk - check column stats
    2. Validate required fields: product_id, name, price
    3. Check data types and ranges
    4. Identify and report issues
    5. Write valid records to sink
    """,
    source_path="data/raw.parquet",
    sink_path="data/valid.parquet",
    chunk_size=500,
    max_iterations=30,
)
```

### Schema Validation
```python
agent = DataAgent(
    model_name="gpt-4o-mini",
    task="""
    Validate schema:
    1. Profile each chunk to check columns
    2. Verify expected columns exist: id, name, category, price, stock
    3. Verify expected data types
    4. Filter to records matching schema
    5. Write valid records to sink
    """,
    source_path="data/raw.parquet",
    sink_path="data/schema_valid.parquet",
    chunk_size=500,
)
```

### Range & Format Validation
```python
agent = DataAgent(
    model_name="gpt-4o-mini",
    task="""
    Validate values:
    1. For each record, validate:
       - price > 0
       - stock >= 0
       - rating between 0-5 (if present)
       - name length > 0
       - email matches email format (if present)
    2. Keep valid records only
    3. Write to sink with validation_passed flag
    """,
    source_path="data/raw.parquet",
    sink_path="data/validated.parquet",
    chunk_size=500,
)
```

---

## Transformation & Enrichment

### Add Computed Fields
```python
agent = DataAgent(
    model_name="gpt-4o-mini",
    task="""
    Enrich with computed fields:
    1. For each product record:
       - Categorize by price:
         * price < 20: tier='budget'
         * 20-100: tier='mid'
         * >100: tier='premium'
       - Add processing_date = '2024-01-15'
       - Add is_available = true
    2. Write enriched records to sink
    """,
    source_path="data/products.parquet",
    sink_path="data/enriched.parquet",
    chunk_size=500,
)
```

### Extract Information
```python
agent = DataAgent(
    model_name="gpt-4o-mini",
    task="""
    Extract product details:
    1. From each product name, extract:
       - Brand (first word often is brand)
       - Category keywords
       - Size/quantity if present
    2. Add as new fields: extracted_brand, extracted_category, extracted_size
    3. Keep original name field
    4. Write to sink
    """,
    source_path="data/products.parquet",
    sink_path="data/extracted.parquet",
    chunk_size=500,
)
```

### Categorize & Tag
```python
agent = DataAgent(
    model_name="gpt-4o-mini",
    task="""
    Categorize products:
    1. Read each product
    2. Categorize by name/category:
       - 'shampoo', 'conditioner' → category='Hair'
       - 'face', 'cream', 'serum' → category='Skincare'
       - 'soap', 'lotion', 'body' → category='Body'
       - else → category='Other'
    3. Add tags based on price:
       - >100: add tag='premium'
       - 20-100: add tag='standard'
       - <20: add tag='budget'
    4. Write categorized records to sink
    """,
    source_path="data/products.parquet",
    sink_path="data/categorized.parquet",
    chunk_size=500,
)
```

---

## Deduplication

### Simple Deduplication
```python
agent = DataAgent(
    model_name="gpt-4o-mini",
    task="""
    Remove duplicates:
    1. For each chunk, remove exact duplicates
    2. Keep first occurrence of each unique record
    3. Write unique records to sink
    """,
    source_path="data/raw.parquet",
    sink_path="data/unique.parquet",
    chunk_size=500,
)
```

### Dedup by Key Column
```python
agent = DataAgent(
    model_name="gpt-4o-mini",
    task="""
    Dedup by ID:
    1. Remove records with duplicate product_id
    2. Keep first occurrence for each product_id
    3. Write deduplicated data to sink
    """,
    source_path="data/raw.parquet",
    sink_path="data/unique_by_id.parquet",
    chunk_size=500,
)
```

### Dedup by Multiple Columns
```python
agent = DataAgent(
    model_name="gpt-4o-mini",
    task="""
    Dedup by composite key:
    1. Remove records with duplicate (product_id, variant) pairs
    2. Keep first occurrence of each unique combination
    3. Write deduplicated data to sink
    """,
    source_path="data/raw.parquet",
    sink_path="data/unique_variants.parquet",
    chunk_size=500,
)
```

---

## Classification

### Binary Classification
```python
agent = DataAgent(
    model_name="gpt-4o-mini",
    task="""
    Classify products:
    1. For each product:
       - If price >= 100: mark as 'premium' = true
       - Otherwise: mark as 'premium' = false
    2. Write classified records to sink
    """,
    source_path="data/products.parquet",
    sink_path="data/classified.parquet",
    chunk_size=500,
)
```

### Multi-Class Classification
```python
agent = DataAgent(
    model_name="gpt-4o-mini",
    task="""
    Multi-class categorization:
    1. Based on product name, assign category:
       - Electronics: laptop, phone, tablet, camera, headphone
       - Home: furniture, decor, bed, pillow, curtain
       - Beauty: shampoo, lipstick, mascara, foundation, perfume
       - Food: coffee, chocolate, snack, drink
       - Other: anything else
    2. Write categorized records to sink
    """,
    source_path="data/products.parquet",
    sink_path="data/categorized.parquet",
    chunk_size=500,
)
```

### Conditional Classification
```python
agent = DataAgent(
    model_name="gpt-4o-mini",
    task="""
    Tiered classification:
    1. Classify by multiple factors:
       - Price tier: budget (<$20), mid ($20-$100), premium (>$100)
       - Availability: in_stock (stock>0), low_stock (stock<=5), out_of_stock (stock=0)
       - Quality: high (rating>4.5), good (3.5-4.5), fair (2.5-3.5), poor (<2.5)
    2. Combine into classification_level
    3. Write classified records to sink
    """,
    source_path="data/products.parquet",
    sink_path="data/tiered.parquet",
    chunk_size=500,
)
```

---

## Export & Analysis

### Sample Export
```python
agent = DataAgent(
    model_name="gpt-4o-mini",
    task="""
    Analyze and export:
    1. Profile each chunk to understand data
    2. Export sample of 5 records for inspection
    3. Filter and clean data
    4. Deduplicate by product_id
    5. Write full cleaned dataset to sink
    """,
    source_path="data/raw.parquet",
    sink_path="data/clean.parquet",
    chunk_size=500,
)
```

### Stratified Export
```python
agent = DataAgent(
    model_name="gpt-4o-mini",
    task="""
    Stratified analysis:
    1. Group products by category (from name/metadata)
    2. For each category, export sample records
    3. Calculate statistics: count, avg_price, price_range
    4. Write analysis summary to logs
    5. Write all records to sink with category tags
    """,
    source_path="data/products.parquet",
    sink_path="data/tagged.parquet",
    chunk_size=500,
)
```

### Quality Report
```python
agent = DataAgent(
    model_name="gpt-4o-mini",
    task="""
    Quality reporting:
    1. Validate each chunk:
       - Required fields present
       - Data types correct
       - Values in valid ranges
    2. Count valid and invalid records
    3. Log statistics and issues
    4. Write valid records to sink
    5. Report summary metrics
    """,
    source_path="data/raw.parquet",
    sink_path="data/valid.parquet",
    chunk_size=500,
    max_iterations=25,
)
```

---

## Combined Pipelines

### Complete Data Pipeline
```python
agent = DataAgent(
    model_name="gpt-4o-mini",
    task="""
    Complete ETL pipeline:
    
    EXTRACT:
    1. Read and profile each chunk
    2. Validate presence of required fields: id, name, price
    
    TRANSFORM:
    3. Remove records with null id or price
    4. Normalize names to lowercase
    5. Trim whitespace from all string fields
    6. Categorize by price: budget (<$20), mid ($20-$100), premium (>$100)
    7. Deduplicate by id (keep first)
    
    LOAD:
    8. Add metadata: processed_date='2024-01-15', version=2
    9. Write final records to sink
    """,
    source_path="data/raw.parquet",
    sink_path="data/processed.parquet",
    chunk_size=500,
    max_iterations=30,
)

# Execute with monitoring
for node_name, state_delta in agent.stream():
    if node_name == "execute":
        if "partial_results" in state_delta:
            print(f"Added {len(state_delta['partial_results'])} records")

result = agent.run()
print(f"Pipeline complete: {len(result['partial_results'])} records processed")
```

### Quality & Enrichment Pipeline
```python
agent = DataAgent(
    model_name="gpt-4o-mini",
    task="""
    Quality + Enrichment Pipeline:
    
    1. QUALITY CHECKS:
       - Validate required columns: id, name, price
       - Check no null prices or empty names
       - Export sample for inspection
    
    2. DATA CLEANING:
       - Normalize names (lowercase, trim)
       - Remove duplicates by id
       - Filter invalid records
    
    3. ENRICHMENT:
       - Add price_tier: budget/mid/premium
       - Add quality_score based on fields present
       - Add processing_status: processed
    
    4. OUTPUT:
       - Write enriched, clean data to sink
    """,
    source_path="data/raw.parquet",
    sink_path="data/enriched_clean.parquet",
    chunk_size=500,
    max_iterations=30,
)
```

---

## Performance Tips by Scenario

### High Volume (millions of records)
```python
agent = DataAgent(
    model_name="gpt-4o-mini",
    task="Your task here",
    source_path="data/huge.parquet",
    sink_path="data/output.parquet",
    chunk_size=2000,          # Larger chunks
    preview_rows=2,           # Fewer rows in prompt
    scratchpad_tail=2,        # Less history
    max_iterations=15,        # Faster completion
)
```

### Complex Logic
```python
agent = DataAgent(
    model_name="gpt-4o-mini",
    task="Your complex task here",
    source_path="data/input.parquet",
    sink_path="data/output.parquet",
    chunk_size=200,           # Smaller chunks
    preview_rows=5,           # More context
    scratchpad_tail=6,        # More history
    max_iterations=50,        # Allow more iterations
)
```

### Production/High Accuracy
```python
agent = DataAgent(
    model_name="gpt-4o-mini",
    task="Your critical task here",
    source_path="data/input.parquet",
    sink_path="data/output.parquet",
    chunk_size=250,           # Medium chunks
    preview_rows=4,           # Good context
    scratchpad_tail=5,        # Good history
    max_iterations=40,        # Careful iteration
)
```

---

## Monitoring Template

```python
def run_agent_with_monitoring(agent):
    """Run agent with comprehensive monitoring."""
    
    metrics = {
        "iterations": 0,
        "tools_by_name": {},
        "successful": 0,
        "failed": 0,
        "records_written": 0,
    }
    
    print("Starting agent execution...")
    
    for node_name, state_delta in agent.stream():
        if node_name == "plan":
            metrics["iterations"] += 1
            print(f"\n[Iteration {metrics['iterations']}]")
        
        if node_name == "execute":
            if "scratchpad" in state_delta:
                for obs in state_delta["scratchpad"]:
                    tool = obs.get("tool", "unknown")
                    metrics["tools_by_name"][tool] = metrics["tools_by_name"].get(tool, 0) + 1
                    
                    if obs.get("ok"):
                        metrics["successful"] += 1
                        print(f"  ✓ {tool}: {obs.get('summary')}")
                    else:
                        metrics["failed"] += 1
                        print(f"  ✗ {tool}: {obs.get('error')}")
            
            if "partial_results" in state_delta:
                count = len(state_delta["partial_results"])
                metrics["records_written"] += count
                print(f"  → Written {count} records (total: {metrics['records_written']})")
    
    # Final report
    print("\n" + "=" * 60)
    print("EXECUTION SUMMARY")
    print("=" * 60)
    print(f"Total Iterations: {metrics['iterations']}")
    print(f"Successful Operations: {metrics['successful']}")
    print(f"Failed Operations: {metrics['failed']}")
    print(f"Total Records Written: {metrics['records_written']}")
    print(f"\nTools Used:")
    for tool, count in sorted(metrics["tools_by_name"].items()):
        print(f"  - {tool}: {count}")
    print("=" * 60)
    
    return metrics
```

---

## Quick Reference: Tool Selection

| Scenario | Tool | Example |
|----------|------|---------|
| Basic filtering | `filter_records` | Find products with "shampoo" |
| Advanced filtering | `filter_by_condition` | Find products with price > 100 |
| Duplicates | `deduplicate_records` | Remove by product_id |
| Quality check | `validate_records` | Check required columns |
| Normalization | `batch_transform` | Convert to lowercase |
| Inspection | `export_sample` | View first 10 records |
| Statistics | `profile_chunk` | Get column stats |
| Tagging | `annotate_records` | Add processing_date |
| Column select | `select_columns` | Keep specific columns |
| Save data | `write_parquet` | Write to output file |

---

## Troubleshooting Quick Reference

| Issue | Solution |
|-------|----------|
| Tool not found | Check exact tool name in registry |
| Invalid args | Verify argument types match schema |
| Too many iterations | Increase chunk_size or simplify task |
| Poor accuracy | Add more detail to task description |
| Slow execution | Reduce preview_rows and scratchpad_tail |
| JSON parse errors | Check LLM logs, usually recovers automatically |
| Memory issues | Reduce chunk_size |
| High costs | Use smaller model or fewer iterations |

---

For more information, see `DATAAGENT_OPTIMIZATION_GUIDE.md` and `DATAAGENT_EXAMPLES.py`.
