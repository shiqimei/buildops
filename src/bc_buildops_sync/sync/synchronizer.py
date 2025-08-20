"""Main synchronization engine for GL accounts."""

from datetime import datetime
from typing import Dict, List, Set, Any, Optional
import structlog
from tenacity import retry, stop_after_attempt, wait_exponential, retry_if_exception_type

from ..api.bc_client import BusinessCentralClient, BCAccount, BusinessCentralAPIError
from ..api.buildops_client import BuildOpsClient, BuildOpsAPIError
from .account_mapper import AccountMapper
from .state_manager import StateManager

logger = structlog.get_logger()


class SynchronizationError(Exception):
    """Base exception for synchronization errors."""
    pass


class AccountSynchronizer:
    """Main synchronization engine for GL accounts between BC and BuildOps."""
    
    def __init__(self,
                 bc_client: BusinessCentralClient,
                 buildops_client: BuildOpsClient,
                 state_manager: StateManager,
                 account_mapper: Optional[AccountMapper] = None):
        """Initialize account synchronizer.
        
        Args:
            bc_client: Business Central API client
            buildops_client: BuildOps API client
            state_manager: State manager for tracking mappings
            account_mapper: Account mapper (creates default if None)
        """
        self.bc_client = bc_client
        self.buildops_client = buildops_client
        self.state_manager = state_manager
        self.account_mapper = account_mapper or AccountMapper()
        
        # Synchronization statistics
        self.stats = {
            "accounts_created": 0,
            "accounts_updated": 0,
            "accounts_deactivated": 0,
            "accounts_skipped": 0,
            "errors": 0,
            "sync_start_time": None,
            "sync_end_time": None
        }
        
        logger.info("AccountSynchronizer initialized")
    
    def synchronize(self, company_name: str) -> Dict[str, Any]:
        """Perform full synchronization of GL accounts.
        
        Args:
            company_name: BuildOps company name to match with BC
            
        Returns:
            Dictionary containing synchronization statistics
            
        Raises:
            SynchronizationError: If synchronization fails
        """
        self.stats["sync_start_time"] = datetime.utcnow().isoformat()
        
        logger.info("Starting GL account synchronization", company_name=company_name)
        
        try:
            # Step 1: Get BuildOps tenant information
            tenant = self.buildops_client.get_tenant()
            logger.info("Retrieved BuildOps tenant information",
                       tenant_company_name=tenant.company_name)
            
            # Step 2: Find matching company in Business Central
            bc_company = self.bc_client.find_company_by_name(tenant.company_name or company_name)
            if not bc_company:
                raise SynchronizationError(f"No matching company found in Business Central for '{tenant.company_name or company_name}'")
            
            logger.info("Found matching BC company",
                       bc_company_id=bc_company.id,
                       bc_company_name=bc_company.name)
            
            # Step 3: Fetch all accounts from Business Central
            bc_accounts = self.bc_client.get_accounts(bc_company.id)
            logger.info("Fetched BC accounts", account_count=len(bc_accounts))
            
            # Step 4: Process each account
            active_bc_account_ids = set()
            for bc_account in bc_accounts:
                active_bc_account_ids.add(bc_account.id)
                try:
                    self._process_account(bc_account)
                except Exception as e:
                    logger.error("Failed to process account",
                               bc_account_id=bc_account.id,
                               bc_account_number=bc_account.number,
                               error=str(e))
                    self.stats["errors"] += 1
            
            # Step 5: Clean up removed accounts
            removed_count = self.state_manager.cleanup_removed_accounts(active_bc_account_ids)
            if removed_count > 0:
                self.stats["accounts_deactivated"] += removed_count
            
            # Step 6: Finalize statistics
            self.stats["sync_end_time"] = datetime.utcnow().isoformat()
            
            logger.info("Synchronization completed successfully",
                       stats=self.stats,
                       bc_company_id=bc_company.id)
            
            return self.stats.copy()
            
        except Exception as e:
            self.stats["sync_end_time"] = datetime.utcnow().isoformat()
            logger.error("Synchronization failed", error=str(e), stats=self.stats)
            raise SynchronizationError(f"Synchronization failed: {e}") from e
    
    def _process_account(self, bc_account: BCAccount) -> None:
        """Process a single Business Central account.
        
        Args:
            bc_account: Business Central account to process
        """
        logger.debug("Processing BC account",
                    bc_account_id=bc_account.id,
                    bc_account_number=bc_account.number,
                    bc_blocked=bc_account.blocked)
        
        # Map BC account to BuildOps format
        buildops_data = self.account_mapper.map_bc_account_to_buildops(bc_account)
        account_hash = self.account_mapper.calculate_account_hash(buildops_data)
        
        # Check if account exists in our mapping
        existing_mapping = self.state_manager.get_mapping(bc_account.id)
        
        if not existing_mapping:
            # New account - create in BuildOps
            self._create_account(bc_account.id, buildops_data, account_hash)
        elif self.state_manager.has_changed(bc_account.id, account_hash):
            # Existing account with changes - update in BuildOps
            self._update_account(bc_account.id, existing_mapping, buildops_data, account_hash)
        else:
            # No changes - skip
            logger.debug("Account unchanged, skipping",
                        bc_account_id=bc_account.id,
                        bc_account_number=bc_account.number)
            self.stats["accounts_skipped"] += 1
    
    @retry(
        stop=stop_after_attempt(3),
        wait=wait_exponential(multiplier=1, min=2, max=8),
        retry=retry_if_exception_type(BuildOpsAPIError)
    )
    def _create_account(self, bc_account_id: str, buildops_data: Dict[str, Any], account_hash: str) -> None:
        """Create a new account in BuildOps.
        
        Args:
            bc_account_id: Business Central account ID
            buildops_data: BuildOps account data
            account_hash: Account data hash
        """
        logger.info("Creating new account in BuildOps",
                   bc_account_id=bc_account_id,
                   account_number=buildops_data.get("accountNumber"),
                   account_name=buildops_data.get("name"))
        
        try:
            created_account = self.buildops_client.create_gl_account(buildops_data)
            
            # Update state mapping
            timestamp = datetime.utcnow().isoformat()
            self.state_manager.set_mapping(
                bc_account_id=bc_account_id,
                buildops_id=created_account.id,
                version=created_account.version,
                hash=account_hash,
                timestamp=timestamp
            )
            
            self.stats["accounts_created"] += 1
            
            logger.info("Successfully created account in BuildOps",
                       bc_account_id=bc_account_id,
                       buildops_id=created_account.id,
                       version=created_account.version)
                       
        except BuildOpsAPIError as e:
            logger.error("Failed to create account in BuildOps",
                        bc_account_id=bc_account_id,
                        error=str(e))
            raise
    
    @retry(
        stop=stop_after_attempt(5),
        wait=wait_exponential(multiplier=1, min=2, max=8),
        retry=retry_if_exception_type(BuildOpsAPIError)
    )
    def _update_account(self, 
                       bc_account_id: str,
                       existing_mapping: Any,
                       buildops_data: Dict[str, Any], 
                       account_hash: str) -> None:
        """Update an existing account in BuildOps.
        
        Args:
            bc_account_id: Business Central account ID
            existing_mapping: Existing account mapping
            buildops_data: Updated BuildOps account data
            account_hash: New account data hash
        """
        logger.info("Updating existing account in BuildOps",
                   bc_account_id=bc_account_id,
                   buildops_id=existing_mapping.buildops_id,
                   current_version=existing_mapping.version)
        
        # Add version to update data
        buildops_data["version"] = existing_mapping.version
        
        try:
            updated_account = self.buildops_client.update_gl_account(
                existing_mapping.buildops_id, 
                buildops_data
            )
            
            # Update state mapping
            timestamp = datetime.utcnow().isoformat()
            self.state_manager.set_mapping(
                bc_account_id=bc_account_id,
                buildops_id=updated_account.id,
                version=updated_account.version,
                hash=account_hash,
                timestamp=timestamp
            )
            
            self.stats["accounts_updated"] += 1
            
            logger.info("Successfully updated account in BuildOps",
                       bc_account_id=bc_account_id,
                       buildops_id=updated_account.id,
                       new_version=updated_account.version)
                       
        except BuildOpsAPIError as e:
            if "Version conflict" in str(e):
                # Handle version conflict by refetching and retrying
                logger.warning("Version conflict detected, refetching account",
                             bc_account_id=bc_account_id,
                             buildops_id=existing_mapping.buildops_id)
                
                try:
                    current_account = self.buildops_client.get_gl_account(existing_mapping.buildops_id)
                    
                    # Update mapping with latest version
                    timestamp = datetime.utcnow().isoformat()
                    self.state_manager.set_mapping(
                        bc_account_id=bc_account_id,
                        buildops_id=current_account.id,
                        version=current_account.version,
                        hash=existing_mapping.hash,  # Keep old hash to trigger update
                        timestamp=timestamp
                    )
                    
                    # Retry update with new version
                    buildops_data["version"] = current_account.version
                    updated_account = self.buildops_client.update_gl_account(
                        current_account.id, 
                        buildops_data
                    )
                    
                    # Final mapping update
                    self.state_manager.set_mapping(
                        bc_account_id=bc_account_id,
                        buildops_id=updated_account.id,
                        version=updated_account.version,
                        hash=account_hash,
                        timestamp=datetime.utcnow().isoformat()
                    )
                    
                    self.stats["accounts_updated"] += 1
                    
                    logger.info("Successfully updated account after version conflict resolution",
                               bc_account_id=bc_account_id,
                               buildops_id=updated_account.id,
                               final_version=updated_account.version)
                    
                except BuildOpsAPIError as retry_error:
                    logger.error("Failed to resolve version conflict",
                                bc_account_id=bc_account_id,
                                error=str(retry_error))
                    raise
            else:
                logger.error("Failed to update account in BuildOps",
                            bc_account_id=bc_account_id,
                            error=str(e))
                raise