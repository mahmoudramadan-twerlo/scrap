# app/core/processor/vector_db.py
import json
import os
import re
import logging
from typing import List, Dict
from pathlib import Path
import yaml
import hashlib
# from sentence_transformers import SentenceTransformer
import chromadb
import tiktoken
from dataclasses import dataclass

# Set up logging
logging.basicConfig(level=logging.INFO, format='%(asctime)s - %(levelname)s - %(message)s')

@dataclass
class VectorDBConfig:
    """Configuration for vector database creation"""
    db_path: str = "vector_db"
    collection_name: str = "scraped_content"
    embedding_model: str = "all-MiniLM-L6-v2"  # Changed default to more stable model
    chunk_size: int = 1000
    chunk_overlap: int = 200
    include_metadata: bool = True
    batch_size: int = 50
    device: str = "cpu"  # Added device parameter

class VectorDatabaseBuilder:
    """Builds a vector database from scraped content"""
    
    def __init__(self, config: VectorDBConfig):
        self.config = config
        
        # Initialize embedding model
        try:
            self.embedding_model = SentenceTransformer(
                config.embedding_model, 
                device=config.device
            )
        except Exception as e:
            logging.warning(f"Failed to load {config.embedding_model}, falling back to all-MiniLM-L6-v2: {e}")
            self.embedding_model = SentenceTransformer("all-MiniLM-L6-v2", device=config.device)
        
        self.tokenizer = tiktoken.get_encoding("cl100k_base")
        
        # Initialize ChromaDB
        self.client = chromadb.PersistentClient(path=config.db_path)
        
        # Create or get collection
        try:
            self.collection = self.client.get_collection(name=config.collection_name)
            self.client.delete_collection(name=config.collection_name)  # Reset collection
        except:
            pass
        
        self.collection = self.client.create_collection(
            name=config.collection_name,
            metadata={"description": "Scraped website content for semantic search"}
        )
    
    def count_tokens(self, text: str) -> int:
        """Count tokens in text"""
        return len(self.tokenizer.encode(text))
    
    def chunk_text(self, text: str, metadata: Dict) -> List[Dict]:
        """Split text into chunks for vector database"""
        # Split by paragraphs first
        paragraphs = [p.strip() for p in text.split('\n\n') if p.strip()]
        
        chunks = []
        current_chunk = ""
        current_tokens = 0
        
        for paragraph in paragraphs:
            paragraph_tokens = self.count_tokens(paragraph)
            
            # If paragraph is too long, split it further
            if paragraph_tokens > self.config.chunk_size:
                sentences = re.split(r'[.!?]+', paragraph)
                for sentence in sentences:
                    sentence = sentence.strip()
                    if not sentence:
                        continue
                    
                    sentence_tokens = self.count_tokens(sentence)
                    
                    if current_tokens + sentence_tokens > self.config.chunk_size:
                        if current_chunk:
                            chunks.append({
                                'text': current_chunk.strip(),
                                'metadata': metadata.copy(),
                                'tokens': current_tokens
                            })
                        current_chunk = sentence
                        current_tokens = sentence_tokens
                    else:
                        current_chunk += " " + sentence
                        current_tokens += sentence_tokens
            else:
                if current_tokens + paragraph_tokens > self.config.chunk_size:
                    if current_chunk:
                        chunks.append({
                            'text': current_chunk.strip(),
                            'metadata': metadata.copy(),
                            'tokens': current_tokens
                        })
                    current_chunk = paragraph
                    current_tokens = paragraph_tokens
                else:
                    if current_chunk:
                        current_chunk += "\n\n" + paragraph
                    else:
                        current_chunk = paragraph
                    current_tokens += paragraph_tokens
        
        # Add remaining chunk
        if current_chunk:
            chunks.append({
                'text': current_chunk.strip(),
                'metadata': metadata.copy(),
                'tokens': current_tokens
            })
        
        return chunks
    
    def process_json_file(self, json_path: str) -> List[Dict]:
        """Process a JSON file and extract chunks"""
        try:
            with open(json_path, 'r', encoding='utf-8') as f:
                data = json.load(f)
            
            # Base metadata
            base_metadata = {
                'source': 'json',
                'file_path': str(json_path),
                'url': data.get('url', ''),
                'title': data.get('title', ''),
                'language': data.get('content', {}).get('language', 'en'),
                'scraped_at': data.get('timestamp', ''),
                'word_count': data.get('content', {}).get('word_count', 0)
            }
            
            chunks = []
            
            # Main content
            main_text = data.get('content', {}).get('main_text', '')
            if main_text:
                text_chunks = self.chunk_text(main_text, {**base_metadata, 'content_type': 'main_content'})
                chunks.extend(text_chunks)
            
            # Code blocks
            code_blocks = data.get('content', {}).get('code_blocks', [])
            for i, code_block in enumerate(code_blocks):
                code_metadata = {**base_metadata, 'content_type': 'code', 'code_language': code_block.get('language', 'text')}
                code_text = f"Code example:\n```\n{code_block['content']}\n```"
                code_chunks = self.chunk_text(code_text, code_metadata)
                chunks.extend(code_chunks)
            
            return chunks
            
        except Exception as e:
            logging.error(f"Error processing JSON file {json_path}: {e}")
            return []
    
    def process_markdown_file(self, md_path: str) -> List[Dict]:
        """Process a markdown file and extract chunks"""
        try:
            with open(md_path, 'r', encoding='utf-8') as f:
                content = f.read()
            
            # Extract frontmatter if present
            metadata = {'source': 'markdown', 'file_path': str(md_path)}
            
            if content.startswith('---'):
                try:
                    _, frontmatter, main_content = content.split('---', 2)
                    yaml_metadata = yaml.safe_load(frontmatter)
                    metadata.update(yaml_metadata)
                    content = main_content.strip()
                except:
                    pass
            
            # Chunk the content
            chunks = self.chunk_text(content, metadata)
            return chunks
            
        except Exception as e:
            logging.error(f"Error processing markdown file {md_path}: {e}")
            return []
    
    def build_from_scraped_data(self, scraped_dir: str):
        """Build vector database from scraped data directory"""
        scraped_path = Path(scraped_dir)
        all_chunks = []
        
        # Process JSON files
        json_dir = scraped_path / "json"
        if json_dir.exists():
            for json_file in json_dir.glob("*.json"):
                if json_file.name == "scraping_summary.json":
                    continue
                
                logging.info(f"Processing JSON: {json_file.name}")
                chunks = self.process_json_file(str(json_file))
                all_chunks.extend(chunks)
        
        # Add chunks to vector database
        self.add_chunks_to_db(all_chunks)
        
        logging.info(f"Vector database built with {len(all_chunks)} chunks")
        return len(all_chunks)
  
    def build_from_markdown(self, markdown_dir: str):
        """Build vector database from markdown files"""
        markdown_path = Path(markdown_dir)
        all_chunks = []
        
        for md_file in markdown_path.glob("*.md"):
            logging.info(f"Processing markdown: {md_file.name}")
            chunks = self.process_markdown_file(str(md_file))
            all_chunks.extend(chunks)
        
        # Add chunks to vector database
        self.add_chunks_to_db(all_chunks)
        
        logging.info(f"Vector database built with {len(all_chunks)} chunks")
        return len(all_chunks)
    
    # def sanitize_metadata(self, metadata: Dict) -> Dict:
    #     """Ensure metadata contains only valid ChromaDB types (no None)."""
    #     clean = {}
    #     for k, v in metadata.items():
    #         if v is None:
    #             continue
    #         if isinstance(v, (bool, int, float, str)):
    #             clean[k] = v
    #         elif isinstance(v, dict):
    #             # Convert dict to JSON string
    #             clean[k] = json.dumps(v)
    #         else:
    #             # Fallback: force to string
    #             clean[k] = str(v)
    #     return clean
    
    def sanitize_metadata(self, metadata: Dict) -> Dict:
        """Ensure metadata contains only valid ChromaDB types (no None)."""
        clean = {}
        for k, v in metadata.items():
            # FIXED: Ensure key is always string
            key = str(k) if k is not None else "unknown"
            
            if v is None:
                continue
            if isinstance(v, (bool, int, float)):
                clean[key] = v
            elif isinstance(v, str):
                # FIXED: Limit string length to avoid ChromaDB issues
                clean[key] = v[:1000] if len(v) > 1000 else v
            elif isinstance(v, dict):
                # Convert dict to JSON string
                try:
                    clean[key] = json.dumps(v)[:1000]  # Limit length
                except (TypeError, ValueError):
                    clean[key] = str(v)[:1000]
            elif isinstance(v, (list, tuple)):
                # Convert list/tuple to comma-separated string
                try:
                    clean[key] = ",".join(str(item) for item in v)[:1000]
                except:
                    clean[key] = str(v)[:1000]
            else:
                # Fallback: force to string with length limit
                clean[key] = str(v)[:1000]
        return clean
    
    def add_chunks_to_db(self, chunks: List[Dict]):
        """Add chunks to the vector database"""
        if not chunks:
            return
        
        batch_size = self.config.batch_size
        total_batches = (len(chunks) + batch_size - 1) // batch_size
        
        for i in range(0, len(chunks), batch_size):
            batch = chunks[i:i + batch_size]
            
            # Prepare data for ChromaDB
            texts = [chunk['text'] for chunk in batch]
            metadatas = [self.sanitize_metadata(chunk['metadata']) for chunk in batch]

            ids = [hashlib.md5(f"{chunk['metadata'].get('url', '')}_{i+j}".encode()).hexdigest() 
                   for j, chunk in enumerate(batch)]
            
            # Generate embeddings
            try:
                embeddings = self.embedding_model.encode(
                    texts,
                    batch_size=16,  # Smaller batch for stability
                    convert_to_numpy=True,
                    show_progress_bar=False
                ).tolist()
            except Exception as e:
                logging.error(f"Error generating embeddings: {e}")
                continue

            # Add to collection
            try:
                self.collection.add(
                    documents=texts,
                    metadatas=metadatas,
                    embeddings=embeddings,
                    ids=ids
                )
                logging.info(f"Added batch {i//batch_size + 1}/{total_batches}")
            except Exception as e:
                logging.error(f"Error adding batch to database: {e}")
    
    def search(self, query: str, n_results: int = 5) -> Dict:
        """Search the vector database"""
        try:
            results = self.collection.query(
                query_texts=[query],
                n_results=n_results
            )
            
            return {
                'query': query,
                'results': [
                    {
                        'text': doc,
                        'metadata': meta,
                        'distance': dist
                    }
                    for doc, meta, dist in zip(
                        results['documents'][0],
                        results['metadatas'][0], 
                        results['distances'][0]
                    )
                ]
            }
        except Exception as e:
            logging.error(f"Error searching database: {e}")
            return {'query': query, 'results': []}
    
    def get_collection_stats(self) -> Dict:
        """Get statistics about the vector database collection"""
        try:
            count = self.collection.count()
            return {
                'total_documents': count,
                'collection_name': self.config.collection_name,
                'embedding_model': self.config.embedding_model
            }
        except Exception as e:
            logging.error(f"Error getting collection stats: {e}")
            return {'total_documents': 0}


def main():
    """Example usage of the Vector Database Builder"""
    config = VectorDBConfig(
        db_path="vector_db",
        embedding_model="all-MiniLM-L6-v2",
        chunk_size=1000,
        batch_size=32,
        device="cpu"
    )
    
    builder = VectorDatabaseBuilder(config)
    
    # Example: Build from scraped data
    chunk_count = builder.build_from_scraped_data("scraped_content/example_com")
    print(f"Built vector database with {chunk_count} chunks")
    
    # Example: Search
    results = builder.search("how to use cadquery", n_results=3)
    print(f"\nSearch results:")
    for i, result in enumerate(results['results'], 1):
        print(f"{i}. {result['text'][:100]}...")


if __name__ == "__main__":
    main()