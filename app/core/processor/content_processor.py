# app/core/processor/content_processor.py
import argparse
import os
import sys
import logging
from pathlib import Path

# Import the specialized modules
from app.core.processor.html_converter import HTMLJSONConverter, ConversionConfig
from app.core.processor.vector_db import VectorDatabaseBuilder, VectorDBConfig

# Set up logging
logging.basicConfig(level=logging.INFO, format='%(asctime)s - %(levelname)s - %(message)s')

class ContentProcessor:
    """Main orchestrator for content processing operations"""
    
    def __init__(self):
        self.logger = logging.getLogger(__name__)
    
    def convert_to_markdown(self, input_dir: str, output_dir: str = "markdown_output", 
                          convert_html: bool = True, convert_json: bool = True) -> int:
        """Convert HTML/JSON files to markdown"""
        self.logger.info(f"Starting markdown conversion from {input_dir}")
        
        config = ConversionConfig(
            input_directory=input_dir,
            output_directory=output_dir,
            convert_html=convert_html,
            convert_json=convert_json,
            include_metadata=True,
            include_links=True,
            include_images=True,
            include_code_blocks=True,
            add_frontmatter=True,
            clean_whitespace=True
        )
        
        converter = HTMLJSONConverter(config)
        converted_count = converter.convert_directory()
        
        self.logger.info(f"Markdown conversion completed: {converted_count} files converted")
        return converted_count
    
    def build_vector_database(self, source_dir: str, db_path: str = "vector_db", 
                            embedding_model: str = "all-MiniLM-L6-v2",
                            use_markdown: bool = False) -> int:
        """Build vector database from source directory"""
        self.logger.info(f"Starting vector database creation from {source_dir}")
        
        config = VectorDBConfig(
            db_path=db_path,
            embedding_model=embedding_model,
            chunk_size=1000,
            chunk_overlap=200,
            batch_size=32,
            device="cpu"  # Default to CPU for stability
        )
        
        builder = VectorDatabaseBuilder(config)
        
        if use_markdown and os.path.exists(source_dir) and any(Path(source_dir).glob("*.md")):
            chunk_count = builder.build_from_markdown(source_dir)
        else:
            chunk_count = builder.build_from_scraped_data(source_dir)
        
        self.logger.info(f"Vector database creation completed: {chunk_count} chunks added")
        return chunk_count
    
    def search_database(self, query: str, db_path: str = "vector_db", 
                       n_results: int = 5, detailed: bool = False) -> dict:
        """Search the vector database"""
        if not os.path.exists(db_path):
            self.logger.error(f"Vector database not found at {db_path}")
            return {'query': query, 'results': []}
        
        config = VectorDBConfig(db_path=db_path)
        builder = VectorDatabaseBuilder(config)
        
        results = builder.search(query, n_results)
        
        # Display results
        print(f"\nSearch results for: '{query}'")
        print("=" * 60)
        
        if not results['results']:
            print("No results found.")
            return results
        
        for i, result in enumerate(results['results'], 1):
            score = 1 - result['distance']
            print(f"\n{i}. Relevance Score: {score:.3f}")
            
            # Display metadata
            metadata = result['metadata']
            if metadata.get('title'):
                print(f"   Title: {metadata['title']}")
            if metadata.get('url'):
                print(f"   URL: {metadata['url']}")
            if metadata.get('content_type'):
                print(f"   Type: {metadata['content_type']}")
            
            # Display content preview
            content_preview = result['text'][:300] + "..." if len(result['text']) > 300 else result['text']
            print(f"   Content: {content_preview}")
            
            if detailed:
                print(f"   Full metadata: {metadata}")
            
            print("-" * 60)
        
        return results
    
    def get_database_stats(self, db_path: str = "vector_db") -> dict:
        """Get statistics about the vector database"""
        if not os.path.exists(db_path):
            self.logger.error(f"Vector database not found at {db_path}")
            return {}
        
        config = VectorDBConfig(db_path=db_path)
        builder = VectorDatabaseBuilder(config)
        
        stats = builder.get_collection_stats()
        
        print(f"\nVector Database Statistics")
        print("=" * 40)
        print(f"Total documents: {stats.get('total_documents', 0)}")
        print(f"Collection name: {stats.get('collection_name', 'N/A')}")
        print(f"Embedding model: {stats.get('embedding_model', 'N/A')}")
        
        return stats
    
    def process_content_pipeline(self, input_dir: str, output_dir: str = "markdown_output",
                                db_path: str = "vector_db", embedding_model: str = "all-MiniLM-L6-v2"):
        """Run the complete content processing pipeline"""
        self.logger.info("Starting complete content processing pipeline")
        
        # Step 1: Convert to markdown
        converted_count = self.convert_to_markdown(input_dir, output_dir)
        
        # Step 2: Build vector database from markdown files
        chunk_count = self.build_vector_database(output_dir, db_path, embedding_model, use_markdown=True)
        
        # Step 3: Display summary
        print(f"\nPipeline Completed Successfully!")
        print("=" * 40)
        print(f"Files converted to markdown: {converted_count}")
        print(f"Chunks added to vector database: {chunk_count}")
        print(f"Markdown files location: {output_dir}")
        print(f"Vector database location: {db_path}")
        
        self.logger.info("Content processing pipeline completed successfully")
        
        return {
            'converted_files': converted_count,
            'vector_chunks': chunk_count,
            'markdown_dir': output_dir,
            'database_path': db_path
        }


def create_parser():
    """Create the command-line argument parser"""
    parser = argparse.ArgumentParser(
        description="Process scraped content: convert to markdown and build vector database",
        formatter_class=argparse.RawDescriptionHelpFormatter,
        epilog="""
Examples:
  # Convert to markdown only
  python content_processor.py scraped_content/example_com --convert

  # Build vector database only
  python content_processor.py scraped_content/example_com --vector-db

  # Run complete pipeline
  python content_processor.py scraped_content/example_com --pipeline

  # Search existing database
  python content_processor.py . --search "how to use cadquery"

  # Get database statistics
  python content_processor.py . --stats
        """
    )
    
    parser.add_argument("input_dir", help="Input directory containing scraped data")
    
    # Action arguments
    action_group = parser.add_mutually_exclusive_group(required=True)
    action_group.add_argument("--convert", action="store_true", help="Convert to markdown")
    action_group.add_argument("--vector-db", action="store_true", help="Build vector database")
    action_group.add_argument("--pipeline", action="store_true", help="Run complete pipeline (convert + vector db)")
    action_group.add_argument("--search", help="Search query for vector database")
    action_group.add_argument("--stats", action="store_true", help="Show database statistics")
    
    # Configuration arguments
    parser.add_argument("--output-dir", default="markdown_output", help="Output directory for markdown files")
    parser.add_argument("--db-path", default="vector_db", help="Vector database path")
    parser.add_argument("--embedding-model", default="all-MiniLM-L6-v2", help="Embedding model name")
    parser.add_argument("--results", type=int, default=5, help="Number of search results")
    parser.add_argument("--detailed", action="store_true", help="Show detailed search results")
    parser.add_argument("--no-html", action="store_true", help="Skip HTML conversion")
    parser.add_argument("--no-json", action="store_true", help="Skip JSON conversion")
    
    return parser


def main():
    """Main CLI interface"""
    parser = create_parser()
    args = parser.parse_args()
    
    # Validate input directory for most operations
    if args.search or args.stats:
        # For search/stats, we only need the database
        pass
    elif not os.path.exists(args.input_dir):
        print(f"Error: Input directory '{args.input_dir}' not found!")
        return 1
    
    processor = ContentProcessor()
    
    try:
        if args.convert:
            converted_count = processor.convert_to_markdown(
                args.input_dir, 
                args.output_dir,
                convert_html=not args.no_html,
                convert_json=not args.no_json
            )
            print(f"\nConversion completed: {converted_count} files converted to markdown")
            print(f"Output directory: {args.output_dir}")
        
        elif args.vector_db:
            chunk_count = processor.build_vector_database(
                args.input_dir,
                args.db_path,
                args.embedding_model
            )
            print(f"\nVector database created: {chunk_count} chunks added")
            print(f"Database path: {args.db_path}")
        
        elif args.pipeline:
            result = processor.process_content_pipeline(
                args.input_dir,
                args.output_dir,
                args.db_path,
                args.embedding_model
            )
            print(f"\nPipeline execution summary:")
            print(f"- Markdown files: {result['converted_files']}")
            print(f"- Vector chunks: {result['vector_chunks']}")
        
        elif args.search:
            results = processor.search_database(
                args.search,
                args.db_path,
                args.results,
                args.detailed
            )
            if not results.get('results'):
                return 1
        
        elif args.stats:
            stats = processor.get_database_stats(args.db_path)
            if not stats:
                return 1
        
        return 0
        
    except Exception as e:
        logging.error(f"Error during processing: {e}")
        return 1


if __name__ == "__main__":
    # Show usage if no arguments provided
    if len(sys.argv) == 1:
        print("Content Processor - Convert scraped data and build vector database")
        print("=" * 70)
        print("\nThis tool helps you process scraped website content by:")
        print("1. Converting HTML/JSON files to clean markdown")
        print("2. Building searchable vector databases")
        print("3. Enabling semantic search across your content")
        print("\nUse --help for detailed usage information")
        print("\nQuick start examples:")
        print("  python content_processor.py scraped_content/example_com --pipeline")
        print("  python content_processor.py scraped_content/example_com --search 'your query'")
        sys.exit(0)
    
    sys.exit(main())