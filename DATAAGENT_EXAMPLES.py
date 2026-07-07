"""
Example usage of the optimized DataAgent with advanced features.

This module demonstrates:
1. Basic agent setup
2. Using new tools
3. Custom task definitions
4. Monitoring execution
5. Error handling
"""

from product_taxonomy.cm_agents_pipeline import DataAgent
from product_taxonomy.cm_agents_pipeline.tools import build_default_registry


# ==============================================================================
# Example 1: Basic Product Classification
# ==============================================================================

def example_basic_classification():
    """Simple product classification task."""
    
    agent = DataAgent(
        model_name="gpt-4o-mini",
        task="""
        Classify products by category:
        - Products with 'shampoo' or 'conditioner' in the name → category='Hair Care'
        - Products with 'face' or 'serum' in the name → category='Skincare'
        - Products with 'body' or 'lotion' in the name → category='Body Care'
        - Everything else → category='Other'
        
        Then annotate with processing_date='2024-01-15'.
        Finally, write all records to the sink.
        """,
        source_path="data/products.parquet",
        sink_path="data/products_classified.parquet",
        chunk_size=500,
        max_iterations=20,
    )
    
    # Execute
    final_state = agent.run()
    
    # Report results
    print(f"Classification Complete!")
    print(f"  Stop reason: {final_state['stop_reason']}")
    print(f"  Total iterations: {final_state['iteration']}")
    print(f"  Records processed: {len(final_state['partial_results'])}")
    
    return final_state


# ==============================================================================
# Example 2: Data Quality Validation
# ==============================================================================

def example_data_quality():
    """Validate and clean data quality."""
    
    agent = DataAgent(
        model_name="gpt-4o-mini",
        task="""
        Perform data quality checks:
        1. For each chunk, validate that required columns exist: product_id, name, price
        2. Remove duplicate records based on product_id
        3. Filter out records where price is null or <= 0
        4. For remaining records, trim whitespace from name and category columns
        5. Write cleaned records to sink
        """,
        source_path="data/raw_products.parquet",
        sink_path="data/products_cleaned.parquet",
        chunk_size=500,
        max_iterations=25,
        preview_rows=3,
        scratchpad_tail=4,
    )
    
    # Stream execution for real-time monitoring
    print("Starting data quality validation...")
    total_processed = 0
    failed_operations = 0
    
    for node_name, state_delta in agent.stream():
        if node_name == "execute" and "partial_results" in state_delta:
            records_added = len(state_delta["partial_results"])
            total_processed += records_added
            print(f"  Added {records_added} records (total: {total_processed})")
        
        if node_name == "execute" and "scratchpad" in state_delta:
            for obs in state_delta["scratchpad"]:
                if not obs.get("ok"):
                    failed_operations += 1
                    print(f"  ⚠️  Operation failed: {obs.get('error')}")
    
    print(f"\nQuality Check Complete!")
    print(f"  Total records processed: {total_processed}")
    print(f"  Failed operations: {failed_operations}")


# ==============================================================================
# Example 3: Product Enrichment with Custom Logic
# ==============================================================================

def example_product_enrichment():
    """Enrich products with derived fields."""
    
    agent = DataAgent(
        model_name="gpt-4o-mini",
        task="""
        Enrich product data:
        1. Profile the chunk to understand schema
        2. Filter to products where price > 0 and name is not null
        3. For remaining products:
           - Transform name to lowercase for consistency
           - Remove duplicates by product_id (keep first)
           - Add these annotations:
             * enriched: true
             * enrichment_version: 2
             * processing_timestamp: 2024-01-15
        4. Export a sample (10 records) to inspect results
        5. Write all enriched records to sink
        """,
        source_path="data/products.parquet",
        sink_path="data/products_enriched.parquet",
        chunk_size=500,
        max_iterations=20,
    )
    
    final_state = agent.run()
    
    # Analyze execution
    print(f"Enrichment Complete!")
    print(f"  Status: {final_state['stop_reason']}")
    print(f"  Records created: {len(final_state['partial_results'])}")
    
    # Inspect sample scratchpad
    scratchpad = final_state.get('scratchpad', [])
    if scratchpad:
        print(f"\n  Last 3 operations:")
        for obs in scratchpad[-3:]:
            status = "✓" if obs.get('ok') else "✗"
            print(f"    {status} {obs.get('tool')}: {obs.get('summary')}")


# ==============================================================================
# Example 4: Advanced Filtering and Validation
# ==============================================================================

def example_advanced_filtering():
    """Use advanced filtering with validation."""
    
    agent = DataAgent(
        model_name="gpt-4o-mini",
        task="""
        Filter and validate products:
        1. Profile chunk
        2. Keep only products where category matches 'Electronics' (case-insensitive)
        3. Validate that filtered records have: product_id, price, description (all non-null)
        4. Among valid records, filter to those with price >= 50
        5. Tag all kept records with:
           - tier: 'premium'
           - source: 'electronics_feed'
        6. Write tagged records to sink
        """,
        source_path="data/products.parquet",
        sink_path="data/products_premium_electronics.parquet",
        chunk_size=500,
    )
    
    # Run with error tracking
    final_state = agent.run()
    
    print(f"Advanced Filtering Complete!")
    print(f"  Records written: {len(final_state['partial_results'])}")
    
    # Check for errors
    errors = [
        obs for obs in final_state.get('scratchpad', [])
        if obs.get('error')
    ]
    if errors:
        print(f"  Errors encountered: {len(errors)}")
        for err in errors[:5]:
            print(f"    - {err['error']}")


# ==============================================================================
# Example 5: Using Custom Tools
# ==============================================================================

def example_custom_tools():
    """Demonstrate registering and using custom tools."""
    
    from product_taxonomy.cm_agents_pipeline.tools import ToolRegistry
    import re
    
    # Start with default tools
    registry = build_default_registry()
    
    # Add custom tool: extract price tier
    @registry.register(
        "categorize_by_price",
        "Categorize products into price tiers: budget (0-20), mid (20-100), premium (100+)",
        args_schema={"price_column": "str"}
    )
    def categorize_by_price(chunk, price_column):
        """Add price tier category."""
        result = []
        for record in chunk:
            price = record.get(price_column, 0)
            try:
                price_val = float(price) if price else 0
                if price_val < 20:
                    tier = "budget"
                elif price_val < 100:
                    tier = "mid"
                else:
                    tier = "premium"
            except (ValueError, TypeError):
                tier = "unknown"
            
            result.append({**record, "price_tier": tier})
        return result
    
    # Use agent with custom tool
    agent = DataAgent(
        model_name="gpt-4o-mini",
        task="""
        Categorize products by price:
        1. Profile each chunk
        2. Use categorize_by_price tool to add price_tier field
        3. Deduplicate by product_id
        4. Filter to premium products (price_tier='premium')
        5. Write premium products to sink
        """,
        source_path="data/products.parquet",
        sink_path="data/premium_products.parquet",
        tools=registry,  # Pass custom registry
        chunk_size=500,
    )
    
    final_state = agent.run()
    print(f"Custom Tool Execution Complete!")
    print(f"  Premium products: {len(final_state['partial_results'])}")


# ==============================================================================
# Example 6: Full Pipeline with Monitoring
# ==============================================================================

def example_full_pipeline():
    """Complete pipeline with detailed monitoring."""
    
    agent = DataAgent(
        model_name="gpt-4o-mini",
        task="""
        Complete product processing pipeline:
        1. Profile each chunk (understand schema and data quality)
        2. Validate required fields: product_id, name, category, price
        3. Filter invalid records (remove null prices or empty names)
        4. Deduplicate by product_id
        5. Transform product names to lowercase
        6. Categorize by price tier (budget/mid/premium)
        7. Annotate with processing metadata
        8. Write final results to sink
        """,
        source_path="data/raw_products.parquet",
        sink_path="data/processed_products.parquet",
        chunk_size=500,
        max_iterations=30,
    )
    
    # Track execution metrics
    metrics = {
        "total_iterations": 0,
        "tools_called": {},
        "successful_operations": 0,
        "failed_operations": 0,
        "records_processed": 0,
    }
    
    print("=" * 60)
    print("PRODUCT PROCESSING PIPELINE")
    print("=" * 60)
    
    # Stream and monitor
    for node_name, state_delta in agent.stream():
        if node_name == "plan" and "iteration" in state_delta:
            metrics["total_iterations"] += 1
        
        if node_name == "execute" and "scratchpad" in state_delta:
            for obs in state_delta["scratchpad"]:
                tool = obs.get("tool")
                if tool:
                    metrics["tools_called"][tool] = metrics["tools_called"].get(tool, 0) + 1
                
                if obs.get("ok"):
                    metrics["successful_operations"] += 1
                else:
                    metrics["failed_operations"] += 1
        
        if node_name == "execute" and "partial_results" in state_delta:
            records = len(state_delta["partial_results"])
            metrics["records_processed"] += records
            print(f"📊 Iteration {metrics['total_iterations']}: Added {records} records")
    
    # Final report
    print("\n" + "=" * 60)
    print("PIPELINE EXECUTION SUMMARY")
    print("=" * 60)
    print(f"Total Iterations: {metrics['total_iterations']}")
    print(f"Successful Operations: {metrics['successful_operations']}")
    print(f"Failed Operations: {metrics['failed_operations']}")
    print(f"Records Processed: {metrics['records_processed']}")
    print(f"\nTools Used:")
    for tool, count in sorted(metrics["tools_called"].items()):
        print(f"  - {tool}: {count} calls")
    print("=" * 60)


# ==============================================================================
# Main: Run Examples
# ==============================================================================

if __name__ == "__main__":
    import sys
    
    examples = {
        "1": ("Basic Classification", example_basic_classification),
        "2": ("Data Quality", example_data_quality),
        "3": ("Product Enrichment", example_product_enrichment),
        "4": ("Advanced Filtering", example_advanced_filtering),
        "5": ("Custom Tools", example_custom_tools),
        "6": ("Full Pipeline", example_full_pipeline),
    }
    
    print("\n" + "=" * 60)
    print("DataAgent Optimization Examples")
    print("=" * 60)
    print("\nAvailable examples:")
    for key, (name, _) in examples.items():
        print(f"  {key}: {name}")
    
    if len(sys.argv) > 1:
        choice = sys.argv[1]
        if choice in examples:
            name, func = examples[choice]
            print(f"\nRunning: {name}")
            print("-" * 60)
            func()
        else:
            print(f"Invalid choice: {choice}")
    else:
        print("\nUsage: python examples.py <number>")
        print("Example: python examples.py 1")
