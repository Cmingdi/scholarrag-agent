import os
from functools import lru_cache

from typing import List
from fastapi import UploadFile
from starlette.concurrency import run_in_threadpool

from config.settings import GOOGLE_API_KEY, VECTORSTORE_DIRECTORY, MODEL_OPTIONS, PROJECT_ROOT
from core.document_processor import save_uploaded_file, load_documents_from_paths, split_documents_to_chunks

from langchain_chroma import Chroma

from utils.logger import logger


def vectorstore_exists(persist_path: str) -> bool:
  exists = os.path.exists(persist_path) and bool(os.listdir(persist_path))
  logger.debug(f"Vectorstore exists at {persist_path}: {exists}")
  return exists

@lru_cache(maxsize=3)
def get_embeddings(model_provider: str):
  logger.debug(f"Getting embeddings for provider: {model_provider}")
  if model_provider in ("groq", "deepseek"):
    from langchain_huggingface import HuggingFaceEmbeddings
    local_model = PROJECT_ROOT / 'data' / 'models' / 'all-MiniLM-L12-v2'
    model = str(local_model) if (local_model / 'download-complete.json').exists() else 'sentence-transformers/all-MiniLM-L12-v2'
    return HuggingFaceEmbeddings(model_name=model, model_kwargs={'device': 'cpu'})
  elif model_provider == "gemini":
    if not GOOGLE_API_KEY:
      raise ValueError('Configure GOOGLE_API_KEY in the project .env file first.')
    from langchain_google_genai import GoogleGenerativeAIEmbeddings
    return GoogleGenerativeAIEmbeddings(
      model="models/gemini-embedding-001",
      google_api_key=GOOGLE_API_KEY
    )
  else:
    logger.error(f"Unsupported LLM Provider: {model_provider}")
    raise ValueError(f"Unsupported LLM Provider: {model_provider}")

def initialize_empty_vectorstores():
  logger.info("Initializing empty vectorstores...")
  for provider in MODEL_OPTIONS.keys():
    persist_path = VECTORSTORE_DIRECTORY[provider]
    os.makedirs(persist_path, exist_ok=True)

    # Embeddings are loaded lazily: /health and the UI work without API keys.

  logger.info("Vectorstore initialization complete.")

async def upsert_vectorstore_from_pdfs(uploaded_files: List[UploadFile], model_provider: str):
  if model_provider not in MODEL_OPTIONS:
    raise ValueError('Invalid model provider.')
  logger.debug(f"Upserting vectorstore for {model_provider}")
  file_paths = await save_uploaded_file(uploaded_files)
  return await run_in_threadpool(_index_pdf_paths, file_paths, model_provider)

def _index_pdf_paths(file_paths, model_provider):
  try:
    docs = load_documents_from_paths(file_paths)
  finally:
    for path in file_paths:
      os.unlink(path)
  chunks = split_documents_to_chunks(docs)
  embedding = get_embeddings(model_provider)

  persist_path = VECTORSTORE_DIRECTORY[model_provider]

  if vectorstore_exists(persist_path):
    logger.debug("Appending to existing vectorstore...")
    vectorstore = Chroma(persist_directory=persist_path, embedding_function=embedding)
    vectorstore.add_documents(chunks)
    logger.debug(f"Added {len(chunks)} chunks to existing vectorstore.")
  else:
    vectorstore = Chroma.from_documents(documents=chunks, embedding=embedding, persist_directory=persist_path)
    logger.debug(f"Created new vectorstore with {len(chunks)} chunks.")

  return vectorstore

def load_vectorstore(model_provider: str):
  if model_provider not in MODEL_OPTIONS:
    raise ValueError('Invalid model provider.')
  persist_path = VECTORSTORE_DIRECTORY[model_provider]
  logger.debug(f"Loading vectorstore from {persist_path}")

  if vectorstore_exists(persist_path):
    logger.debug(f"Loading existing vectorstore for provider: {model_provider}")
    return Chroma(persist_directory=persist_path, embedding_function=get_embeddings(model_provider))

  logger.debug(f"VectorStore not found for provider: {model_provider}")
  raise ValueError(f"VectorStore not found for provider: {model_provider}")

def get_collections_count(model_provider: str):
  logger.debug(f"Getting collection count for provider: {model_provider}")
  if model_provider not in MODEL_OPTIONS:
    raise ValueError('Invalid model provider.')
  import chromadb
  client = chromadb.PersistentClient(path=VECTORSTORE_DIRECTORY[model_provider])
  return client.get_or_create_collection('langchain').count()

def find_similar_chunks(model_provider: str, query: str):
  logger.debug(f"Searching for similar chunks for provider: {model_provider}")
  vectorstore = load_vectorstore(model_provider)
  return vectorstore.similarity_search(query)
