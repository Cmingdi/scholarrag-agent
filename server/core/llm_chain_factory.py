from config.settings import GROQ_API_KEY, GOOGLE_API_KEY, DEEPSEEK_API_KEY, DEEPSEEK_BASE_URL
from langchain_openai import ChatOpenAI

from langchain_core.prompts import ChatPromptTemplate
from langchain.chains import create_retrieval_chain
from langchain.chains.combine_documents import create_stuff_documents_chain


from utils.logger import logger


def get_prompt():
  logger.debug("Creating chat prompt template.")
  return ChatPromptTemplate.from_messages([
    ("system", "Answer as detailed as possible using the context below. If unknown, say 'I don't know.'"),
    ("human", "Context:\n{context}\n\n\nQuestion:\n{input}")
  ])

def get_llm(model_provider: str, model: str, response_tokens=3072, timeout=60, retries=1):
  logger.debug(f"Initializing LLM for {model_provider} - {model}")
  if model_provider == 'deepseek':
    if not DEEPSEEK_API_KEY:
      raise ValueError('Configure DEEPSEEK_API_KEY in the project .env file first.')
    return ChatOpenAI(model=model, api_key=DEEPSEEK_API_KEY,
                      base_url=DEEPSEEK_BASE_URL, timeout=timeout, max_retries=retries,
                      max_tokens=response_tokens, extra_body={'thinking': {'type': 'disabled'}})
  if model_provider == "groq":
    if not GROQ_API_KEY:
      raise ValueError('Configure GROQ_API_KEY in the project .env file first.')
    from langchain_groq import ChatGroq
    return ChatGroq(model=model, api_key=GROQ_API_KEY, timeout=60, max_retries=1)
  elif model_provider == "gemini":
    if not GOOGLE_API_KEY:
      raise ValueError('Configure GOOGLE_API_KEY in the project .env file first.')
    from langchain_google_genai import ChatGoogleGenerativeAI
    return ChatGoogleGenerativeAI(model=model, api_key=GOOGLE_API_KEY, timeout=60, max_retries=1)
  else:
    logger.error(f"Unsupported LLM Provider: {model_provider}")
    raise ValueError(f"Unsupported LLM Provider: {model_provider}")

def build_llm_chain(model_provider: str, model: str, vectorstore):
  logger.debug(f"Building LLM chain for provider: {model_provider}, model: {model}")
  prompt = get_prompt()
  llm = get_llm(model_provider, model)
  retriever = vectorstore.as_retriever(search_kwargs={"k": 3})

  return create_retrieval_chain(
    retriever,
    create_stuff_documents_chain(llm, prompt=prompt)
  )
