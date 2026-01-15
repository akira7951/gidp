import logging,sys

def setup_logging():
    logger = logging.getLogger()
    logger.setLevel(logging.INFO)
    
    for h in logger.handlers[:]:
        logger.removeHandler(h)
        
    handler = logging.StreamHandler(sys.stdout)
    
    log_format = (
        "%(asctime)s - %(levelname)s - %(name)s - "
        "%(filename)s:%(lineno)d - %(message)s"
    )
    
    formatter = logging.Formatter(log_format)
    handler.setFormatter(formatter)
    logger.addHandler(handler)
    
    return logger
