"""State management for account synchronization."""

import json
import os
from typing import Dict, Optional, Any
from dataclasses import dataclass, asdict
import structlog

logger = structlog.get_logger()


@dataclass
class AccountMapping:
    """Represents mapping between BC and BuildOps accounts."""
    buildops_id: str
    version: int
    hash: str
    last_sync: str  # ISO timestamp
    

class StateManager:
    """Manages local mapping state between BC and BuildOps accounts."""
    
    def __init__(self, mapping_file_path: str = "mapping.json"):
        """Initialize state manager.
        
        Args:
            mapping_file_path: Path to the mapping file
        """
        self.mapping_file_path = mapping_file_path
        self._mappings: Dict[str, AccountMapping] = {}
        self._load_mappings()
        
        logger.info("StateManager initialized",
                   mapping_file=mapping_file_path,
                   existing_mappings=len(self._mappings))
    
    def _load_mappings(self) -> None:
        """Load mappings from file."""
        if not os.path.exists(self.mapping_file_path):
            logger.info("Mapping file does not exist, starting with empty mappings")
            return
        
        try:
            with open(self.mapping_file_path, 'r', encoding='utf-8') as f:
                data = json.load(f)
            
            for bc_id, mapping_data in data.items():
                self._mappings[bc_id] = AccountMapping(**mapping_data)
            
            logger.info("Successfully loaded mappings from file",
                       mapping_count=len(self._mappings))
                       
        except (json.JSONDecodeError, KeyError, TypeError) as e:
            logger.error("Failed to load mappings from file, starting fresh",
                        error=str(e),
                        mapping_file=self.mapping_file_path)
            self._mappings = {}
    
    def _save_mappings(self) -> None:
        """Save mappings to file."""
        try:
            # Convert AccountMapping objects to dictionaries
            data = {bc_id: asdict(mapping) for bc_id, mapping in self._mappings.items()}
            
            # Write to temporary file first, then rename for atomicity
            temp_file = f"{self.mapping_file_path}.tmp"
            with open(temp_file, 'w', encoding='utf-8') as f:
                json.dump(data, f, indent=2, ensure_ascii=False)
            
            os.rename(temp_file, self.mapping_file_path)
            
            logger.debug("Successfully saved mappings to file",
                        mapping_count=len(self._mappings))
                        
        except (OSError, json.JSONEncodeError) as e:
            logger.error("Failed to save mappings to file",
                        error=str(e),
                        mapping_file=self.mapping_file_path)
            raise
    
    def get_mapping(self, bc_account_id: str) -> Optional[AccountMapping]:
        """Get mapping for a BC account ID.
        
        Args:
            bc_account_id: Business Central account ID
            
        Returns:
            AccountMapping if exists, None otherwise
        """
        return self._mappings.get(bc_account_id)
    
    def set_mapping(self, 
                   bc_account_id: str,
                   buildops_id: str, 
                   version: int,
                   hash: str,
                   timestamp: str) -> None:
        """Set or update mapping for a BC account.
        
        Args:
            bc_account_id: Business Central account ID
            buildops_id: BuildOps GL account ID
            version: BuildOps account version
            hash: Account data hash for change detection
            timestamp: Last sync timestamp
        """
        mapping = AccountMapping(
            buildops_id=buildops_id,
            version=version,
            hash=hash,
            last_sync=timestamp
        )
        
        self._mappings[bc_account_id] = mapping
        self._save_mappings()
        
        logger.debug("Updated account mapping",
                    bc_account_id=bc_account_id,
                    buildops_id=buildops_id,
                    version=version)
    
    def remove_mapping(self, bc_account_id: str) -> bool:
        """Remove mapping for a BC account.
        
        Args:
            bc_account_id: Business Central account ID
            
        Returns:
            True if mapping was removed, False if it didn't exist
        """
        if bc_account_id in self._mappings:
            del self._mappings[bc_account_id]
            self._save_mappings()
            
            logger.debug("Removed account mapping", bc_account_id=bc_account_id)
            return True
        
        return False
    
    def get_all_mappings(self) -> Dict[str, AccountMapping]:
        """Get all current mappings.
        
        Returns:
            Dictionary of all mappings
        """
        return self._mappings.copy()
    
    def has_changed(self, bc_account_id: str, new_hash: str) -> bool:
        """Check if account data has changed based on hash.
        
        Args:
            bc_account_id: Business Central account ID
            new_hash: New account data hash
            
        Returns:
            True if changed or new account, False if unchanged
        """
        mapping = self.get_mapping(bc_account_id)
        if not mapping:
            return True  # New account
        
        return mapping.hash != new_hash
    
    def cleanup_removed_accounts(self, active_bc_account_ids: set) -> int:
        """Remove mappings for accounts that no longer exist in BC.
        
        Args:
            active_bc_account_ids: Set of current BC account IDs
            
        Returns:
            Number of mappings removed
        """
        removed_count = 0
        bc_ids_to_remove = []
        
        for bc_id in self._mappings.keys():
            if bc_id not in active_bc_account_ids:
                bc_ids_to_remove.append(bc_id)
        
        for bc_id in bc_ids_to_remove:
            if self.remove_mapping(bc_id):
                removed_count += 1
        
        if removed_count > 0:
            logger.info("Cleaned up removed account mappings",
                       removed_count=removed_count)
        
        return removed_count