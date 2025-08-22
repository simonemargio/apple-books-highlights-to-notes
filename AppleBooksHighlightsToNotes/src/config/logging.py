import logging
# import sys
from ..config import path
logging.basicConfig(
    level=logging.INFO,
    format="%(asctime)s [%(levelname)s] [%(name)s] - %(message)s",
    handlers=[
       # logging.StreamHandler(sys.stdout),
        logging.FileHandler(path.LOG_FILE_PATH, mode="a", encoding="utf-8")
    ]
)

def get_logger(file_name):
    return logging.getLogger(file_name)
