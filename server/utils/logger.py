import logging
import os
import re
from pathlib import Path

class RedactingFormatter(logging.Formatter):
  def format(self, record):
    result = super().format(record)
    for name in ('GROQ_API_KEY', 'GOOGLE_API_KEY', 'DEEPSEEK_API_KEY', 'DASHSCOPE_API_KEY'):
      key = os.getenv(name)
      if key:
        result = result.replace(key, '[REDACTED]')
    return re.sub(r'sk-[A-Za-z0-9_-]+', '[REDACTED]', result)


def safe_error(error):
  result = str(error)
  for name in ('GROQ_API_KEY', 'GOOGLE_API_KEY', 'DEEPSEEK_API_KEY', 'DASHSCOPE_API_KEY'):
    key = os.getenv(name)
    if key:
      result = result.replace(key, '[REDACTED]')
  return re.sub(r'sk-[A-Za-z0-9_-]+', '[REDACTED]', result)


def setup_logger(name="ragbot") -> logging.Logger:
  logger = logging.getLogger(name)
  logger.setLevel(logging.DEBUG)

  # Formatter
  formatter = RedactingFormatter("[%(asctime)s] [%(levelname)s] - %(message)s")

  if not logger.hasHandlers():
    ch = logging.StreamHandler()
    ch.setLevel(logging.DEBUG)
    ch.setFormatter(formatter)
    logger.addHandler(ch)

  return logger

logger = setup_logger()
