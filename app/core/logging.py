import logging


def get_logger(name: str) -> logging.Logger:
    """获取 logger"""
    return logging.getLogger(name)
