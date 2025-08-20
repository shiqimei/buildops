"""Configuration management utilities."""

import os
from typing import Optional
from dataclasses import dataclass
import structlog

logger = structlog.get_logger()


@dataclass
class SyncConfig:
    """Configuration for the sync application."""
    
    # Business Central configuration
    bc_tenant_id: str
    bc_client_id: str
    bc_client_secret: str
    bc_base_url: str
    
    # BuildOps configuration
    buildops_base_url: str
    buildops_tenant_id: str
    buildops_client_id: str
    buildops_client_secret: str
    
    # Application configuration
    mapping_file_path: str = "mapping.json"
    log_level: str = "INFO"
    company_name_override: Optional[str] = None
    
    @classmethod
    def from_env(cls) -> 'SyncConfig':
        """Create configuration from environment variables.
        
        Required environment variables:
        
        Business Central:
        - BC_TENANT_ID: Azure AD tenant ID
        - BC_CLIENT_ID: Azure AD application ID
        - BC_CLIENT_SECRET: Azure AD client secret
        - BC_BASE_URL: BC API base URL
        
        BuildOps:
        - BUILDOPS_BASE_URL: BuildOps API base URL
        - BUILDOPS_TENANT_ID: BuildOps tenant ID
        - BUILDOPS_CLIENT_ID: BuildOps client ID
        - BUILDOPS_CLIENT_SECRET: BuildOps client secret
        
        Optional:
        - MAPPING_FILE_PATH: Path to mapping file (default: mapping.json)
        - LOG_LEVEL: Logging level (default: INFO)
        - COMPANY_NAME_OVERRIDE: Override company name for BC matching
        
        Returns:
            SyncConfig instance
            
        Raises:
            ValueError: If required environment variables are missing
        """
        required_vars = [
            "BC_TENANT_ID", "BC_CLIENT_ID", "BC_CLIENT_SECRET", "BC_BASE_URL",
            "BUILDOPS_BASE_URL", "BUILDOPS_TENANT_ID", "BUILDOPS_CLIENT_ID", "BUILDOPS_CLIENT_SECRET"
        ]
        
        missing_vars = [var for var in required_vars if not os.getenv(var)]
        
        if missing_vars:
            logger.error("Missing required environment variables", missing_vars=missing_vars)
            raise ValueError(f"Missing required environment variables: {', '.join(missing_vars)}")
        
        config = cls(
            bc_tenant_id=os.getenv("BC_TENANT_ID"),
            bc_client_id=os.getenv("BC_CLIENT_ID"),
            bc_client_secret=os.getenv("BC_CLIENT_SECRET"),
            bc_base_url=os.getenv("BC_BASE_URL"),
            
            buildops_base_url=os.getenv("BUILDOPS_BASE_URL"),
            buildops_tenant_id=os.getenv("BUILDOPS_TENANT_ID"),
            buildops_client_id=os.getenv("BUILDOPS_CLIENT_ID"),
            buildops_client_secret=os.getenv("BUILDOPS_CLIENT_SECRET"),
            
            mapping_file_path=os.getenv("MAPPING_FILE_PATH", "mapping.json"),
            log_level=os.getenv("LOG_LEVEL", "INFO").upper(),
            company_name_override=os.getenv("COMPANY_NAME_OVERRIDE")
        )
        
        logger.info("Configuration loaded from environment",
                   bc_base_url=config.bc_base_url,
                   buildops_base_url=config.buildops_base_url,
                   buildops_tenant_id=config.buildops_tenant_id,
                   log_level=config.log_level,
                   mapping_file_path=config.mapping_file_path,
                   company_name_override=config.company_name_override)
        
        return config


def setup_logging(log_level: str = "INFO") -> None:
    """Setup structured logging.
    
    Args:
        log_level: Logging level (DEBUG, INFO, WARNING, ERROR)
    """
    import logging
    
    # Configure standard logging
    logging.basicConfig(
        level=getattr(logging, log_level, logging.INFO),
        format="%(message)s"
    )
    
    # Configure structlog
    structlog.configure(
        processors=[
            structlog.stdlib.filter_by_level,
            structlog.stdlib.add_logger_name,
            structlog.stdlib.add_log_level,
            structlog.stdlib.PositionalArgumentsFormatter(),
            structlog.processors.TimeStamper(fmt="iso"),
            structlog.processors.StackInfoRenderer(),
            structlog.processors.format_exc_info,
            structlog.processors.UnicodeDecoder(),
            structlog.processors.JSONRenderer()
        ],
        context_class=dict,
        logger_factory=structlog.stdlib.LoggerFactory(),
        wrapper_class=structlog.stdlib.BoundLogger,
        cache_logger_on_first_use=True,
    )
    
    logger.info("Logging configured", log_level=log_level)