"""Main application entry point for Business Central to BuildOps GL account sync."""

import sys
import json
from typing import Optional
import structlog
from dotenv import load_dotenv

from .utils.config import SyncConfig, setup_logging
from .auth.bc_auth import BusinessCentralAuth
from .api.bc_client import BusinessCentralClient
from .api.buildops_client import BuildOpsClient
from .sync.state_manager import StateManager
from .sync.account_mapper import AccountMapper
from .sync.synchronizer import AccountSynchronizer, SynchronizationError

logger = structlog.get_logger()


def main(config_override: Optional[SyncConfig] = None) -> int:
    """Main application entry point.
    
    Args:
        config_override: Optional configuration override (for testing)
        
    Returns:
        Exit code (0 for success, 1 for failure)
    """
    try:
        # Load environment variables from .env file if present
        load_dotenv()
        
        # Load configuration
        config = config_override or SyncConfig.from_env()
        
        # Setup logging
        setup_logging(config.log_level)
        
        logger.info("Starting Business Central to BuildOps GL Account Sync",
                   version="1.0.0",
                   bc_base_url=config.bc_base_url,
                   buildops_base_url=config.buildops_base_url,
                   buildops_tenant_id=config.buildops_tenant_id)
        
        # Initialize components
        logger.info("Initializing sync components")
        
        # Business Central authentication and client
        bc_auth = BusinessCentralAuth(
            tenant_id=config.bc_tenant_id,
            client_id=config.bc_client_id,
            client_secret=config.bc_client_secret,
            bc_base_url=config.bc_base_url
        )
        bc_client = BusinessCentralClient(bc_auth)
        
        # BuildOps client
        buildops_client = BuildOpsClient(
            base_url=config.buildops_base_url,
            tenant_id=config.buildops_tenant_id
        )
        
        # Authenticate with BuildOps
        logger.info("Authenticating with BuildOps API")
        buildops_client.authenticate(
            client_id=config.buildops_client_id,
            client_secret=config.buildops_client_secret
        )
        
        # Initialize sync components
        state_manager = StateManager(config.mapping_file_path)
        account_mapper = AccountMapper()
        synchronizer = AccountSynchronizer(
            bc_client=bc_client,
            buildops_client=buildops_client,
            state_manager=state_manager,
            account_mapper=account_mapper
        )
        
        # Perform synchronization
        logger.info("Starting account synchronization")
        
        sync_stats = synchronizer.synchronize(
            company_name=config.company_name_override or ""
        )
        
        # Output final statistics
        logger.info("Synchronization completed successfully", 
                   final_stats=sync_stats)
        
        print(json.dumps(sync_stats, indent=2))
        
        return 0
        
    except SynchronizationError as e:
        logger.error("Synchronization failed", error=str(e))
        return 1
    except Exception as e:
        logger.error("Unexpected error occurred", error=str(e), exc_info=True)
        return 1


if __name__ == "__main__":
    exit_code = main()
    sys.exit(exit_code)